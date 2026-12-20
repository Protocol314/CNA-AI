import unittest
from itertools import product

from land import grades
from land.kernel import digest


def unit(key,level,maximum,link=None,n=None,role="hq"):
    return dict(level=level,side="AX",at="here",physical="f."+key,assigned=link,attached=link,
                maximum=maximum,current=n,role=role,known=True)


def source():
    units = {"d":unit("d","division",2)}
    for b in "AB":
        units[b] = unit(b,"brigade",3,"d")
        for i in range(3):
            k = b+str(i)
            units[k] = unit(k,"battalion",6,b,6,"line")
    return dict(units=units,pair={"M":"f.M","N":"f.N"},proof=digest("known"))


def report(v):
    return grades.assess(v,expected=digest(v))["grades"]


def special(n=7):
    v = source()
    v["units"] = {k:r for k,r in v["units"].items() if not k.startswith("A")}
    v["units"]["M"] = unit("M","brigade",7,"d",n,"single")
    return v


class GradesTests(unittest.TestCase):
    def test_threshold_and_cascade(self):
        v = source()
        for a,b,c in product(range(1,7),repeat=3):
            for key,n in zip(("A0","A1","A2"),(a,b,c)):
                v["units"][key]["current"] = n
            r = report(v)
            self.assertEqual(r["A0"]["shell"],a<3)
            self.assertEqual(r["A"]["shell"],sorted((a,b,c))[1]<3)
            self.assertEqual(r["d"]["shell"],r["A"]["shell"])
            self.assertEqual(r["d"]["effective"],"brigade" if r["d"]["shell"] else "division")

    def test_artillery_strictly_below_quarter(self):
        v = source()
        v["units"]["A0"].update(role="artillery",current=2,maximum=8)
        self.assertFalse(report(v)["A0"]["shell"])
        v["units"]["A0"]["current"] = 1
        self.assertEqual(report(v)["A0"]["effective"],"company")

    def test_two_slot_exception(self):
        v = source()
        units = v["units"]
        del units["A2"]
        units["A"]["maximum"] = 2
        units["A1"]["current"] = 1
        self.assertFalse(report(v)["A"]["shell"])
        units["A1"]["attached"] = None
        self.assertTrue(report(v)["A"]["shell"])
        units["A1"]["attached"] = "A"
        units["A0"]["current"] = 1
        self.assertTrue(report(v)["A"]["shell"])

    def test_assigned_head_detached(self):
        v = source()
        v["units"]["A"]["attached"] = None
        r = report(v)
        self.assertTrue(r["d"]["shell"])
        self.assertEqual(r["d"]["counted"],["B"])
        self.assertFalse(r["A"]["shell"])

    def test_direct_battalions_do_not_replace_brigade(self):
        v = source()
        del v["units"]["A"]
        for k in ("A0","A1","A2"):
            v["units"][k].update(attached="d",assigned=None)
        self.assertTrue(report(v)["d"]["shell"])

    def test_actual_not_assigned(self):
        v = source()
        v["units"]["B"]["assigned"] = None
        self.assertEqual(report(v)["d"]["counted"],["A","B"])

    def test_odd_slot_limits(self):
        v = source()
        v["units"]["d"]["maximum"] = 3
        self.assertFalse(report(v)["d"]["shell"])
        v["units"]["d"]["maximum"] = 4
        self.assertTrue(report(v)["d"]["shell"])

    def test_single_requires_full_pair_and_attachment(self):
        v = special()
        self.assertEqual(report(v)["d"]["counted"],["B","M"])
        v["units"]["M"]["attached"] = None
        self.assertEqual(report(v)["d"]["counted"],["B"])
        v["units"]["M"]["known"] = False
        with self.assertRaisesRegex(ValueError,"UNRESOLVED"):
            report(v)

    def test_reduced_single_no_implicit_grading(self):
        for n in range(1,7):
            v = special(n)
            r = report(v)
            self.assertIsNone(r["M"]["effective"])
            self.assertIsNone(r["d"]["shell"])
            self.assertEqual(r["d"]["pending"],["M"])
            v["units"]["M"]["attached"] = None
            self.assertTrue(report(v)["d"]["shell"])

    def test_no_ordinary_counter_can_take_exception(self):
        for patch in (dict(physical="f.Q"),dict(side="CW",assigned=None,attached=None),
                      dict(role="hq",current=None),dict(level="battalion")):
            v = special()
            v["units"]["M"].update(patch)
            with self.assertRaises(ValueError):
                report(v)

    def test_counter_and_subject_unique(self):
        v = source()
        v["units"]["A"]["physical"] = "f.B"
        with self.assertRaises(ValueError):
            report(v)
        v["units"]["A"]["physical"] = "f.N"
        with self.assertRaises(ValueError):
            report(v)

    def test_no_double_counting_in_a_single(self):
        v = special()
        v["units"]["B0"]["attached"] = "M"
        with self.assertRaises(ValueError):
            report(v)

    def test_broken_assignment_or_location(self):
        for patch in (dict(assigned="none"),dict(at="far"),dict(attached="B"),dict(known=1)):
            v = source()
            v["units"]["A"].update(patch)
            with self.assertRaises(ValueError):
                report(v)

    def test_no_zero_dead_or_marked_missing(self):
        for patch in (dict(current=0),dict(current=7),dict(current=True),dict(withdrawn=True),
                      dict(maximum=0),dict(role="hq"),dict(shell=True)):
            v = source()
            v["units"]["A0"].update(patch)
            with self.assertRaises(ValueError):
                report(v)

    def test_damaged_pair_or_missing_pin(self):
        v = source()
        with self.assertRaises(ValueError):
            grades.assess(v,expected=digest({}))
        v["pair"]["M"] = "f.N"
        with self.assertRaises(ValueError):
            report(v)

    def test_invariant_under_permutation(self):
        v = source()
        a = report(v)
        v["units"] = dict(reversed(list(v["units"].items())))
        self.assertEqual(report(v),a)
        self.assertFalse(grades.assess(v,expected=digest(v))["approved"])


    def test_extra_body_does_not_extend_two_slot_exception(self):
        v = source()
        units = v["units"]
        units["A"]["maximum"] = 2
        units["A2"]["assigned"] = None
        units["A2"]["current"] = units["A0"]["current"] = 1
        r = report(v)
        self.assertIsNone(r["A"]["shell"])
        self.assertIsNone(r["d"]["shell"])
        self.assertEqual(r["d"]["pending"],["A"])
        units["d"]["maximum"] = 4
        self.assertTrue(report(v)["d"]["shell"])

    def test_parent_cannot_assign_more_than_normal_slots(self):
        v = source()
        v["units"]["A"]["maximum"] = 2
        with self.assertRaises(ValueError):
            report(v)
