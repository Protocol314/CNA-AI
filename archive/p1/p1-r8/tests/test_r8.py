"""Private fixtures are required. Avoid echoing transcription data in failures."""
from copy import deepcopy
from functools import cache
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import source8 as src
import review8 as work
import vault8 as vault


@cache
def fixture():
    old,prev,parent = src.parent()
    raw = src.readings()
    return old,prev,parent,raw,work.assemble(old,prev,parent,raw)


class Adjudication(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old,cls.prev,cls.parent,cls.raw,cls.doc = fixture()

    def test_population(self):
        info = work.summary(self.doc)
        self.assertEqual((info["references"],info["reheard"],info["untouched"],
                          info["other_deferred"]),(152,21,122,90))
        self.assertEqual(sum(info["rulings"].values()),21)

    def test_authority(self):
        info = work.summary(self.doc)
        self.assertEqual((info["approved_links"],info["approved_fields"]),(9,12))
        self.assertEqual((info["existing_links"],info["existing_fields"]),(13,14))
        self.assertFalse(info["new_applied"] or info["engine_input"] or info["strict_approvals"])
        self.assertEqual(info["strict"],"BLOCKED")
        self.assertEqual(list(info["holds"].values()),["UNRESOLVED"]*6)

    def test_register_retention(self):
        for before,after in zip(self.parent["register"],self.doc["register"],strict=True):
            self.assertTrue(after["prior"]==src.digest(before))
            self.assertEqual(before["local_applied"],after["local_applied"])
            self.assertFalse(after["strict_approved"] or after["applies_to_rules"])
        self.assertEqual(self.doc["values_hash"],src.digest(self.parent["values"]))

    def test_comparison(self):
        fields = self.doc["approvals"]
        self.assertEqual([i for i,r in enumerate(fields,1) if not r["exact"]],[1])
        self.assertTrue(all(r["agreed"] and r["approved"] and not r["applied"] for r in fields))

    def test_no_recursive_reference(self):
        fields = [r for r in self.doc["approvals"] if r["link"]=="SEP-014-1"]
        self.assertEqual([r["guard"] for r in fields],["NO_AUTO_FOLLOW"])

    def test_independent_reads_required(self):
        for key,col,val in (("X",1,"?"),("Y",2,"?"),("Y",4,[]),("X",0,2)):
            raw = deepcopy(self.raw)
            raw[key][0][col] = val
            with self.assertRaises(ValueError):
                work.compare(self.parent,raw)

    def test_no_normalization_elsewhere(self):
        raw = deepcopy(self.raw)
        raw["Y"][1][2] = raw["Y"][1][2].lower()
        with self.assertRaises(ValueError):
            work.compare(self.parent,raw)

    def test_changed_scope(self):
        for key in ("field","page","scope","before","source_hash","face","page_hash"):
            parent = deepcopy(self.parent)
            parent["candidates"][2][key] = "?"
            with self.assertRaises(ValueError):
                work.compare(parent,self.raw)

    def test_batch(self):
        batch = self.doc["approvals"]
        values = {r["id"]:r["before"] for r in batch}
        self.assertEqual(work.preview(batch,values,set()),self.doc["preview"])
        self.assertTrue(all(values[r["id"]]==r["before"] for r in batch))
        self.assertFalse(self.doc["preview"]["persisted"])

    def test_coupling_order_and_replay(self):
        batch = self.doc["approvals"]
        values = {r["id"]:r["before"] for r in batch}
        for bad in (batch[:-1],batch[:2]+batch[3:],batch[:4]+batch[5:],batch[::-1],batch+batch[:1]):
            with self.assertRaises(ValueError):
                work.preview(bad,values,set())
        with self.assertRaises(ValueError):
            work.preview(batch,values,{batch[0]["id"]})

    def test_stale_or_foreign_values(self):
        batch = self.doc["approvals"]
        values = {r["id"]:r["before"] for r in batch}
        for bad in ({},values|{"?":"?"},values|{batch[0]["id"]:batch[0]["proposed"]}):
            with self.assertRaises(ValueError):
                work.preview(batch,bad,set())

    def test_unsupported_authority(self):
        batch = deepcopy(self.doc["approvals"])
        values = {r["id"]:r["before"] for r in batch}
        for key in ("strict","guard","link","proposed","approved","scope","applied","id"):
            changed = deepcopy(batch)
            changed[3][key] = "?"
            with self.assertRaises(ValueError):
                work.preview(changed,values,set())

    def test_dependency_preserved(self):
        rows = {r["id"]:r for r in self.doc["decisions"]}
        self.assertEqual(rows["SEP-068-1"]["depends_on"],["SEP-067-1"])
        self.assertFalse(rows["SEP-068-1"]["approved"])
        self.assertTrue(all(not r["approved"] for r in rows.values() if r["id"] in work.HOLDS))

    def test_no_implicit_prerequisite_clearance(self):
        parent = deepcopy(self.parent)
        dependent = work.one(parent["queue"],id="SEP-068-1")
        dependent["depends_on"] = []
        with self.assertRaises(ValueError):
            work.rehear(parent,self.raw)

    def test_missing_evidence_page(self):
        raw = deepcopy(self.raw)
        raw["S"][0][-1].pop(0)
        with self.assertRaises(ValueError):
            work.rehear(self.parent,raw)

    def test_hold_set(self):
        for change in ("duplicate","missing","promote"):
            raw = deepcopy(self.raw)
            if change=="duplicate":
                raw["R"].append(raw["R"][0])
            elif change=="missing":
                raw["N"].pop()
            else:
                raw["S"][0][1]="APPROVE"
            with self.assertRaises(ValueError):
                work.rehear(self.parent,raw)

    def test_dice_domain(self):
        self.assertEqual(self.doc["controls"]["dice"],dict(outcomes=36,overlap=6,
                                                           after_overlap=0,missing=0))

    def test_contradictory_operator(self):
        self.assertEqual(self.doc["controls"]["formula_matches"],[0,0,2])

    def test_calendar(self):
        controls = self.raw["controls"]
        self.assertEqual(self.doc["controls"]["boundary_disagreements"],controls["difference"])

    def test_changed_control(self):
        for key in ("intervals","drops","adjacent","examples","formula","difference","bounds"):
            spec = deepcopy(self.raw["controls"])
            if key in ("examples","formula"):
                spec[key][0][1] += 1
            else:
                spec[key].reverse()
            with self.subTest(key=key),self.assertRaises(ValueError):
                work.controls(spec,self.doc["approvals"])

    def test_quarantine(self):
        obs = self.doc["bindings"]["observation"]
        origin = self.parent["bindings"]["OA-3-origin"]
        self.assertEqual(obs["initial"],origin["start"])
        self.assertTrue(obs["read"]!=origin["printed"] and not obs["applied"])

    def test_no_duplicate_initial(self):
        start = self.doc["bindings"]["observation"]["initial"]
        event = work.one(self.prev["arrivals"],id=start)
        prev = self.prev|{"arrivals":self.prev["arrivals"]+[event]}
        with self.assertRaises(ValueError):
            work.bind(self.old,prev,self.parent,self.raw["controls"])

    def test_actual_withdrawal(self):
        for field,value in (("requires_actual_withdrawal",False),("predecessors",[])):
            target = self.doc["bindings"]["returns"][0]["return"]
            prev = {**self.prev,"schedule":[r|{field:value} if r["id"]==target else r
                                          for r in self.prev["schedule"]]}
            with self.assertRaises(ValueError):
                work.bind(self.old,prev,self.parent,self.raw["controls"])

    def test_source_tamper(self):
        with self.assertRaises(ValueError):
            src.checked(src.PRIVATE/"X.json",src.PINS["Y"])


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = fixture()[-1]
        cls.frames,cls.anchor = vault.encode(cls.doc)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=src.PRIVATE)
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name)/"fixture"
        override = patch.object(vault,"DEST",self.dest)
        override.start()
        self.addCleanup(override.stop)

    def test_wrong_anchor(self):
        with self.assertRaises(ValueError):
            vault.seal(self.doc,"0"*64)
        self.assertFalse(self.dest.exists())

    def test_single_writer(self):
        vault.seal(self.doc,self.anchor)
        with self.assertRaises(FileExistsError):
            vault.seal(self.doc,self.anchor)
        self.assertEqual(vault.verify(self.doc,self.anchor),self.anchor)

    def test_no_applied_or_unreviewed_output(self):
        for key,value in (("new_applied",1),("strict_approvals",1),("decisions",[]),("register",[])):
            with self.assertRaises(ValueError):
                vault.encode(self.doc|{key:value})

    def test_interrupted_write(self):
        with patch.object(vault,"write_once",side_effect=OSError),self.assertRaises(OSError):
            vault.seal(self.doc,self.anchor)
        with self.assertRaises(ValueError):
            vault.verify(self.doc,self.anchor)
        self.assertFalse((self.dest/"manifest.json").exists())

    def test_extra_file(self):
        vault.seal(self.doc,self.anchor)
        (self.dest/"unlisted").touch()
        with self.assertRaises(ValueError):
            vault.verify(self.doc,self.anchor)

    def test_changed_bytes(self):
        vault.seal(self.doc,self.anchor)
        (self.dest/"review.csv").write_bytes(b"?")
        with self.assertRaises(ValueError):
            vault.verify(self.doc,self.anchor)
