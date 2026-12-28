"""EO. Sealed allocations, conservation by owner and stream, and storage conflicts."""
from copy import deepcopy
import unittest

from land import engine,opening_depots as m
from land.kernel import SIDES,digest
from tests_land.test_depot_ground import data as district


def place(side="AX",kind="OTHER",facility="NONE",unlimited=None):
    return dict(side=side,kind=kind,facility=facility,unlimited=unlimited)


def lot(key,side,role,at,stock):
    return dict(side=side,role=role,at=at,stock=stock,ref=digest(key))


def packet():
    prior=district()
    prior["air"].append("C0203")
    sites=dict(C0102=place(kind="VILLAGE"),C0201=place(facility="AIRFIELD"),
               C0202=place(),C0203=place(facility="STRIP"),C0302=place(),
               C0303=place(),C0104=place("CW"),D0102=place("CW","VILLAGE","STRIP"),
               D0103=place("CW"),E0203=place("CW","CITY","AIRFIELD","EAST"))
    sites["BOX/BASE"]=place(kind="BOX",facility="AIRFIELD")
    rows=[
        ("ground","AX","FIXED","C0201",[2,1,None,1]),
        ("sea","AX","FIXED","BOX/BASE",[100,None,1,1]),
        ("large","AX","CHOOSE",None,[2,1,8,1]),
        ("blind","AX","DUMMY",None,None),
        ("pool","AX","AIR",None,[3,2,1,None]),
        ("post","CW","FIXED","D0102",[1,1,1,None]),
        ("mobile","CW","CHOOSE",None,[1,2,1,None]),
        ("feint","CW","DUMMY",None,None),
        ("fly","CW","AIR",None,[2,None,None,None])]
    return dict(prior=prior,pin=digest(prior),proof=digest("case"),sites=sites,
                lots={row[0]:lot(*row) for row in rows},
                caps=dict(OTHER=[6,8,6,4],VILLAGE=[10,12,9,5],BOX=None,CITY=None))


def start(v):
    return m.opening(v,expected=digest(v))


def game(v=None):
    return engine.Engine(m.name,start(packet() if v is None else v),41)


def send(h,s,order):
    return h.submit("cmd"+str(h.version),h.version,s,order[0],order[1])


def run_to_end(h,turns=SIDES):
    for s in turns:
        while menu:=h.candidates(s):
            send(h,s,menu[0])
    return h.checkpoint()


def result(cp):
    return m.review(cp,expected=digest(cp))


class Opening(unittest.TestCase):
    def test_capacity_filters_real(self):
        h=game()
        self.assertEqual(h.candidates("AX"),[["locate",["large","C0102"]]])
        send(h,"AX",h.candidates("AX")[0])
        self.assertEqual({a[1][1] for a in h.candidates("AX")},{"C0202","C0302","C0303"})

    def test_disjoint(self):
        h=game()
        obs=h.observe("CW")
        menu=h.candidates("CW")
        run_to_end(h,["AX"])
        self.assertEqual(menu,h.candidates("CW"))
        self.assertGreater(h.version,0)
        self.assertEqual(obs|dict(version=h.version),h.observe("CW"))
        self.assertNotIn("large",str(obs))
        self.assertNotIn("C0102",str(obs))

    def test_sum_and_merge(self):
        h=game()
        cp=run_to_end(h)
        self.assertEqual(h.state["status"],"PLACED")
        self.assertEqual(cp["record"]["cursor"],0)
        r=result(cp)
        ax=r["by"]["AX"]
        self.assertEqual(ax["ground"],[104,2,9,3])
        self.assertEqual(ax["air"],[3,2,1,0])
        self.assertEqual(ax["stock"]["C0201"]["total"],[5,3,1,1])
        self.assertEqual(ax["stock"]["C0201"]["ground"],[2,1,0,1])
        self.assertIn("C0201",ax["merged"])
        self.assertEqual(r["by"]["CW"]["unlimited"],{"EAST":["E0203"]})
        self.assertEqual(len(ax["dummy"]),1)
        self.assertFalse(set(ax["stock"])&set(ax["dummy"]))
        self.assertFalse(r["activated"] or h.disposition().strict)

    def test_order_invariance(self):
        a,b=game(),game()
        ca=run_to_end(a)
        cb=run_to_end(b,tuple(reversed(SIDES)))
        self.assertEqual(a.state,b.state)
        self.assertEqual(result(ca)["by"],result(cb)["by"])
        self.assertNotEqual(ca["record"]["tip"],cb["record"]["tip"])

    def test_fixed_overflow_retained(self):
        v=packet()
        v["lots"]["post"]["stock"][2]=11
        h=game(v)
        r=result(run_to_end(h))
        self.assertEqual(h.state["status"],"CONFLICT")
        self.assertEqual(r["by"]["CW"]["stock"]["D0102"]["ground"][2],11)
        self.assertEqual(r["by"]["CW"]["conflicts"],{"D0102":[0,0,2,0]})

    def test_partial_allocation(self):
        h=game()
        for _ in range(2):
            send(h,"CW",h.candidates("CW")[0])
        self.assertIn(["allocate",["fly","D0102",0,1]],h.candidates("CW"))
        send(h,"CW",["allocate",["fly","D0102",0,1]])
        send(h,"CW",["allocate",["fly","E0203",0,1]])
        r=result(run_to_end(h))
        self.assertEqual(r["by"]["CW"]["stock"]["E0203"]["air"],[1,0,0,0])
        self.assertEqual(r["by"]["CW"]["stock"]["D0102"]["total"],[2,1,1,0])

    def test_axis_facilities_and_overbook(self):
        v=packet()
        v["lots"]["pool"]["stock"][0]=7
        h=game(v)
        for _ in range(2):
            send(h,"AX",h.candidates("AX")[0])
        self.assertEqual({a[1][1] for a in h.candidates("AX")},{"C0201"})
        self.assertLessEqual(max(a[1][-1] for a in h.candidates("AX")),4)
        cp=run_to_end(h)
        self.assertEqual(h.state["status"],"HELD")
        self.assertEqual(h.candidates("AX"),[])
        with self.assertRaisesRegex(ValueError,"EO_INCOMPLETE"):
            result(cp)

    def test_empty_choice(self):
        v=packet()
        v["sites"]["C0102"]["kind"]="OTHER"
        h=game(v)
        self.assertEqual(h.candidates("AX"),[])
        self.assertTrue(h.candidates("CW"))
        run_to_end(h)
        self.assertEqual(h.state["status"],"HELD")

    def test_reject_ambiguous_writes(self):
        h=game()
        for _ in range(2):
            send(h,"AX",h.candidates("AX")[0])
        old=h.checkpoint()
        for args in (["pool","C0201",False,1],["pool","C0201",0,True],
                     ["pool","C0201",0,4],["pool","C0203",0,1],["pool","BOX/BASE",0,1],
                     ["pool","C0201",3,1],["pool","E0203",0,1]):
            with self.assertRaises(ValueError):
                send(h,"AX",["allocate",args])
            self.assertEqual(old,h.checkpoint())

    def test_forged_prior(self):
        v=packet()
        pin=digest(v)
        v["prior"]["radius"]+=1
        for key in (digest(v),pin):
            with self.assertRaises(ValueError):
                m.opening(v,expected=key)

    def test_bad_sites(self):
        for key,site in (("C0102",place("CW")),("C0202",place(facility="AIRFIELD")),
                         ("C0204",place()),("D0101",place("CW")),("C0101",place()),
                         ("C0102",place(unlimited="X")),("BOX/BASE",place("CW","BOX")),
                         ("E0203",place("CW","BOX")),("C0201",place(facility="OTHER")),
                         ("E0101",place("CW")),("B0106",place())):
            v=packet()
            v["sites"][key]=site
            with self.assertRaises(ValueError):
                start(v)

    def test_lot_schema(self):
        for change in (dict(stock=[True]*4),dict(stock=[0]*4),dict(role="WISH"),
                       dict(stock=[1,None,-1,2]),dict(stock=[1,2,3]),dict(ref=digest("ground")),
                       dict(extra=True),dict(at="C0201"),dict(side="UK")):
            v=packet()
            v["lots"]["large"].update(change)
            with self.assertRaises(ValueError):
                start(v)

    def test_anonymous_or_repeated_depots(self):
        for k,change in (("ground",dict(at=None)),("post",dict(at="C0201")),
                         ("blind",dict(stock=[0]*4)),("fly",dict(at="E0203"))):
            v=packet()
            v["lots"][k].update(change)
            with self.assertRaises(ValueError):
                start(v)
        v=packet()
        v["lots"]["extra"]=lot("extra","CW","FIXED","D0102",[1,0,1,1])
        with self.assertRaises(ValueError):
            start(v)

    def test_checkpoint(self):
        h=game()
        send(h,"CW",h.candidates("CW")[0])
        partial=h.checkpoint()
        resumed=engine.restore(partial,expected=digest(partial))
        self.assertEqual(run_to_end(h),run_to_end(resumed))
        with self.assertRaises(ValueError):
            result(partial)
        cp=h.checkpoint()
        cp["record"]["events"][0]["args"][1]="C0102"
        with self.assertRaises(ValueError):
            result(cp)

    def test_dummy_and_unlimited_capacity(self):
        v=packet()
        v["sites"]["C0303"]["kind"]="CITY"
        h=game(v)
        send(h,"AX",h.candidates("AX")[0])
        self.assertNotIn(["locate",["blind","C0303"]],h.candidates("AX"))
        for _ in range(2):
            send(h,"CW",h.candidates("CW")[0])
        self.assertIn(["allocate",["fly","E0203",0,2]],h.candidates("CW"))

    def test_refuse_overflow_top_up(self):
        v=packet()
        v["lots"]["post"]["stock"][2]=11
        h=game(v)
        for _ in range(2):
            send(h,"CW",h.candidates("CW")[0])
        self.assertEqual({a[1][1] for a in h.candidates("CW")},{"E0203"})

    def test_invalid_capacity(self):
        for tag,cap in (("VILLAGE",None),("OTHER",[1]*3),("OTHER",[True]*4),
                        ("OTHER",[0,2,-1,5]),("BOX",[9]*4),("CITY",[1]*4)):
            v=packet()
            v["caps"][tag]=cap
            with self.assertRaises(ValueError):
                start(v)

    def test_only_two_unlimited_cities(self):
        v=packet()
        v["sites"]["E0204"]=place("CW","CITY","NONE","EAST")
        v["sites"]["E0202"]=place("CW","CITY","NONE","PORT")
        r=result(run_to_end(game(v)))
        self.assertEqual(r["by"]["CW"]["unlimited"]["EAST"],["E0203","E0204"])
        v["sites"]["E0201"]=place("CW","CITY","NONE","THIRD")
        with self.assertRaisesRegex(ValueError,"EO_CITIES"):
            start(v)
        v["sites"]["E0201"]["unlimited"]="EAST"
        with self.assertRaisesRegex(ValueError,"EO_AREA"):
            start(v)

    def test_state(self):
        h=game()
        x=h.state
        x["data"]["sites"]["C0201"]["kind"]="CITY"
        x["seal"]=digest([x["manifest"],x["data"]])
        with self.assertRaises(ValueError):
            engine.Engine(m.name,x,0)
        send(h,"AX",h.candidates("AX")[0])
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,0)
        old=h.record()
        for uid,version in (("new",0),("cmd0",1)):
            with self.assertRaises(ValueError):
                h.submit(uid,version,"CW",*h.candidates("CW")[0])
        self.assertEqual(old,h.record())
