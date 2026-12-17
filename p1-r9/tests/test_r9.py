"""P1-R9 regression and boundary checks. No source values in test names."""
from copy import deepcopy
from functools import cache
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import source9 as src
import review9 as work
import vault9 as vault


@cache
def fixture():
    parents = src.parents()
    notes = src.readings()
    return (*parents,notes,work.assemble(*parents,notes))


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old,cls.events,cls.r7,cls.r8,cls.notes,cls.doc = fixture()

    def test_totals(self):
        info = work.summary(self.doc)
        self.assertEqual((info["references"],info["positions"],info["preserved"]),(152,31,5))
        self.assertEqual((info["added_links"],info["added_fields"]),(9,12))
        self.assertEqual((info["applied_links"],info["applied_fields"]),(22,26))

    def test_scope(self):
        self.assertFalse(any(self.doc[k] for k in ("strict_approvals","rules_applied","engine_input",
                                                   "game_ready","new_approvals")))
        self.assertEqual(self.doc["strict"],"BLOCKED")
        self.assertEqual(self.doc["distribution"],"EXCLUDED")
        self.assertEqual(self.doc["holds"],{f"H0{n}":"UNRESOLVED" for n in range(1,7)})
        self.assertTrue(all(not r["strict_approved"] and not r["applies_to_rules"]
                            and r["strict"]=="UNRESOLVED" for r in self.doc["register"]))

    def test_r7_preserved(self):
        self.assertTrue(self.doc["transcript"][:19]==self.r7["transcript"])
        self.assertTrue(self.r7["values"].items()<=self.doc["values"].items())
        self.assertEqual(self.doc["r7_journal"],src.digest(self.r7["journal"]))

    def test_replay(self):
        state = work.start(self.r7,self.r8)
        original = state.copy()
        result = work.apply_batch(self.r7,self.r8,state,set())
        self.assertEqual(state,original)
        self.assertTrue(result["values"]==self.doc["values"])
        self.assertEqual(work.reverse(result["values"],result["journal"]),original)
        self.assertEqual(src.digest({r["slot"]:r["after"] for r in result["journal"]}),
                         self.r8["preview"]["after"])

    def test_no_partial_or_reordered_group(self):
        batch = self.r8["approvals"]
        state = work.start(self.r7,self.r8)
        for bad in (batch[:2]+batch[3:],batch[:4]+batch[5:],batch[:-1],batch[::-1],batch+batch[:1]):
            with self.assertRaises(ValueError):
                work.apply_batch(self.r7,self.r8|{"approvals":bad},state,set())

    def test_changed_authorization(self):
        for key in ("scope","approved","guard","field","face","before","proposed","source_hash",
                    "page_hash","authority","link","applied","id","parent"):
            altered = deepcopy(self.r8)
            altered["approvals"][2][key] = "?"
            with self.subTest(key=key),self.assertRaises(ValueError):
                work.apply_batch(self.r7,altered,work.start(self.r7,self.r8),set())

    def test_inner_field_checks(self):
        state = work.start(self.r7,self.r8)
        for key in ("approved","guard","scope","page","page_hash","field","face","restriction",
                    "authority","link","id","proposed","before","sequence","source_hash"):
            altered = deepcopy(self.r8)
            altered["approvals"][2][key] = "?"
            with self.subTest(key=key),self.assertRaises(ValueError):
                work.validate_targets(self.r7,altered,state)

    def test_inner_order_and_group_checks(self):
        state = work.start(self.r7,self.r8)
        altered = deepcopy(self.r8)
        altered["approvals"].reverse()
        with self.assertRaisesRegex(ValueError,"FIELD"):
            work.validate_targets(self.r7,altered,state)
        altered = deepcopy(self.r8)
        work.one(altered["decisions"],id="COUNTER-8")["fields"].reverse()
        with self.assertRaisesRegex(ValueError,"PAIR"):
            work.validate_targets(self.r7,altered,state)
        altered["approvals"].pop()
        with self.assertRaisesRegex(ValueError,"COUNT"):
            work.validate_targets(self.r7,altered,state)

    def test_stale_and_foreign_values(self):
        state = work.start(self.r7,self.r8)
        for k in (next(iter(self.r7["values"])),self.r8["approvals"][-1]["id"]):
            for bad in ({},state|{"?":"?"},state|{k:"?"}):
                with self.assertRaises(ValueError):
                    work.apply_batch(self.r7,self.r8,bad,set())

    def test_duplicate_and_reentry(self):
        with self.assertRaises(ValueError):
            work.apply_batch(self.r7,self.r8,self.doc["values"],set())
        with self.assertRaises(ValueError):
            work.apply_batch(self.r7,self.r8,work.start(self.r7,self.r8),{self.doc["journal"][0]["slot"]})

    def test_reverse_tamper(self):
        for field in ("post","pre","after","before","n"):
            log = deepcopy(self.doc["journal"])
            log[4][field] = "?"
            with self.assertRaises(ValueError):
                work.reverse(self.doc["values"],log)

    def test_target_restrictions(self):
        self.assertEqual([(r["link"],r["guard"]) for r in self.doc["journal"]],
                         [(r["link"],r["guard"]) for r in self.r8["approvals"]])
        self.assertEqual(len({r["slot"] for r in self.doc["transcript"]}),31)
        self.assertTrue(all(not r["propagate"] for r in self.doc["journal"]))

    def test_unchanged_source_proof(self):
        for srcrow,row in zip(self.r8["register"],self.doc["register"],strict=True):
            self.assertEqual(row["prior"],src.digest(srcrow))
            self.assertEqual(row["local_applied"],srcrow["local_applied"] or srcrow["approved_next"])
            self.assertFalse(row["approved_next"])

    def test_remaining_population(self):
        info = work.summary(self.doc)
        self.assertEqual(info["reviewed"],11)
        self.assertEqual(info["outside_review"],{"2":64,"3":15})
        self.assertEqual(info["still_unapproved"],111)
        self.assertEqual(sum(info["outcomes"].values()),11)
        self.assertTrue(all(not d["applied"] and not d["approved"] for d in self.doc["decisions"]))

    def test_note_tamper(self):
        for who in self.notes:
            raw = deepcopy(self.notes)
            row = raw[who] if who=="C" else raw[who][0]
            row[2] += "?"
            with self.assertRaises(ValueError):
                work.review(self.r7,self.r8,raw)

    def test_note_coverage(self):
        for op in ("missing","duplicate","wrong_page","unknown","promote"):
            raw = deepcopy(self.notes)
            group = raw["S"]
            if op=="missing":
                group.pop()
            elif op=="duplicate":
                group.append(group[0])
            elif op=="wrong_page":
                group[0][-1].pop(0)
            elif op=="unknown":
                group[1][0] = "?"
            else:
                group[0][1] = "APPROVE"
            with self.assertRaises(ValueError):
                work.review(self.r7,self.r8,raw)

    def test_spelling_is_pending(self):
        candidate = self.doc["candidate"]
        self.assertEqual(candidate["link"],"SEP-103-1")
        self.assertFalse(candidate["applied"] or candidate["approved"])
        self.assertNotIn(candidate["link"],{r["link"] for r in self.doc["transcript"]})
        self.assertTrue(candidate["before"]!=candidate["proposed"])

    def test_predecessor_is_not_clearance(self):
        relation = self.doc["dependency"]
        self.assertEqual((relation["requires"],relation["dependent"]),("SEP-067-1","SEP-068-1"))
        self.assertFalse(relation["ready"] or relation["applied"])
        self.assertEqual(relation["pending"],["SEP-067-1"])
        self.assertNotIn("SEP-068-1",{q["id"] for q in self.doc["decisions"]})

    def test_no_lost_dependency(self):
        parent = deepcopy(self.r8)
        work.one(parent["decisions"],id="SEP-068-1")["depends_on"] = []
        with self.assertRaises(ValueError):
            work.review(self.r7,parent,self.notes)

    def test_roster(self):
        records = self.doc["roster"]
        self.assertEqual(len(records),43)
        for name in ("subject","face","oa"):
            self.assertEqual(len({r[name] for r in records}),43)
        self.assertEqual(sum(r["attachment"] is not None for r in records),2)
        self.assertEqual(len({r["event"] for r in records}),3)

    def test_alias_is_not_arrival(self):
        record = next(r for r in self.doc["roster"] if r["attachment"])
        for field,value in (("kind","arrive"),("flags",[]),("row","?")):
            rows = [r|{field:value} if r["id"]==record["attachment"] else r
                    for r in self.events["arrivals"]]
            with self.assertRaises(ValueError):
                work.roster(self.old,self.events|{"arrivals":rows},self.r7)

    def test_duplicate_roster(self):
        row = self.doc["roster"][0]
        duplicate = work.one(self.events["arrivals"],id=row["event"])
        for item in (duplicate,duplicate|{"subject":row["subject"],"id":"?"}):
            with self.assertRaises(ValueError):
                work.roster(self.old,self.events|{"arrivals":self.events["arrivals"]+[item]},self.r7)

    def test_stale_table_date(self):
        event = self.doc["roster"][-1]["event"]
        rows = [r|{"at":[0,0]} if r["id"]==event else r for r in self.events["arrivals"]]
        with self.assertRaises(ValueError):
            work.roster(self.old,self.events|{"arrivals":rows},self.r7)

    def test_no_count_from_marker(self):
        self.assertEqual(work.count_records({"a":2,"b":3},[["a","b"],["a"]]),5)
        with self.assertRaises(ValueError):
            work.count_records({"a":2},[["b"]])

    def test_disclosure_default(self):
        self.assertEqual(work.project({"private":1},"unknown"),{})
        self.assertEqual(work.project({"private":1,"total":9},"summary"),{"total":9})

    def test_disclosure_limits(self):
        sample = {"private":1,"total":5,"source":[2],"composition":3,"estimate":9}
        self.assertEqual(work.project(sample,"estimate"),{"estimate":9})
        self.assertEqual(work.project({"total":{"private":3}},"summary"),{})
        self.assertEqual(work.project({"estimate":True},"estimate"),{})

    def test_distinct_relationship_types(self):
        self.assertEqual(len(work.relationship_keys([("x","p","attach"),("x","p","assign")])),2)
        with self.assertRaises(ValueError):
            work.relationship_keys([("x","p","?")])

    def test_reader_file_pin(self):
        with self.assertRaises(ValueError):
            src.checked(src.PRIVATE/"O.json",src.PINS["S"])


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = fixture()[-1]
        cls.frames,cls.anchor = vault.encode(cls.doc)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=src.PRIVATE)
        self.addCleanup(temp.cleanup)
        self.dest = Path(temp.name)/"revision-test"
        override = patch.object(vault,"DEST",self.dest)
        override.start()
        self.addCleanup(override.stop)

    def test_wrong_anchor(self):
        with self.assertRaises(ValueError):
            vault.publish(self.doc,src.ANCHOR)
        self.assertFalse(self.dest.exists())

    def test_once(self):
        vault.publish(self.doc,self.anchor)
        with self.assertRaises(FileExistsError):
            vault.publish(self.doc,self.anchor)
        self.assertEqual(vault.verify(self.doc,self.anchor),self.anchor)

    def test_reject_changed_fields(self):
        for k,v in (("strict_approvals",1),("transcript",[]),("values",{}),("journal",[]),
                    ("decisions",[]),("dependency",{}),("register",[]),("roster",[])):
            with self.assertRaises(ValueError):
                vault.encode(self.doc|{k:v})

    def test_interrupted(self):
        with patch.object(vault,"write_once",side_effect=OSError),self.assertRaises(OSError):
            vault.publish(self.doc,self.anchor)
        self.assertFalse((self.dest/"manifest.json").exists())
        with self.assertRaises(ValueError):
            vault.verify(self.doc,self.anchor)

    def test_unlisted_file(self):
        vault.publish(self.doc,self.anchor)
        (self.dest/"other").touch()
        with self.assertRaises(ValueError):
            vault.verify(self.doc,self.anchor)

    def test_corrupt(self):
        vault.publish(self.doc,self.anchor)
        (self.dest/"values.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            vault.verify(self.doc,self.anchor)
