from collections import Counter
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE),str(BASE.parent/"p1-r10")]
import custody as store
import intake as stage


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = stage.build()
        cls.rows = store.unique(cls.doc["register"])

    def test_fingerprint(self):
        self.assertEqual(store.digest(self.doc),stage.CONTENT)
        self.assertEqual(store.digest(store.archive(stage.NUM-1,stage.PARENT)["register"]),
                         self.doc["previous_register"])

    def test_rights(self):
        for key in ("new_approvals","new_applied","strict_approvals","rules_applied",
                    "engine_input","game_ready"):
            self.assertFalse(self.doc[key])
        self.assertEqual(len(self.doc["holds"]),6)
        self.assertEqual(set(self.doc["holds"].values()),{"UNRESOLVED"})
        self.assertEqual(self.doc["distribution"],"EXCLUDED")

    def test_registry(self):
        self.assertEqual(len(self.rows),152)
        self.assertEqual(sum(r["applied"] for r in self.rows.values()),22)
        self.assertTrue(all(r["strict"]=="UNRESOLVED" and r["status"]!="PENDING"
                            for r in self.rows.values()))
        self.assertEqual(Counter(r["priority"] for r in self.rows.values()
                                 if r["priority"] and not r["applied"]),{1:32,2:64,3:15})

    def test_frozen(self):
        with TemporaryDirectory(dir=stage.LOCAL) as path, patch.object(stage,"DEST",Path(path)/"run"):
            _,anchor = store.encode(stage,self.doc)
            with self.assertRaisesRegex(ValueError,"ANCHOR"):
                store.seal(stage,self.doc,"0"*64)
            store.seal(stage,self.doc,anchor)
            with self.assertRaises(FileExistsError):
                store.seal(stage,self.doc,anchor)
            (stage.DEST/"extra").write_bytes(b"!")
            with self.assertRaisesRegex(ValueError,"MEMBERS"):
                store.compare(stage,store.encode(stage,self.doc)[0])

    def test_changed_input(self):
        with self.assertRaisesRegex(ValueError,"CONTENT"):
            store.encode(stage,{**self.doc,"engine_input":True})

    def test_populations(self):
        rows = self.doc["decisions"]
        self.assertEqual(Counter(r["owner"] for r in rows),{"T":15,"R":14,"B":7})
        self.assertEqual(len(store.unique(rows)),36)
        self.assertEqual(self.doc["summary"]["revised"],0)

    def test_previews(self):
        changes = self.doc["candidates"]
        self.assertEqual(len(store.unique(changes)),4)
        for r in changes:
            self.assertFalse(r["approved"] or r["applied"])
            self.assertNotEqual(r["before"],r["proposed"])
            self.assertEqual(self.rows[r["link"]]["priority"],3)

    def test_dependency(self):
        needs = [r for r in self.doc["links"] if r["required"]]
        self.assertEqual([(r["source"],r["target"],r["applied"]) for r in needs],
                         [("SEP-068-1","SEP-067-1",False)])

    def test_controls(self):
        controls = store.header(8)["controls"]
        with self.assertRaisesRegex(ValueError,"BOUNDARY"):
            stage.controls({**controls,"boundary_disagreements":[]})
        with self.assertRaisesRegex(ValueError,"FORMULA"):
            stage.controls({**controls,"formula_matches":[0,2,0]})

    def test_return_guard(self):
        r = store.header(8)["bindings"]["returns"][0]
        events = store.unique(store.table(5,"arrivals")+store.table(5,"schedule"))
        events[r["return"]]["requires_actual_withdrawal"] = False
        with self.assertRaisesRegex(ValueError,"RETURN"):
            stage.chain(r,events)

    def test_coverage(self):
        notes = store.notes(stage)
        notes["R"][0] = notes["T"][0]
        with self.assertRaises(ValueError):
            stage.coverage(notes,self.doc["decisions"])

    def test_limits(self):
        self.assertEqual(Counter(r["status"] for r in self.rows.values() if r["priority"]==3),
                         {"SUPPORTED":9,"NO_EDIT":2,"PROFILE_ONLY":2,"SPLIT":2})
        self.assertEqual(sum(r["status"]=="HOLD" for r in self.rows.values()),3)
