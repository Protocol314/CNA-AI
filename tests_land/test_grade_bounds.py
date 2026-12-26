from copy import deepcopy
import unittest

from land import grade_bounds
from land.kernel import digest
from tests_land.test_grades import source, special, unit


def battle():
    v = special(2)
    v["units"]["x"] = dict(unit("x","battalion",7,None,7,"line"),side="CW")
    v.update(at=[2,2,1,1],events=[],attacker="AX",parties={"AX":["d"],"CW":["x"]},points={},
             sizes=[["division","brigade3",11],["division","brigade2",12],
                    ["division","battalion",13],["division","company",14],
                    ["brigade","battalion",15],["brigade","company",16],
                    ["battalion","company",17]])
    return v


def change(t,before,after,relation="attached"):
    return dict(time=[2,t,1,1],unit="M",relation=relation,before=before,after=after)


def run(v):
    return grade_bounds.compare(v,expected=digest(v))


class GradeBoundsTests(unittest.TestCase):
    def test_unknown_partial_keeps_both(self):
        v = battle()
        r = run(v)
        self.assertEqual(r["pending"],["M","d"])
        self.assertEqual(r["largest"],{"AX":["brigade","division"],"CW":["battalion"]})
        self.assertEqual(r["shifts"],[13,15])
        self.assertIsNone(r["agreed"])
        self.assertFalse(r["approved"])

    def test_attach_detach_reattach_inclusive(self):
        v = battle()
        v["events"] = [change(2,"d",None),change(3,None,"d")]
        for t,pending in ((1,True),(2,False),(3,True)):
            v["at"][1] = t
            r = run(v)
            self.assertEqual(r["pending"],["M","d"] if pending else ["M"])
            self.assertEqual(r["agreed"],None if pending else 15)
            self.assertEqual(r["direct"]["d"],["B","M"] if pending else ["B"])

    def test_assignment_only_never_changes_grade(self):
        v = battle()
        v["events"] = [change(2,"d",None,"assigned")]
        self.assertEqual(run(v)["shifts"],[13,15])

    def test_large_parent_decided_both_ways(self):
        v = battle()
        v["units"].update(source()["units"])
        v["units"]["d"]["maximum"] = 3
        self.assertEqual(run(v)["agreed"],13)
        v["units"]["A"]["attached"] = None
        v["units"]["B"]["attached"] = None
        v["units"]["B0"]["attached"] = "d"
        self.assertEqual(run(v)["agreed"],15)
        self.assertEqual(run(v)["direct"]["d"],["M"])

    def test_largest_root_masks_pending_small_counter(self):
        v = battle()
        v["units"]["M"]["attached"] = None
        v["parties"]["AX"].append("M")
        self.assertEqual(run(v)["agreed"],15)
        v["attacker"] = "CW"
        self.assertEqual(run(v)["agreed"],-15)

    def test_integrated_whole_as_opponent_to_division(self):
        v = battle()
        for k,u in source()["units"].items():
            v["units"]["o"+k] = dict(u,physical="o"+u["physical"],side="CW",
                assigned=None if not u["assigned"] else "o"+u["assigned"],
                attached=None if not u["attached"] else "o"+u["attached"])
        v["parties"]["CW"] = ["od"]
        v["units"]["M"].update(attached=None,current=7)
        v["parties"]["AX"] = ["M"]
        self.assertTrue(run(v)["missing"])
        v["points"]["M"] = 3
        self.assertEqual(run(v)["agreed"],-11)
        v["parties"]["AX"].append("d")
        self.assertTrue(run(v)["missing"])
        self.assertIsNone(run(v)["agreed"])
        v["points"]["d"] = 2
        with self.assertRaisesRegex(ValueError,"CM_POINTS"):
            run(v)

    def test_two_brigades_of_distinct_value(self):
        v = battle()
        v["units"]["M"].update(attached=None,current=7)
        v["units"]["B"]["attached"] = None
        v["parties"]["AX"] = ["B","M"]
        v["points"] = {"B":2,"M":3}
        self.assertEqual(run(v)["largest"]["AX"],["brigade2","brigade3"])
        self.assertEqual(run(v)["agreed"],15)

    def test_future_invalid_relationship(self):
        v = battle()
        v["events"] = [change(3,None,"d")]
        with self.assertRaisesRegex(ValueError,"AO_STALE"):
            run(v)
        v["events"] = [dict(change(3,"B","M"),unit="B0")]
        with self.assertRaisesRegex(ValueError,"BO_DUPLICATED_CONTENT"):
            run(v)

    def test_not_known_and_unverified_pair(self):
        v = battle()
        v["units"]["M"]["known"] = False
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_BO_ATTACHMENT"):
            run(v)
        v["units"]["M"]["known"] = True
        v["pair"]["M"] = "other"
        with self.assertRaisesRegex(ValueError,"BO_SINGLE"):
            run(v)

    def test_not_parties(self):
        for p in ([],["B"],["M","d"],["x"],["d","d"],["?"]):
            with self.subTest(p=p), self.assertRaisesRegex(ValueError,"CM_PARTY"):
                v = battle()
                v["parties"]["AX"] = p
                run(v)

    def test_size_table(self):
        for new in (["company","division",2],["division","company",True],
                    ["division","company",0],["division","brigade2",2],[]):
            v = battle()
            v["sizes"][3] = new
            with self.assertRaisesRegex(ValueError,"CM_TABLE"):
                run(v)

    def test_manifest_no_input_mutation_or_override(self):
        v = battle()
        saved = deepcopy(v)
        r = run(v)
        r["direct"]["d"].clear()
        self.assertEqual(v,saved)
        v["attacker"] = "CW"
        with self.assertRaisesRegex(ValueError,"CM_MANIFEST"):
            grade_bounds.compare(v,expected=digest(saved))
        with self.assertRaisesRegex(ValueError,"CM_INPUT"):
            run(v|{"shell":False})
