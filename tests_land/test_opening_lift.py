"""ER. Fabricated values and owners for the opening lift decision."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
import unittest

from land import engine,opening_lift as m
from land.kernel import digest
from tests_land.test_opening_ready import packet,refresh,screen,course,correct
from tests_land.test_characteristics import entry,read


def data():
    q=packet()
    q["base"]["units"]["b"]["received"]=[6,8,4]
    q["base"]["units"]["d"]["received"]=[2,2,1]
    return dict(source=q,rates=dict(top=14,limit="5/4",speed=[19,17,17],
                seats=["1/2","1","3"],cost=0),reserved={},proof=digest("terms"))


def prepare(v):
    q=refresh(v["source"])
    if "trucks" not in q["base"]:
        fleet=q["base"]["trucks"]={}
        for side in ("AX","CW"):
            parts=[r["controlled"] for r in q["base"]["units"].values()
                   if r["unit"]["side"]==side]
            sums=[sum(row[i] for row in parts) for i in range(3)]
            fleet[side]=dict(positions={},attached=sums,reserve=[0]*3,combined=sums.copy())
    v["review"]=screen(refresh(q))["seal"]
    return v


def ledger(v):
    return m.project(prepare(v),expected=digest(v))


def game(v=None):
    p=ledger(v or data())
    return engine.Engine(m.name,m.opening(p,expected=p["seal"]),39)


def choose(h,*args,side="CW"):
    h.submit("r"+str(h.version),h.version,side,*args)


def finish(h):
    for side in ("CW","AX"):
        while choices:=h.candidates(side):
            choose(h,*choices[0],side=side)
    cp=h.checkpoint()
    return m.release(cp,expected=digest(cp))


def share(v):
    v["source"]["army"]["units"]["c"].update(assigned="a",attached="a")
    return v


class Seats(unittest.TestCase):
    def test_combinations(self):
        for count in range(1,15):
            stock=[8,5,4]
            exp=set()
            for l,n,t in product(*(range(s+1) for s in stock)):
                passengers=Fraction(l,2)+n
                if not l%2 and passengers+t<=count<=passengers+3*t:
                    exp.add((l,n,t))
            self.assertEqual(set(map(tuple,m.combinations(data()["rates"],count,stock))),exp)

    def test_fewer_than_full_strength_not_enough(self):
        h=game()
        for n in ([0,7,0],[1,7,0],[0,9,0],[6,6,1],[0,0,2],[0,True,3]):
            with self.assertRaisesRegex(ValueError,"ILLEGAL_ORDER"):
                choose(h,"BOARD",["b",*n])
        self.assertEqual(h.version,0)
        choose(h,"BOARD",["b",0,0,3])
        r=finish(h)
        self.assertEqual(r["orders"]["b"]["pace"],17)
        self.assertIsNone(r["orders"]["b"]["cap"])
        self.assertEqual(r["pools"]["a"]["left"],[6,8,1])
        self.assertEqual(r["pools"]["a"]["used"],[0,0,3])
        self.assertEqual(r["orders"]["c"]["cap"],"35/2")

    def test_mixed_unknown_speed(self):
        h=game()
        choose(h,"BOARD",["b",2,1,2])
        r=finish(h)
        self.assertIsNone(r["orders"]["b"]["pace"])
        self.assertEqual(r["orders"]["b"]["holds"],["FUEL","MIXED_PACE"])

    def test_equal_speed_mixed(self):
        h=game()
        choose(h,"BOARD",["b",0,2,2])
        r=finish(h)
        self.assertEqual(r["orders"]["b"]["pace"],17)
        self.assertEqual(r["orders"]["b"]["holds"],["FUEL"])
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertEqual(r.pop("seal"),digest(r))

    def test_reuse(self):
        v=share(data())
        v["reserved"]["a"]=[6,0,4]
        h=game(v)
        self.assertEqual(h.candidates("CW"),[["WALK",["b"]],["BOARD",["b",0,8,0]]])
        choose(h,"BOARD",["b",0,8,0])
        self.assertEqual(h.candidates("CW"),[["WALK",["c"]]])
        self.assertEqual(finish(h)["pools"]["a"]["left"],[0]*3)

    def test_choice_of_beneficiary(self):
        v=share(data())
        h=game(v)
        choose(h,"WALK",["b"])
        choose(h,"BOARD",["c",0,8,0])
        self.assertEqual(finish(h)["pools"]["a"]["used"],[0,8,0])

    def test_no_assignment_right(self):
        v=data()
        v["source"]["army"]["units"]["c"]["assigned"]="a"
        h=game(v)
        choose(h,"WALK",["b"])
        self.assertEqual(h.candidates("CW"),[["WALK",["c"]]])
        self.assertEqual(finish(h)["orders"]["c"]["root"],"c")

    def test_printed_plus_is_no_ride(self):
        v=data()
        v["source"]["catalog"]["index"]["CW"]["c"]=read(entry("c",cpa="14+",
                                                        maximum="8",role="INB"),"CW")
        h=game(v)
        choose(h,"WALK",["b"])
        self.assertEqual(h.candidates("CW"),[["WALK",["c"]]])
        r=finish(h)["orders"]["c"]
        self.assertTrue(r["printed"])
        self.assertEqual(r["pace"],14)

    def test_original_holds_and_instructor(self):
        v=data()
        course(v["source"])
        q=ledger(v)
        self.assertEqual(sorted(q["cards"]),["d"])
        self.assertEqual(set(q["blocked"]),{"a","b","c"})
        self.assertEqual(q["blocked"]["c"],"SCHOOL")
        v=data()
        correct(v["source"])
        self.assertIn("c",ledger(v)["blocked"])

    def test_unconfirmed_group(self):
        v=share(data())
        v["source"]["army"]["units"]["c"]["holds"]=["SUPERIOR"]
        self.assertNotIn("b",ledger(v)["cards"])

    def test_synthetic_reservations(self):
        for k,w in (("a",[7,0,0]),("a",[0,-1,0]),("a",[0,False,0]),
                    ("a",[0,0]),("b",[0,1,0]),("?",[0,0,0])):
            with self.subTest(k=k,w=w),self.assertRaises(ValueError):
                ledger(data()|dict(reserved={k:w}))

    def test_invalid_rules(self):
        for x in (dict(speed=[True,1,2]),dict(seats=["0","1","2"]),dict(limit="3/0"),
                  dict(seats=["2/3","1","1"]),dict(cost=3),dict(limit="-2"),dict(top=False)):
            v=data()
            v["rates"].update(x)
            with self.assertRaises(ValueError):
                ledger(v)

    def test_manifest(self):
        v=prepare(data())
        pin=digest(v)
        v["reserved"]["a"]=[6,7,3]
        with self.assertRaises(ValueError):
            m.project(v,expected=pin)
        v["review"]=digest("different")
        with self.assertRaises(ValueError):
            m.project(v,expected=digest(v))

    def test_profile_and_replay_only(self):
        h=game()
        s=h.state
        with self.assertRaisesRegex(ValueError,"STRICT_BLOCKED"):
            engine.Engine(m.name,s,39,profile="FULL-STRICT")
        self.assertFalse(h.integrated)
        self.assertEqual(h.disposition().scope,"INFANTRY_LIFT_REVIEW")
        choose(h,"WALK",["b"])
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,39)

    def test_both_sides(self):
        v=data()
        q=v["source"]
        q["army"]["units"]["d"]["side"]="AX"
        q["arrival"]["units"]["d"]["source"]["side"]="AX"
        q["catalog"]["index"]["IT"]={"d":read(entry("d",cpa="14",maximum="8",role="INB"),"IT")}
        q["loads"]["units"]["d"]["nation"]="IT"
        h=game(v)
        self.assertEqual(h.candidates("AX"),[["WALK",["d"]]])
        self.assertEqual(set(h.observe("AX")["cards"]),{"d"})
        self.assertEqual(set(h.observe("AX")["pools"]),{"d"})
        s=h.observe("CW")
        choose(h,"WALK",["d"],side="AX")
        self.assertEqual(h.observe("CW"),s|dict(version=1))

    def test_tamper_and_resume(self):
        h=game()
        cp=h.checkpoint()
        with self.assertRaises(ValueError):
            m.release(cp,expected=digest(cp))
        choose(h,"BOARD",["b",0,0,3])
        cp=h.checkpoint()
        g=engine.restore(cp,expected=digest(cp))
        self.assertEqual(finish(h),finish(g))
        cp=h.checkpoint()
        cp["record"]["events"][0]["args"][-1]=4
        with self.assertRaises(ValueError):
            m.release(cp,expected=digest(cp))

    def test_no_duplicate_or_post_resolution(self):
        h=game()
        choose(h,"WALK",["b"])
        for uid,version in (("r0",1),("next",0)):
            with self.assertRaises(ValueError):
                h.submit(uid,version,"CW","WALK",["c"])
        finish(h)
        self.assertEqual(h.candidates("CW"),[])
        with self.assertRaises(ValueError):
            choose(h,"WALK",["b"])

    def test_receipt_mutation(self):
        h=game()
        choose(h,"BOARD",["b",0,0,3])
        for a,b in (("pace",16),("spent",2),("root","d"),("counts",[0,0,2]),("printed",0)):
            s=h.state
            s["orders"]["b"][a]=b
            with self.assertRaises(ValueError):
                m.validate(s)

    def test_invalid_fleet(self):
        for field in ("attached","combined","reserve"):
            v=prepare(share(data()))
            v["source"]["base"]["trucks"]["CW"][field]=[1,1,1]
            with self.assertRaises(ValueError):
                ledger(v)

    def test_no_exponential_limit(self):
        v=data()
        v["rates"]["limit"]="1e4301"
        with self.assertRaises(ValueError):
            ledger(v)

    def test_attachment_in_one_cell_and_no_school(self):
        for field in ("at","HELD","SCHOOL"):
            p=ledger(share(data()))
            if field=="at":
                p["cards"]["c"]["at"]="A0102"
            else:
                p["blocked"]["a"]=field
            p.pop("seal")
            p["seal"]=digest(p)
            with self.assertRaises(ValueError):
                m.opening(p,expected=p["seal"])

    def test_projection_mutation(self):
        q=ledger(data())
        x=deepcopy(q)
        x["pools"]["a"]["total"][0]+=1
        with self.assertRaises(ValueError):
            m.opening(x,expected=q["seal"])
        h=game()
        q=h.state
        q["plan"]["cards"]["b"]["toe"]=0
        with self.assertRaises(ValueError):
            engine.Engine(m.name,q,39)
