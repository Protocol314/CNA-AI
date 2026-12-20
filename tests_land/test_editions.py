from copy import deepcopy
import unittest

from land import editions
from land.kernel import digest


def fixture():
    rows = {"first":[[11,21,10],[21,33,5]],"second":[[11,13,2],[22,33,0]],
            "third":[[11,22,-1],[23,33,"SURRENDER"]]}
    fix = dict(id="test",row="first",before=[21,33,5],after=[22,33,5])
    return dict(rows=rows,fix=fix,faces=3,proof=digest("test"))


def read(v=None):
    v = fixture() if v is None else v
    return editions.compare(v,expected=digest(v))


def deps():
    return dict(land=["l"],registry={"l":False,"a":False,"b":False,"c":True},
                links=[["a","b",True],["l","a",False],["a","l",False],["b","c",True]])


def scope(v):
    return editions.scope(v,expected=digest(v))


class EditionsTests(unittest.TestCase):
    def test_overlap_is_not_missing(self):
        r = read()
        self.assertEqual(r["printed"]["overlap"],[["first",21]])
        self.assertEqual(r["local"]["overlap"],[])
        self.assertEqual(r["printed"]["missing"],[["second",21]])
        self.assertEqual(r["printed"]["missing"],r["local"]["missing"])

    def test_one_roll_only(self):
        r = read()
        a,b = r["printed"],r["local"]
        self.assertEqual(editions.lookup(b,"first",[2,1]),10)
        with self.assertRaisesRegex(ValueError,"OVERLAP"):
            editions.lookup(a,"first",[2,1])
        for x in (a,b):
            with self.assertRaisesRegex(ValueError,"MISSING"):
                editions.lookup(x,"second",[2,1])
            self.assertEqual(editions.lookup(x,"third",[2,3]),"SURRENDER")
            self.assertEqual(editions.lookup(x,"second",[2,2]),0)

    def test_corrupt_boundaries_or_false_dice(self):
        for d in ([0,1],[True,2],[1,4],[1],21):
            with self.assertRaises(ValueError):
                editions.lookup(read()["local"],"third",d)
        with self.assertRaises(ValueError):
            editions.lookup(read()["local"],"absent",[1,1])

    def test_wrong_row_or_value_or_no_prior(self):
        for k,value in (("row","third"),("before",[21,33,4]),("after",[22,33,7]),
                        ("after",[23,33,5]),("after",[21,33,5]),("after",[22,32,5])):
            v = fixture()
            v["fix"][k] = value
            with self.assertRaises(ValueError):
                read(v)

    def test_double_patch_or_extra_permission(self):
        v = fixture()
        v["rows"]["first"][1] = v["fix"]["after"]
        with self.assertRaises(ValueError):
            read(v)
        v = fixture()
        v["fix"]["approved"] = True
        with self.assertRaises(ValueError):
            read(v)

    def test_duplicate_or_malformed_interval(self):
        for r in ([21,33,5],[13,14,2],[32,31,3],[22,23,None],[23,31,True]):
            v = fixture()
            v["rows"]["first"].append(r)
            with self.assertRaises(ValueError):
                read(v)

    def test_seal_and_independence(self):
        v = fixture()
        h = digest(v)
        r = read(v)
        r["printed"].clear()
        self.assertEqual(editions.lookup(r["local"],"second",[3,1]),0)
        self.assertEqual(h,digest(v))
        v["rows"]["first"].pop()
        with self.assertRaises(ValueError):
            editions.compare(v,expected=h)

    def test_nonrequired_reciprocal_link_stays_outside(self):
        r = scope(deps())
        self.assertEqual(r["land"],[])
        self.assertEqual(r["other"],[["a","b"]])
        self.assertFalse(r["approved"])

    def test_transitive_required_link(self):
        v = deps()
        v["links"][1][-1] = True
        v["registry"]["c"] = False
        self.assertEqual(scope(v)["land"],[["a","b"],["b","c"],["l","a"]])

    def test_cycle_or_dangling_or_duplicate(self):
        for link in (["b","a",True],["a","b",False],["c","l",True],
                     ["l","x",False],["l","l",False],["c","a",1]):
            v = deps()
            v["links"].append(link)
            with self.assertRaises(ValueError):
                scope(v)

    def test_stale_manifest_or_ambiguous_domain(self):
        v = deps()
        with self.assertRaises(ValueError):
            editions.scope(v,expected=digest({}))
        for keys in ([],["l","l"],["x"]):
            q = deepcopy(v)
            q["land"] = keys
            with self.assertRaises(ValueError):
                scope(q)


    def test_post_validation_gap_injection_and_false_value(self):
        view = read()["local"]
        view["cells"]["second"]["21"] = "SURRENDER"
        with self.assertRaises(ValueError):
            editions.lookup(view,"second",[2,1])
        view["cells"]["second"]["22"] = True
        with self.assertRaises(ValueError):
            editions.lookup(view,"second",[2,2])

    def test_correction_cannot_leave_overlapping_replacement(self):
        v = fixture()
        v["rows"]["first"][0][1] = 22
        with self.assertRaises(ValueError):
            read(v)
