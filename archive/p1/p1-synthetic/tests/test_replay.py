import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cna_core.archive import publish, demo
from cna_core.engine import Engine
from cna_core.replay import IntegrityError, verify
from cna_data.contracts import canonical, digest


class ReplayTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base = Path(work.name)
        self.name = "check-1"
        self.directory = self.base / self.name
        self.anchor = demo(self.base, self.name)
        self.journal = self.directory / "events.jsonl"
        self.checkpoint = self.directory / "checkpoint.json"
        self.manifest = self.directory / "manifest.json"
        self.lines = self.journal.read_bytes().splitlines(keepends=True)

    def verify(self):
        return verify(self.base, self.name, self.anchor)

    def failed_at(self, seq):
        with self.assertRaises(IntegrityError) as err:
            self.verify()
        self.assertEqual(err.exception.seq, seq)

    def test_independent_seed_and_checkpoint_replay(self):
        with patch.object(Engine, "submit", side_effect=AssertionError("producer used")):
            result = self.verify()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["accepted"], 5)
        self.assertEqual(result["draws"], 5)
        self.assertEqual(result["rejected"], 5)
        self.assertEqual(result["full_hash"], result["resumed_hash"])
        self.assertEqual(result["full_tip"], result["resumed_tip"])
        self.assertEqual(result["checkpoint_seq"], 4)
        resumed = Engine.replay_checkpoint(self.base, self.name, self.anchor)
        self.assertEqual(resumed["state_hash"], result["full_hash"])
        self.assertEqual(resumed["tip"], result["full_tip"])

    def test_manifest_and_safe_names(self):
        with self.assertRaises(IntegrityError):
            verify(self.base, self.name, "0" * 64)
        for name in ("..", "../path", "a/b", "C:bad", ".", "CON"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                demo(self.base, name)
        meta = json.loads(self.manifest.read_bytes())
        meta["header"]["profile"] = "FULL-STRICT"
        self.manifest.write_bytes(canonical(meta) + b"\n")
        self.anchor = digest(meta)
        self.failed_at(0)

    def test_exclusive_no_overwrite(self):
        with self.assertRaises(FileExistsError):
            demo(self.base, self.name)
        self.verify()

    def test_partial_and_empty_journal(self):
        self.journal.write_bytes(b"")
        self.failed_at(1)
        self.journal.write_bytes(b"".join(self.lines)[:-1])
        self.failed_at(len(self.lines))
        self.manifest.rename(self.directory / "uncommitted")
        self.failed_at(0)

    def test_detect_first_change(self):
        original = self.lines
        for i in (0, 3, len(original) - 1):
            with self.subTest(index=i):
                copy = list(original)
                del copy[i]
                self.journal.write_bytes(b"".join(copy))
                self.failed_at(i + 1)
        self.journal.write_bytes(b"".join(original + [original[-1]]))
        self.failed_at(len(original) + 1)
        self.journal.write_bytes(b"".join([original[0], original[2], original[1], *original[3:]]))
        self.failed_at(2)
        self.journal.write_bytes(b"".join([original[0], b'{"bad":1,"bad":2}\n', *original[2:]]))
        self.failed_at(2)

    def test_forged_rehash_is_not_independent_evidence(self):
        # Even if an untrusted producer supplies *new* matching hashes, replay
        # must reject an impossible draw. Change the last row so no chain follows.
        meta = json.loads(self.manifest.read_bytes())
        final = json.loads(self.lines[-1])
        final["event"]["bit"] ^= 1
        self.lines[-1] = canonical(final) + b"\n"
        self.journal.write_bytes(b"".join(self.lines))
        meta["records"][-1] = meta["tip"] = digest(final)
        self.manifest.write_bytes(canonical(meta) + b"\n")
        self.anchor = digest(meta)
        self.failed_at(len(self.lines))

    def test_checkpoint_even_when_rehashed(self):
        meta = json.loads(self.manifest.read_bytes())
        cp = json.loads(self.checkpoint.read_bytes())
        cp["state"]["seen"].clear()
        cp["state_hash"] = digest(cp["state"])
        self.checkpoint.write_bytes(canonical(cp) + b"\n")
        meta["checkpoint_hash"] = digest(cp)
        self.manifest.write_bytes(canonical(meta) + b"\n")
        self.anchor = digest(meta)
        self.failed_at(4)

    def test_first_mismatch_across_streams(self):
        self.checkpoint.write_bytes(b"{}\n")
        self.journal.write_bytes(b"".join(self.lines[:-1]))
        self.failed_at(4)
        self.journal.write_bytes(b"".join(self.lines[:2] + self.lines[3:]))
        self.failed_at(3)

    def test_bad_semantics_precede_later_damage(self):
        meta = json.loads(self.manifest.read_bytes())
        first = json.loads(self.lines[0])
        first["event"]["bit"] ^= 1
        meta["records"][0] = digest(first)
        self.anchor = digest(meta)
        self.manifest.write_bytes(canonical(meta) + b"\n")
        self.journal.write_bytes(canonical(first) + b"\n" + b"".join(self.lines[1:-1]))
        self.failed_at(1)

    def test_different_path_same_inputs_reproduce(self):
        with TemporaryDirectory() as other:
            self.assertEqual(demo(Path(other), self.name), self.anchor)

    def test_bad_checkpoint_not_published(self):
        e = Engine("bad", 0)
        with self.assertRaises(ValueError):
            publish(self.base, e, e.checkpoint())
        self.assertFalse((self.base / "bad" / "manifest.json").exists())

    def test_maximum_journal_and_checkpoint_edges(self):
        for split in (1, 128, 255):
            with self.subTest(split=split):
                name = f"max-{split}"
                e = Engine(name, 2**63 - 1)
                for i in range(256):
                    actor, target = ("BETA", "WEST.HUB") if i % 2 else ("ALPHA", "WEST.GATE")
                    cmd = dict(run_id=name, command_id=f"cmd-{i}", seat_id=actor, version=i,
                               decision_id=f"d{i}", action="TRANSFER", to=target)
                    self.assertEqual(e.submit(actor, cmd)["status"], "ACCEPTED")
                    if i + 1 == split:
                        checkpoint = e.checkpoint()
                anchor = publish(self.base, e, checkpoint)
                self.assertEqual(verify(self.base, name, anchor)["draws"], 256)
                self.assertEqual(Engine.replay_checkpoint(self.base, name, anchor), e.checkpoint())
                with self.assertRaisesRegex(ValueError, "SEALED"):
                    e.submit(actor, cmd)

    def test_failed_flush_is_not_a_completed_run(self):
        with patch("cna_core.archive.os.fsync", side_effect=OSError):
            with self.assertRaises(OSError):
                demo(self.base, "interrupted")
        self.assertFalse((self.base / "interrupted" / "manifest.json").exists())
        with self.assertRaises(IntegrityError):
            verify(self.base, "interrupted", self.anchor)
        with self.assertRaises(FileExistsError):
            demo(self.base, "interrupted")
