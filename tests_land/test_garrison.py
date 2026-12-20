import unittest

from land import garrison
from land.kernel import digest


def data():
    units = {}
    for key in "abcdef":
        units[key] = dict(physical="face"+key, assigned="base" if key in "ab" else None,
                          attached=None if key in "abf" else "base", kind="infantry",
                          side="CW", level="battalion", site="loc")
    return dict(proof=digest("test"),base="base",physical="hq",site="loc",units=units,
                assigned=["a","b"],shift=[3,2],dissolve=[5,1],
                chart=[[3,4,0,1,None,None],[4,3,0,None,0,2]])


def project(v=None, at=(3,1,0), hit=False):
    v = data() if v is None else v
    return garrison.project(v,list(at),assault=hit,expected=digest(v))


class GarrisonTests(unittest.TestCase):
    def test_fixed_and_close_assault(self):
        self.assertFalse(project()["voluntary"])
        self.assertTrue(project(hit=True)["voluntary"])
        self.assertEqual(project()["mode"],"GARRISON")

    def test_shift_is_independent_of_chart(self):
        for os in (2,3):
            r = project(at=(3,os,1))
            self.assertEqual(r["mode"],"MOBILE")
            self.assertTrue(r["voluntary"])
            self.assertEqual(r["capacity"],"UNRESOLVED")
            self.assertEqual(r["findings"],[[],["infantry"]])
        self.assertEqual(project(at=(4,1,0))["capacity"],"EXCESS")

    def test_agreement_inside_window(self):
        v = data()
        v["units"]["e"]["attached"] = None
        self.assertEqual(project(v,(3,2,0))["capacity"],"WITHIN")
        v["units"]["e"].update(attached="base",kind="tank")
        self.assertEqual(project(v,(3,3,1))["capacity"],"EXCESS")

    def test_attached_to_own_parent_not_extra(self):
        v = data()
        v["units"]["a"]["attached"] = "base"
        r = project(v)
        self.assertEqual(r["assigned"],["a","b"])
        self.assertEqual(r["attached"],["a","c","d","e"])
        self.assertEqual(r["extras"],["c","d","e"])

    def test_total_and_class_limits(self):
        v = data()
        v["units"]["f"]["attached"] = "base"
        v["units"]["e"]["kind"] = v["units"]["d"]["kind"] = "gun"
        self.assertEqual(project(v)["findings"],[["gun"]])
        self.assertEqual(project(v,(4,1,1))["findings"],[["total"]])
        v["units"]["e"]["kind"] = "recce"
        self.assertEqual(project(v,(4,1,1))["findings"],[["recce","total"]])

    def test_dissolve_between_windows(self):
        v = data()
        v["units"]["a"]["attached"] = "base"
        v["units"]["b"]["attached"] = "other"
        v["units"]["c"]["assigned"] = "elsewhere"
        self.assertEqual(project(v,(5,1,0))["mode"],"MOBILE")
        r = project(v,(5,1,1))
        self.assertEqual(r["mode"],"RETIRED")
        self.assertFalse(r["voluntary"])
        self.assertEqual(r["detached"],["a","c","d","e"])
        self.assertEqual(r["held"],["a","b"])
        self.assertIsNone(r["survivors"]["a"]["assigned"])
        self.assertEqual(r["survivors"]["b"]["attached"],"other")
        self.assertEqual(r["survivors"]["c"]["assigned"],"elsewhere")
        self.assertEqual(r["assigned"],[])
        self.assertEqual(r["attached"],[])
        self.assertEqual(project(v,(6,1,1))["detached"],[])
        self.assertEqual(project(v,(6,1,1))["survivors"],r["survivors"])

    def test_no_duplicate_or_changed_exception(self):
        for assigned in (["b","b"],["c","a"],[],["a"],["a","b","d"]):
            v = data()
            v["assigned"] = assigned
            with self.assertRaises(ValueError):
                project(v)

    def test_no_mismatched_context(self):
        for k,x in (("side","AX"),("level","company"),("kind","unknown"),("site","far"),
                    ("physical","hq"),("attached",False),("assigned","base"),("attached","f")):
            v = data()
            v["units"]["c"][k] = x
            with self.assertRaises(ValueError):
                project(v)

    def test_detached_location_allowed(self):
        v = data()
        v["units"]["a"]["site"] = "elsewhere"
        self.assertIn("a",project(v)["assigned"])
        v["units"]["a"]["attached"] = "base"
        with self.assertRaises(ValueError):
            project(v)

    def test_clock_and_table_guards(self):
        for k,x in (("shift",[4,1]),("dissolve",[3,1]),("dissolve",[4,0]),
                    ("chart",[[3,4,-1,1,None,None],[4,4,0,0,0,1]])):
            v = data()
            v[k] = x
            with self.assertRaises(ValueError):
                project(v)

    def test_unsupported_query(self):
        for at in ((1,1),(1,1,True),(1,0,0),(112,1,1),(1,1,2)):
            with self.assertRaises(ValueError):
                project(at=at)
        with self.assertRaises(ValueError):
            project(hit=1)

    def test_source_seal_and_no_mutation(self):
        v = data()
        h = digest(v)
        project(v,(5,1,1))["survivors"]["a"].clear()
        self.assertEqual(h,digest(v))
        v["units"]["c"]["attached"] = None
        with self.assertRaises(ValueError):
            garrison.project(v,[1,1,0],assault=False,expected=h)

    def test_live_base_never_grants_independence(self):
        for query in ((1,1,0),(3,3,1),(5,1,0),(5,1,1),(5,3,0)):
            r = project(at=query)
            self.assertFalse(r["approved"])
            self.assertEqual(r["independent"],[])


    def test_initial_pair_must_be_infantry(self):
        v = data()
        v["units"]["a"].update(kind="tank",attached="base")
        with self.assertRaises(ValueError):
            project(v)
