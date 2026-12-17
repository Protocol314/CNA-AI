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
if stage.BASE != BASE:
    raise ImportError("R12 implementation missing")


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

    def test_seams(self):
        rows = store.unique(self.doc["seams"])
        self.assertEqual(set(rows),{s+f"{i:02}" for s in ("AB","BC","CD","DE") for i in range(1,61)})
        self.assertEqual(Counter(r["last"] for r in rows.values()),{2:202,3:10,4:2,5:6,6:20})
        self.assertTrue(all(not any(r[k] for k in ("movement","placement","create_cell","merge"))
                            for r in rows.values()))

    def test_map_parent(self):
        edges = store.table(5,"edges")
        edges[0]["prior_hash"] = "0"*64
        with self.assertRaisesRegex(ValueError,"MAP_PARENT"):
            stage.geography(edges)

    def test_internal_edge(self):
        edge = self.doc["internal_edge"]
        self.assertEqual(edge["scope"],"UNDIRECTED_EDGE")
        self.assertFalse(edge["propagate"] or edge["strict_approved"])

    def test_oa(self):
        self.assertEqual(Counter(r["role"] for r in self.doc["oa"]),
                         {"PRIMARY":1011,"ALIAS":16,"NO_SUBJECT":6})
        self.assertEqual(sum(bool(r["recheck"]) for r in self.doc["oa"]),1)
        self.assertEqual(sum(bool(r["roster"]) for r in self.doc["oa"]),43)

    def test_faces(self):
        faces = self.doc["faces"]
        self.assertEqual(len({tuple(f["position"]) for f in faces}),1014)
        self.assertEqual(sum(r["primary"] for r in faces),1011)
        self.assertEqual(sum(len(r["slots"]) for r in faces),2)

    def test_missing_face(self):
        with self.assertRaisesRegex(ValueError,"FACE"):
            stage.identify(store.table(5,"entries")[0],{},{})

    def test_duplicated_event(self):
        with self.assertRaisesRegex(ValueError,"DUPLICATE"):
            store.unique(self.doc["events"]+self.doc["events"][:1])

    def test_timeline(self):
        events = self.doc["events"]
        self.assertEqual(len(events),525)
        self.assertEqual([e["at"] for e in events],sorted(e["at"] for e in events))
        self.assertEqual(sum(e["row"] is None for e in events),6)
        self.assertEqual(sum(e["rebound"] for e in events),2)
        self.assertEqual(len(self.doc["superseded"]),1)

    def test_cycle(self):
        events = store.unique(self.doc["events"])
        e = next(r for r in events.values() if r["kind"]=="return")
        with self.assertRaisesRegex(ValueError,"PREDECESSOR"):
            stage.chronology(dict(e,predecessors=[e["id"]]),events)

    def test_return(self):
        events = store.unique(self.doc["events"])
        e = next(r for r in events.values() if r["kind"]=="return")
        with self.assertRaisesRegex(ValueError,"RETURN"):
            stage.chronology(dict(e,requires_actual_withdrawal=False),events)

    def test_hq(self):
        for r in self.doc["relations"]:
            self.assertFalse(r["create_event"] or r["scenario_as_event"])
            self.assertIsNone(r["independent_return"])
        self.assertEqual(len(self.doc["members"]),4)
        self.assertEqual(len(self.doc["exceptions"]),2)

    def test_missing_actor(self):
        self.assertEqual(sum(m["subject"] is None for m in self.doc["mentions"]),14)
        self.assertTrue(all(e["subject"] for e in self.doc["events"]))

    def test_dates(self):
        with self.assertRaisesRegex(ValueError,"DATE"):
            stage.chronology(dict(self.doc["events"][0],at=[112,1]),{})

    def test_preservation(self):
        self.assertEqual(self.doc["fields"],store.table(9,"transcript"))
        self.assertEqual(len(self.doc["proposals"]),44)
        self.assertTrue(all(not r["applied"] and not r["approved"] for r in self.doc["proposals"]))
        self.assertEqual(self.doc["register"],store.table(11,"register"))
