"""EJ. Fictitious reconnaissance and disabled armor options at opening."""
from copy import deepcopy
import unittest

from land import engine,opening_armor as m,opening_stacks
from land.kernel import digest
from tests_land.test_first_line import packet
from tests_land.test_characteristics import entry,read
from tests_land.test_weapon_profiles import item,weapon


def refresh(v):
    w=v["layout"]
    v["stop"]=opening_stacks.review(w,expected=digest(w))["seal"]
    return v


def build(mode="POINT"):
    w=packet()["start"]
    for section in ("first","second"):
        for k in ("A0101","A0506"):
            w["ground"][section][k][0]="CITY"
    models=["tank","other"]
    armored=dict(type="scout",code="DD",quantity=2,distinct=True,location="A0101",
                 trained=True,fueled=True,mixed=None)
    broken=dict(models=models,counts=[3,2],city=["A0506","B1232"],per_type=True,split=None)
    return refresh(dict(layout=w,policy=mode,proof=digest("ledger"),armored=armored,
                        broken=broken,profile=read(entry("dd",role="REB")),
                        regular=read(entry("gg",role="REB")),
                        tanks={k:item(weapon(k)) for k in models}))


def start(v):
    return m.opening(v,expected=digest(v))


def game(v=None):
    return engine.Engine(m.name,start(build() if v is None else v),29)


def move(h,who,op,*args):
    h.submit("u"+str(h.version),h.version,who,op,list(args))


def finish(h):
    for side in ("CW","AX"):
        while menu:=h.candidates(side):
            move(h,side,menu[0][0],*menu[0][1])
    cp=h.checkpoint()
    return m.release(cp,expected=digest(cp))


class Armor(unittest.TestCase):
    def test_reserve(self):
        h=game()
        move(h,"AX","reserve")
        self.assertEqual(h.candidates("AX"),[])
        r=finish(h)
        self.assertFalse(r["attached"])
        self.assertTrue(r["reserve"]["trained"] and r["reserve"]["fueled"])
        self.assertEqual(r["reserve"]["qty"],2)
        self.assertEqual(r["reserve"]["type"],"scout")
        self.assertNotEqual(r["reserve"]["code"],r["reserve"]["regular"])
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")

    def test_distinct_and_same_root(self):
        h=game()
        move(h,"AX","assign","b0")
        move(h,"AX","assign","b2")
        r=finish(h)
        self.assertIsNone(r["reserve"])
        self.assertEqual(set(r["attached"]),{"b0","b2"})
        self.assertEqual({u["root"] for u in r["attached"].values()},{"a"})
        self.assertEqual(r["attached"]["b2"]["physical"],"fb2")
        self.assertEqual(r["attached"]["b2"]["qty"],1)

    def test_recipient_holds_are_disclosed(self):
        v=build()
        v["layout"]["army"]["units"]["a"]["holds"].append("check")
        h=game(refresh(v))
        move(h,"AX","assign","a")
        self.assertTrue(finish(h)["attached"]["a"]["pending"])

    def test_illegal_pair_and_partial_return(self):
        h=game()
        move(h,"AX","assign","b1")
        before=h.checkpoint()
        for op,args in (("assign",["b0"]),("assign",["b1"]),("assign",["0"]),
                        ("assign",[True]),("reserve",[]),("station",["tank","A0506"])):
            with self.assertRaises(ValueError):
                move(h,"AX",op,*args)
        self.assertEqual(before,h.checkpoint())

    def test_no_dead_end(self):
        h=game()
        self.assertNotIn(["assign",["d"]],h.candidates("AX"))
        move(h,"AX","assign","c2")
        self.assertEqual(h.candidates("AX"),[["assign",["d"]]])

    def test_plate_split(self):
        h=game()
        move(h,"CW","station","tank","A0506")
        move(h,"CW","station","tank","B1232")
        self.assertEqual(h.candidates("CW"),[["station",["tank","B1232"]]])
        r=finish(h)
        self.assertEqual(r["broken"],{"A0506":{"tank":1,"other":2},"B1232":{"tank":2}})

    def test_model_split(self):
        h=game(build("MODEL"))
        move(h,"CW","station","tank","B1232")
        self.assertEqual(len(h.candidates("CW")),2)
        self.assertEqual(finish(h)["broken"],{"B1232":{"tank":3},"A0506":{"other":2}})

    def test_one_location(self):
        h=game(build("CELL"))
        move(h,"CW","station","tank","A0506")
        self.assertEqual(h.candidates("CW"),[["station",["other","A0506"]]])
        self.assertEqual(finish(h)["broken"],{"A0506":{"tank":3,"other":2}})

    def test_earlier_or_enemy(self):
        h=game()
        for args in (("other","B1232"),("tank","A0101"),("tank","BOX/START")):
            with self.assertRaises(ValueError):
                move(h,"CW","station",*args)
        self.assertEqual(h.version,0)

    def test_size(self):
        v=build()
        v["layout"]["army"]["weights"]["supply"]=[1,1]
        h=game(refresh(v))
        self.assertEqual(h.state["data"]["pool"]["weight"],2)

    def test_city_stacking_boundary(self):
        for limit,room in ((9,False),(10,True)):
            v=build()
            v["layout"]["ground"]["scale"].update(city=limit,common=8)
            h=game(refresh(v))
            self.assertEqual(["reserve",[]] in h.candidates("AX"),room)
            self.assertTrue(any(op=="assign" for op,args in h.candidates("AX")))

    def test_complete_distribution_count(self):
        for mode,n in (("CELL",2),("MODEL",4),("POINT",12)):
            state=start(build(mode))
            def visit(seq):
                state["orders"]["CW"]=seq
                choices=list(m.choices(state,"CW"))
                if not choices:
                    return 1
                return sum(visit(seq+[args]) for _,args in choices)
            self.assertEqual(visit([]),n)

    def test_preexisting_overload(self):
        v=build()
        v["layout"]["ground"]["scale"].update(common=7,city=8)
        with self.assertRaisesRegex(ValueError,"EJ_BASE"):
            start(refresh(v))

    def test_preexisting_uncertainty(self):
        v=build()
        w=v["layout"]
        for k in "34567":
            a=w["army"]["units"]
            a[k]=deepcopy(a["1"])|dict(physical="f"+k)
            w["services"][k]=dict(w["services"]["1"],physical="f"+k)
            w["ground"]["menus"][k]=w["ground"]["menus"]["1"].copy()
        for n,state in ((8,"OVER"),([1,8],"DEPENDENT")):
            a["7"]["current"]=n
            self.assertEqual(opening_stacks.review(w,expected=digest(w))["sites"]["B1232"]["status"],
                             state)
            with self.assertRaisesRegex(ValueError,"EJ_BASE"):
                start(refresh(v))

    def test_control(self):
        v=build()
        for k in ("C2101","A0101","BOX/START","B1232"):
            v["broken"]["city"]=[k,"B1232"]
            with self.assertRaises(ValueError):
                start(v)

    def test_catalogs(self):
        v=build()
        for change in (dict(profile=v["regular"]),dict(regular=v["profile"]),
                       dict(profile=read(entry("dd"))),dict(tanks={}),
                       dict(regular=read(entry("gg",role="REB"),"CW"))):
            with self.assertRaises(ValueError):
                start(v|change)
        for field in ("base","printed"):
            t=deepcopy(v)
            t["tanks"]["tank"][field]["model"]="m"
            with self.assertRaises(ValueError):
                start(t)

    def test_bad_inputs(self):
        v=build()
        for bad in (dict(quantity=True),dict(mixed=True),dict(fueled=False),
                    dict(distinct=False),dict(code="dd")):
            with self.assertRaises(ValueError):
                start(v|dict(armored=v["armored"]|bad))
        for bad in (dict(models=["tank","tank"]),dict(counts=[1,False]),
                    dict(counts=[]),dict(split=False),dict(per_type=False)):
            with self.assertRaises(ValueError):
                start(v|dict(broken=v["broken"]|bad))
        for bad in (dict(policy="ANY"),dict(stop=digest("bad")),dict(proof=None),dict(rng=0)):
            with self.assertRaises(ValueError):
                start(v|bad)

    def test_seal_and_visibility(self):
        v=build()
        h=game(v)
        self.assertNotIn("targets",h.observe("CW"))
        self.assertNotIn("models",h.observe("AX"))
        original=digest(v)
        v["broken"]["counts"][0]=7
        with self.assertRaises(ValueError):
            m.opening(v,expected=original)
        s=h.state
        t=s["data"]["targets"]
        t["enemy"]=t["a"]
        s["seal"]=digest([s["manifest"],s["data"]])
        with self.assertRaises(ValueError):
            engine.Engine(m.name,s,29)

    def test_replay(self):
        h=game()
        move(h,"CW","station","tank","B1232")
        cp=h.checkpoint()
        with self.assertRaises(ValueError):
            m.release(cp,expected=digest(cp))
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,29)
        self.assertEqual(finish(h),finish(engine.restore(cp,expected=digest(cp))))
        cp=h.checkpoint()
        pin=digest(cp)
        cp["record"]["events"][0]["args"][1]="A0506"
        for expect in (pin,digest(cp)):
            with self.assertRaises(ValueError):
                m.release(cp,expected=expect)
