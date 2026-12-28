import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

import review_archive as archive
from inputs import IntegrityError
from staging import build


class ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = build()
        cls.frames, cls.anchor = archive.encode(cls.package)

    def test_real_round_trip_and_byte_pinning(self):
        self.assertEqual(archive.verify_frames(self.frames, self.anchor), self.package)
        self.assertEqual(len(self.frames["events.jsonl"].splitlines()), 7)
        with self.assertRaises(IntegrityError):
            archive.verify_frames(self.frames, "0"*64)

    def test_tamper_and_truncation(self):
        for file in self.frames:
            for data in (b"", self.frames[file][:-1], self.frames[file] + b" "):
                with self.subTest(file=file), self.assertRaises(IntegrityError):
                    archive.verify_frames({**self.frames, file: data}, self.anchor)
        extra = dict(self.frames, extra=b"x")
        with self.assertRaises(IntegrityError):
            archive.verify_frames(extra, self.anchor)

    def test_out_of_order_events(self):
        lines = self.frames["events.jsonl"].splitlines(keepends=True)
        frames = {**self.frames, "events.jsonl": b"".join(lines[::-1])}
        with self.assertRaises(IntegrityError):
            archive.verify_frames(frames, self.anchor)

    def test_fixed_path_and_write_once_synthetic(self):
        for invalid in ("..", "AR001", "review-1", "review-000", "../review-001", "review-001/xx", "review-１２３"):
            with self.assertRaises(ValueError):
                archive.directory(invalid)
        with TemporaryDirectory() as folder:
            dest = Path(folder) / "review-009"
            frames = {k: b"synthetic" for k in self.frames}
            archive.commit(dest, frames)
            with self.assertRaises(FileExistsError):
                archive.commit(dest, {k: b"new" for k in frames})
            self.assertEqual((dest/"manifest.json").read_bytes(), b"synthetic")

    def test_partial_write_never_publishes_manifest(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder) / "review-003"
            frames = {k: b"synthetic" for k in self.frames}
            with patch.object(archive.os, "fsync", side_effect=OSError), self.assertRaises(OSError):
                archive.commit(dest, frames)
            self.assertFalse((dest/"manifest.json").exists())

    def test_manifest_sync_failure_is_incomplete(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder) / "review-003"
            frames = {k: b"synthetic" for k in self.frames}
            faults = [None] * (len(frames) - 1) + [OSError()]
            with patch.object(archive.os, "fsync", side_effect=faults), self.assertRaises(OSError):
                archive.commit(dest, frames)
            self.assertFalse((dest/"manifest.json").exists())

    def test_directory_members_checked_before_read(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder) / "review-003"
            archive.commit(dest, {k: b"synthetic" for k in self.frames})
            (dest / "unexpected").write_bytes(b"synthetic")
            with patch.object(archive, "directory", return_value=dest), self.assertRaisesRegex(IntegrityError, "MEMBERS"):
                archive.load("review-003", self.anchor)
