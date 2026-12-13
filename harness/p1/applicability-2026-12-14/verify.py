"""AP-01 observation tests. No original data is passed to the synthetic engine."""
import csv
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
P1 = ROOT / "p1-synthetic"
FINAL = ROOT / "harness/p0/final-2026-12-14"
DEC = ROOT / "harness/p0/decisions-2026-12-14"


def digest_file(path, max_bytes=2**20):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= max_bytes:
        raise ValueError(f"invalid evidence file {path.name}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_snapshot(index, base, expected):
    if digest_file(index) != expected:
        raise ValueError(f"evidence list changed at {index.parent.name}")
    for line in index.read_text(encoding="utf8").splitlines():
        pin, name = line.split("  ")
        if digest_file(base / name) != pin:
            raise ValueError(f"changed evidence {name}")


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


check_snapshot(FINAL / "checksums.sha256", ROOT,
               "5cb36dac044cba60e912d6837705cbb846e71ee938cd00c8e7633053311c4d85")
check_snapshot(DEC / "checksums.sha256", DEC,
               "c99ea98e558d8ed845620a2dd1b9fe5ab212ae634c42e4e8a3ed2def3605895d")
check_snapshot(P1 / "evidence/checksums.sha256", P1,
               "27836a3ae1b03df118162d0db41397a3ac8459cf34f041a57d76fb59a11979b2")
check_snapshot(HERE / "evidence.sha256", HERE,
               "3980a1234b31bbed22539f6c2dc67661427e407d5871275e719f3bde02769262")

# This is local review of a trusted checkout, not a sandbox for arbitrary plugins.
sys.path.insert(0, str(P1 / "src"))
from cna_core.engine import Engine
from cna_core.replay import verify
from cna_data.contracts import canonical, digest, load_dataset, parse
from cna_data.references import validate_references


class Probes(unittest.TestCase):
    def setUp(self):
        self.geo = read(P1 / "schemas/geography.json")
        self.roster = read(P1 / "schemas/roster.json")
        self.index = load_dataset().index

    def test_A_closed_contract(self):
        meta = read(P1 / "schemas/manifest.json")
        self.assertEqual(meta["profile"], "DEV-SLICE")
        self.assertEqual([(s["id"], s["kind"]) for s in meta["sources"]],
                         [("geography", "SYNTHETIC"), ("roster", "SYNTHETIC")])
        self.assertEqual(digest(meta), load_dataset().data_hash)
        # Both inputs are valid JSON, including the extra byte of whitespace.
        self.assertEqual(parse(b"0" + b" " * 65535), 0)
        with self.assertRaisesRegex(ValueError, "JSON_SIZE"):
            parse(b"0" + b" " * 65536)

    def test_B_authority_and_seed(self):
        engine = Engine("ap", 17)
        self.assertEqual(engine.manifest()["seed"], 17)
        self.assertEqual(self.roster["timeline"][2]["event"], "ARRIVE")
        self.assertEqual(self.roster["timeline"][2]["entity"], "BETA")
        self.assertEqual(engine.snapshot()["version"], 0)
        cmd = dict(run_id="ap", command_id="first", version=0, seat_id="BETA",
                   decision_id="d0", action="TRANSFER", to="WEST.HUB")
        self.assertEqual(engine.submit("ALPHA", cmd)["status"], "OWNER")
        # BETA passes the owner check already at v0. There is no time cursor.
        self.assertEqual(engine.submit("BETA", cmd)["status"], "INSUFFICIENT")
        self.assertEqual(engine.snapshot()["draws"], 0)

    def test_B_rejected_requests_fill_journal(self):
        engine = Engine("cap", 0)
        cmd = dict(run_id="cap", command_id="x", version=0, seat_id="ALPHA",
                   decision_id="d0", action="OTHER", to="WEST.GATE")
        for _ in range(256):
            self.assertEqual(engine.submit("ALPHA", cmd)["status"], "FORBIDDEN")
        before = engine.checkpoint()
        with self.assertRaisesRegex(ValueError, "LOG_LIMIT"):
            engine.submit("ALPHA", dict(cmd, action="TRANSFER"))
        self.assertEqual(engine.checkpoint(), before)
        self.assertEqual(before["state"]["version"], 0)

    def test_C_hierarchy_projection(self):
        other = deepcopy(self.roster)
        other["entities"][1]["parent"] = "GAMMA"
        self.assertNotEqual(digest(other), digest(self.roster))
        self.assertEqual(validate_references(self.geo, other), self.index)

    def test_C_time_projection(self):
        other = deepcopy(self.roster)
        other["timeline"] = other["timeline"][:3]
        self.assertNotEqual(digest(other), digest(self.roster))
        self.assertEqual(validate_references(self.geo, other), self.index)

    def test_C_extra_dimensions(self):
        for patch in ({"id": "NORTH.HUB"}, {"terrain": "TEST"}, {"edge_id": "TEST"}):
            other = deepcopy(self.geo)
            other["cells"][0].update(patch)
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "invalid (record|identifier)"):
                validate_references(other, self.roster)
        self.roster["entities"][1]["attachment"] = "GAMMA"
        with self.assertRaisesRegex(ValueError, "invalid record"):
            validate_references(self.geo, self.roster)

    def test_C_capacity(self):
        # Connected symmetric graph. Isolate the row cap from the wire size cap.
        def chain(n, prefix="X"):
            ids = ["WEST.HUB", "WEST.GATE", "EAST.DOCK"] + [f"EAST.{prefix}{i}" for i in range(3, n)]
            cells = [{"id": key, "neighbors": ids[max(0, i-1):i] + ids[i+1:i+2]}
                     for i, key in enumerate(ids)]
            return dict(cells=cells, aliases=self.geo["aliases"])
        small = canonical(chain(1024))
        self.assertEqual(len(small), 58167)
        self.assertEqual(len(validate_references(parse(small), self.roster).neighbors), 1024)
        with self.assertRaisesRegex(ValueError, "invalid array"):
            validate_references(parse(canonical(chain(1025))), self.roster)
        wide = chain(1024, "SAMPLE")
        self.assertEqual(len(validate_references(wide, self.roster).neighbors), 1024)
        self.assertEqual(len(canonical(wide)), 73477)
        with self.assertRaisesRegex(ValueError, "JSON_SIZE"):
            parse(canonical(wide))

    def test_D_replay(self):
        base = P1 / "evidence"
        anchor = "fbd4bc2e462d264b1e98369575642ae3c25fdc71730013ffba44f6bb548ecd66"
        result = verify(base, "p1-ad-001", anchor)
        self.assertEqual(result["full_hash"], result["resumed_hash"])
        self.assertEqual(result["full_hash"], Engine.replay_checkpoint(base, "p1-ad-001", anchor)["state_hash"])
        self.assertEqual((result["accepted"], result["rejected"], result["draws"]), (5, 5, 5))


class Review(unittest.TestCase):
    def setUp(self):
        self.lock = read(FINAL / "source-lock.json")
        self.sources = {s["source_id"]: s for s in self.lock["sources"]}
        self.rights = rows(HERE / "rights.csv")
        self.holds = read(HERE / "holds.json")
        self.baseline = {h["id"]: h for h in read(DEC / "scope.json")["holds"]}
        self.routes = rows(DEC / "errata-routing.csv")
        self.samples = rows(HERE / "errata-samples.csv")
        self.gate = read(HERE / "gate.json")

    def test_sources(self):
        self.assertEqual(len(self.sources), 10)
        self.assertEqual(sum(s["pdf_pages"] for s in self.sources.values()), 216)
        self.assertEqual(self.sources["scenarios"]["duplicate_of"], "air-logistics-rules:29-48")
        for s in self.sources.values():
            path = ROOT / s["local_path"]
            self.assertEqual(path.stat().st_size, s["bytes"])
            self.assertEqual(digest_file(path, 64 * 2**20), s["sha256"])
        docs = rows(FINAL / "document-review.csv")
        self.assertEqual(Counter(d["status"] for d in docs), {"PARTIAL": 10, "NOT_ACQUIRED": 7})
        self.assertEqual({d["source_id"] for d in docs if d["status"] == "PARTIAL"}, set(self.sources))

    def check_rights(self, rights):
        self.assertCountEqual([r["source_id"] for r in rights], list(self.sources))
        for r in rights:
            source = self.sources[r["source_id"]]
            self.assertEqual((r["sha256"], int(r["pdf_pages"])), (source["sha256"], source["pdf_pages"]))
            self.assertEqual(r["basis"], "USER_ATTESTED_2026-12-14")
            for field in ("private_review", "private_transcription", "private_conversion", "local_simulation"):
                self.assertEqual(r[field], "YES")
            self.assertEqual((r["publication"], r["redistribution"]), ("EXCLUDED", "EXCLUDED"))
            self.assertEqual(r["third_party_transfer"], "OUT_OF_SCOPE")
            self.assertEqual((r["independent_license"], r["source_status"]), ("NOT_VERIFIED", "PARTIAL"))

    def test_rights(self):
        self.check_rights(self.rights)

    def check_gate(self, gate):
        self.assertEqual(gate["source_lock_sha256"], digest_file(FINAL / "source-lock.json"))
        self.assertEqual((gate["scope"], gate["task"], gate["authority"]),
                         ("CORE_10_PRIVATE", "REVIEW_ONLY", "USER_ATTESTED"))
        self.assertIs(gate["independent_license_verified"], False)
        self.assertEqual(gate["private_use"], ["review", "transcription", "conversion", "local_simulation"])
        self.assertEqual(gate["excluded"], ["publication", "redistribution"])
        self.assertEqual(gate["not_in_scope"], ["other_sources", "third_party_transfer", "external_model_execution", "P2"])
        for field in ("source_reviewed", "canonical_patches", "originals_imported", "games_played"):
            self.assertIs(type(gate[field]), int)
            self.assertEqual(gate[field], 0)
        self.assertEqual(gate["gates"], {
            "P0": "PARTIAL", "P1_SYNTHETIC": "PASS", "P1_PRIVATE_SOURCE_REVIEW": "READY",
            "P1_PRIVATE_STAGING_RIGHTS": "USER_CONFIRMED",
            "P1_DIRECT_IMPORT": "BLOCKED", "P1_VERIFIED_ORIGINAL_DATA": "BLOCKED",
            "FULL-STRICT": "BLOCKED", "FULL-ADJUDICATED": "BLOCKED",
            "seat_isolation": "UNRESTRICTED", "competitive": "BLOCKED", "P2": "NOT_STARTED"})

    def test_gate(self):
        self.check_gate(self.gate)

    def check_holds(self, holds):
        self.assertCountEqual([h["id"] for h in holds], list(self.baseline))
        for h in holds:
            self.assertEqual(h["status"], "UNRESOLVED")
            self.assertEqual(h["decision_ids"], self.baseline[h["id"]]["decision_ids"])
            self.assertIn(h["reviewer"], {"qa", "source_check"})
            for key in ("locator", "observed", "decision", "blocked", "release_test"):
                self.assertTrue(h[key].strip())
            self.assertTrue(h["pdf"])
            for source, pages in h["pdf"].items():
                self.assertIn(source, self.sources)
                self.assertTrue(pages)
                for page in pages:
                    self.assertIs(type(page), int)
                    self.assertTrue(1 <= page <= self.sources[source]["pdf_pages"])

    def test_holds_and_validation(self):
        self.assertEqual(len(self.baseline), 6)
        self.check_holds(self.holds)
        matrix = rows(HERE / "validation.csv")
        self.assertCountEqual([r["id"] for r in matrix], [f"V{i:02}" for i in range(1, 13)])
        for r in matrix:
            self.assertIn(r["strict_status"], {"BLOCKED", "NOT_RUN"})
            self.assertTrue(r["acceptance"].strip())
            self.assertTrue(set(r["holds"].split()) <= set(self.baseline))
        self.assertEqual(set().union(*(r["holds"].split() for r in matrix)), set(self.baseline))

    def check_samples(self, samples):
        route = {r["link_id"]: r for r in self.routes}
        self.assertEqual(len(self.routes), 152)
        self.assertEqual(len(route), 152)
        expected = {"SEP-071-1": ("TYPO", "1"), "SEP-074-1": ("CLARIFICATION", "1"),
                    "SEP-075-1": ("CROSS_REFERENCE", "2")}
        self.assertCountEqual([s["link_id"] for s in samples], list(expected))
        for sample in samples:
            r = route[sample["link_id"]]
            self.assertEqual((sample["kind"], sample["locations"]), expected[sample["link_id"]])
            self.assertEqual((r["review"], r["route"], r["locator"]), ("LOCATOR_ONLY", "SOURCE_CHECK", sample["case"]))
            for key in ("base_id", "base_pdf", "source_id", "pdf_page"):
                self.assertEqual(sample[key], r[key])
            self.assertEqual((sample["reviewer_a"], sample["reviewer_b"]), ("root", "qa"))
            self.assertEqual((sample["stage"], sample["strict_resolution"], sample["applied"]),
                             ("CROSS_READ_ONLY", "UNRESOLVED", "NO"))
        for r in self.routes:
            self.assertEqual((r["strict_resolution"], r["applied"]), ("UNRESOLVED", "NO"))
        pending = Counter((r["route"], r["base_id"]) for r in self.routes
                          if r["review"] == "LOCATOR_ONLY" and r["link_id"] not in expected)
        self.assertEqual(pending, {("SOURCE_CHECK", "land-rules"): 65,
                                   ("SOURCE_CHECK", "air-logistics-rules"): 25,
                                   ("OTHER_START", "air-logistics-rules"): 8,
                                   ("COUNTER_CHECK", "counters"): 6})

    def test_errata(self):
        self.check_samples(self.samples)

    def test_negative_controls(self):
        # Each check above also runs on unchanged inputs to rule out vacuous rejection.
        for field, bad in (("publication", "YES"), ("redistribution", "YES"),
                           ("independent_license", "VERIFIED"), ("sha256", "0"*64)):
            with self.subTest(field=field), self.assertRaises(AssertionError):
                self.check_rights([dict(self.rights[0], **{field: bad}), *self.rights[1:]])
        with self.assertRaises(AssertionError):
            self.check_rights(self.rights + [dict(self.rights[0], source_id="ia-original")])
        with self.assertRaises(AssertionError):
            self.check_gate(dict(self.gate, gates={**self.gate["gates"], "FULL-STRICT": "PASS"}))
        with self.assertRaises(AssertionError):
            self.check_holds(self.holds[1:])
        for patch in ({"pdf": {"maps": [6]}}, {"status": "RESOLVED"}):
            with self.subTest(patch=patch), self.assertRaises(AssertionError):
                self.check_holds([dict(self.holds[0], **patch), *self.holds[1:]])
        for patch in ({"applied": "YES"}, {"base_pdf": "1"}, {"reviewer_b": "root"}):
            with self.subTest(patch=patch), self.assertRaises(AssertionError):
                self.check_samples([dict(self.samples[0], **patch), *self.samples[1:]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
