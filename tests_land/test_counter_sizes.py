"""DQ. Synthetic faces, latent HQ weights and shared stack accounting."""
from copy import deepcopy
import unittest

from land import counter_sizes as m
from land.kernel import digest
from tests_land.test_characteristics import entry
from tests_land.test_loadout import setup


def weights():
    return dict(chart=[8,6,4,2,0],shell=[6,2,2,0,None],truck=[3,2],supply=[4,1])


def batch(mark="B2",*,role="INB",status="AGREE"):
    spec=entry(role=role,maximum="4" if role!="HQ" else "-")
    profile=setup("N",spec=spec)
    face=dict(subject="1",position=[1,1,3],a="1",b="1",status=status,primary=True)
    reads=[[[1,1,3],mark]]
    return dict(loadout=profile,faces={"f1":face},first=reads,second=deepcopy(reads),
                readers=[digest(1),digest(2)],weights=weights())


def check(v):
    return m.review(v,expected=digest(v))


def get(*a,**kw):
    return check(batch(*a,**kw))["units"]["1"]


class Counters(unittest.TestCase):
    def test_basic_foot(self):
        r=get()
        self.assertEqual((r["level"],r["stack"],r["hq"]),("battalion",2,False))
        self.assertFalse(r["issues"])

    def test_misleading_regiment_and_battalion(self):
        for symbol in ("R","B"):
            self.assertEqual(get(symbol+"2")["level"],"battalion")
            self.assertEqual(get(symbol+"0",role="INC")["level"],"company")

    def test_unparenthesized_brigade(self):
        r=get("R4",role="IND")
        self.assertFalse(r["hq"])
        self.assertEqual((r["level"],r["grade"]),("brigade","brigade"))

    def test_division_with_multiple_marks(self):
        r=get("DH8GE",role="HQ")
        self.assertTrue(r["hq"] and r["garrison"] and r["engineer"])
        self.assertEqual(r["grade"],"division")
        self.assertEqual(r["shell"],6)

    def test_two_brigade_ratings_one_level(self):
        a,b=get("XH4",role="HQ"),get("RH6",role="HQ")
        self.assertEqual(a["level"],b["level"])
        self.assertNotEqual(a["grade"],b["grade"])
        self.assertEqual(a["shell"],b["shell"])

    def test_unlabelled_size_not_the_same_as_unknown(self):
        r=get("NH4",role="HQ")
        self.assertEqual(r["level"],"brigade")
        self.assertIn("NO_SYMBOL",r["issues"])
        self.assertIsNone(get("?H4",role="HQ")["level"])

    def test_only_noncombat_special_can_be_blank(self):
        self.assertIn("BLANK",get("N-")["issues"])
        self.assertIsNone(get("N-")["stack"])

    def test_company_no_lower_grade(self):
        r=get("C0G",role="INC")
        self.assertEqual(r["level"],"company")
        self.assertIsNone(r["shell"])

    def test_regiment_not_automatically_headquarters(self):
        self.assertIn("HQ_MISMATCH",get("R4",role="HQ")["issues"])
        self.assertIn("HQ_MISMATCH",get("RH4",role="IND")["issues"])

    def test_battalion_mismatch(self):
        r=get("R2",role="INC")
        self.assertIsNone(r["level"])
        self.assertIn("ROLE",r["issues"])

    def test_division_printed_as_company(self):
        r=get("CH8",role="HQ")
        self.assertIn("SYMBOL",r["issues"])
        self.assertIsNone(r["level"])

    def test_unknown_score(self):
        for token in ("B?","B9"):
            self.assertIsNone(get(token)["level"])

    def test_unresolved_prior_retained(self):
        r=get(status="REVIEW_MATCH")
        self.assertIn("IDENTITY",r["issues"])
        self.assertEqual(r["level"],"battalion")

    def test_inconsistent_readers(self):
        v=batch()
        v["second"][0][1]="B0"
        t=check(v)
        self.assertEqual(t["disputed"],["1"])
        self.assertIsNone(t["units"]["1"]["level"])

    def test_face_and_roster_bijection(self):
        for delta in (dict(subject="2"),dict(a="2"),dict(b=None),
                      dict(primary=False),dict(position=[1,1,7])):
            v=batch()
            v["faces"]["f1"].update(delta)
            with self.assertRaises(ValueError):
                check(v)

    def test_invalid_coordinates(self):
        for n in (0,True,-1):
            v=batch()
            v["first"][0][0][1]=n
            with self.assertRaises(ValueError):
                check(v)

    def test_cannot_reuse_readers_or_grow_index(self):
        for method in ("add","duplicate","same","readers"):
            v=batch()
            if method=="add":
                v["second"].append([[2,1,1],"C0"])
            if method=="duplicate":
                v["first"].append(deepcopy(v["first"][0]))
            if method=="same":
                v["first"]=v["second"].copy()
            if method=="readers":
                v["readers"][1]=v["readers"][0]
            with self.assertRaises(ValueError):
                check(v)

    def test_malformed_tokens(self):
        for mark in ("","X4GG","B2 ","NH-","B02","XB2","H2","R4EG",True):
            with self.assertRaises(ValueError):
                get(mark)

    def test_nonmonotone_lookup(self):
        for k,x in (("chart",[8,6,6,2,0]),("shell",[4,2,2,0,None]),
                    ("chart",[8,6,4,2,True]),("truck",[0,2])):
            v=batch()
            v["weights"][k]=x
            with self.assertRaises(ValueError):
                check(v)

    def test_auxiliary_fractions(self):
        for n in range(24):
            for s in range(15):
                r=m.auxiliary(weights(),n,s)
                self.assertEqual(r,dict(road_halves=(n+2)//3,replacement=(s+3)//4))
        with self.assertRaises(ValueError):
            m.auxiliary(weights(),True,0)

    def test_active_empty_and_shell_hq(self):
        h=get("DH8",role="HQ")
        self.assertEqual(m.weight(h,expected=digest(h),shell=False,attached=False),0)
        self.assertEqual(m.weight(h,expected=digest(h),shell=True,attached=False),0)
        self.assertEqual(m.weight(h,expected=digest(h),shell=True,attached=True),6)
        self.assertEqual(m.weight(h,expected=digest(h),shell=False,attached=True),8)
        self.assertEqual(m.weight(get(),expected=digest(get()),shell=True),0)

    def test_no_impact_without_required_information(self):
        for row,options in ((get("XH4",role="HQ"),dict(shell=False)),(get(),dict(shell=None)),
                            (get(),dict(shell=True,attached=True)),(get(),dict(shell=0)),
                            (get("B2",status="REVIEW_MATCH"),dict(shell=True)),
                            (get("C0",role="INC"),dict(shell=True))):
            with self.assertRaises(ValueError):
                m.weight(row,expected=digest(row),**options)

    def test_replay_seals(self):
        v=batch()
        pin=digest(v)
        r=check(v)
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")
        v["weights"]["chart"][0]=20
        with self.assertRaises(ValueError):
            m.review(v,expected=pin)
        u=r["units"]["1"]
        u["shell"]=8
        with self.assertRaises(ValueError):
            m.weight(u,expected=digest(u),shell=True)

    def test_shared_locators(self):
        for left in ("index","first"):
            v=batch()
            v["second"][0][0]=v["faces"]["f1"]["position"] if left=="index" else v["first"][0][0]
            with self.assertRaises(ValueError):
                check(v)

    def test_engineer_mark_unclear(self):
        r=get("DH8e",role="HQ")
        self.assertEqual(r["issues"],["ENGINEER"])
        self.assertIsNone(r["engineer"])
        self.assertEqual(m.weight(r,expected=digest(r),shell=True,attached=True),6)

    def test_resealing_cannot_remove_status(self):
        r=get(status="REVIEW_MATCH")
        pin=digest(r)
        r["issues"]=[]
        r["seal"]=digest({k:x for k,x in r.items() if k!="seal"})
        with self.assertRaises(ValueError):
            m.weight(r,shell=False,expected=pin)

    def test_missing_fields(self):
        r=dict(level="company",hq=False,stack=41)
        r["seal"]=digest(r)
        with self.assertRaises(ValueError):
            m.weight(r,shell=False,expected=digest(r))
