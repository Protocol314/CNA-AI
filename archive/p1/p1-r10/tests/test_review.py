import unittest
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from copy import deepcopy

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import intake as stage
import custody as store


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = stage.build()

    def test_population(self):
        self.assertEqual(len(self.doc["register"]),152)
        self.assertEqual(len(self.doc["decisions"]),64)
        self.assertEqual(self.doc["summary"]["unreviewed"],15)
        self.assertEqual(self.doc["summary"]["unapproved"],111)

    def test_no_clearance(self):
        self.assertFalse(any(x["approved"] or x["applied"] for x in self.doc["candidates"]))
        self.assertEqual(sum(x["applied"] for x in self.doc["register"]),22)
        self.assertEqual(self.doc["strict"],"BLOCKED")

    def test_counter_keys(self):
        faces = [x["face"] for x in self.doc["candidates"] if x["face"]]
        self.assertEqual(len({f["id"] for f in faces}),10)
        self.assertEqual(len({f["subject"] for f in faces}),10)

    def test_unique_evidence(self):
        rows = self.doc["decisions"]
        self.assertEqual(len({r["id"] for r in rows}),64)
        self.assertTrue(all(r["pages"] and r["limit"] for r in rows))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            store.unique([{"id":"x"},{"id":"x"}])

    def test_reader_sets(self):
        notes = store.notes(stage)
        for key in notes:
            bad = deepcopy(notes)
            bad[key].pop()
            with self.assertRaises(ValueError):
                stage.coverage(bad)

    def test_no_unread_target(self):
        with self.assertRaises(ValueError):
            stage.target(["OTHER","field","a","b"],{"source:1":"hash"},set())

    def test_no_repeated_target(self):
        seen = set()
        candidate = ["source:1","key","x","y"]
        stage.target(candidate,{"source:1":"hash"},seen)
        with self.assertRaises(ValueError):
            stage.target(candidate,{"source:1":"hash"},seen)

    def test_equal_values(self):
        with self.assertRaises(ValueError):
            stage.target(["source:1","key","x","x"],{"source:1":"hash"},set())

    def test_wrong_anchor(self):
        with self.assertRaises(ValueError):
            store.seal(stage,self.doc,"0"*64)

    def test_extra_file_and_repeat(self):
        with tempfile.TemporaryDirectory(dir=stage.LOCAL) as tmp:
            with patch.object(stage,"DEST",Path(tmp)/"isolated"):
                anchor = store.encode(stage,self.doc)[1]
                store.seal(stage,self.doc,anchor)
                with self.assertRaises(FileExistsError):
                    store.seal(stage,self.doc,anchor)
                (stage.DEST/"extra").touch()
                with self.assertRaises(ValueError):
                    store.verify(stage,self.doc,anchor)

    def test_rebuilt_content(self):
        for bad in ({"decisions":[]},{"strict":"PASS"},{"rollout":True}):
            with self.assertRaises(ValueError):
                store.encode(stage,self.doc|bad)
