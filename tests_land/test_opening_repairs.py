"""EK. Opening repairs with a fictional chart and two fictional grounds."""
from copy import deepcopy
import unittest

from land import engine,opening_repairs as m
from land.kernel import digest
from tests_land.test_opening_armor import build as source,finish,game as parent,move,refresh


def build(mode="HOLD",damage=0,split=False,tune=None):
    v=source()
    if tune:
        tune(v)
        refresh(v)
    g=parent(v)
    if split:
        for loc in ("A0506","B1232"):
            move(g,"CW","station","tank",loc)
    finish(g)
    cp=g.checkpoint()
    broken={args[1] for args in g.state["orders"]["CW"]}
    rules=dict(faces=3,no_single=12,MAJOR=[100,51,49,25,12],correction=[0,1,2,2],
               price=[3,2],single_rows={"MAJOR":[]})
    return dict(prior=cp,pin=digest(cp),mode=mode,proof=digest("repair"),
                rules=rules,damage={loc:damage for loc in broken})


def start(v):
    return m.opening(v,expected=digest(v))


def game(v=None,seed=8):
    return engine.Engine(m.name,start(build() if v is None else v),seed)


def play(h,op,*args):
    move(h,"CW",op,*args)


def settle(h):
    while menu:=h.candidates("CW"):
        play(h,menu[-1][0],*menu[-1][1])
    cp=h.checkpoint()
    return m.release(cp,expected=digest(cp))


class City(unittest.TestCase):
    def test_charge_before_draw(self):
        s=start(build())
        def die(n):
            self.assertEqual(n,3)
            self.assertEqual(s["balances"]["A0506"],[6,4])
            return 1
        m.apply(s,"CW","attempt",["A0506","tank",3],die)
        self.assertEqual(s["status"],"RETURN")
        self.assertEqual(s["pending"]["capacity"],3)
        self.assertEqual(list(m.choices(s,"CW")),[("return",["A0506","tank",3])])

    def test_failed_draw_rolls_back_prepaid_bill(self):
        def fail(n):
            raise RuntimeError("empty stream")
        for die in (lambda n:0,lambda n:True,lambda n:n+1,fail):
            s=start(build())
            before=deepcopy(s)
            with self.assertRaises((ValueError,RuntimeError)):
                m.apply(s,"CW","attempt",["A0506","tank",3],die)
            self.assertEqual(s,before)
            m.validate(s)

    def test_refit(self):
        h=game()
        r=settle(h)
        self.assertEqual(r["spent"]["A0506"],[15,10])
        self.assertEqual(set(r["pools"]),{"A0506"})
        for key,row in r["pools"]["A0506"].items():
            self.assertFalse(row["assigned"])
            self.assertTrue(row["trained"])
            self.assertFalse(row["fueled"])
            self.assertEqual(row["qty"]+r["remaining"]["A0506"][key],
                             {"tank":3,"other":2}[key])
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")

    def test_partial_single_visit(self):
        h=game()
        play(h,"attempt","A0506","tank",1)
        play(h,"return","A0506","tank",1)
        self.assertFalse(any("tank" in args for op,args in h.candidates("CW")))
        play(h,"finish")
        r=settle(h)
        self.assertEqual(r["remaining"]["A0506"],dict(tank=2,other=2))
        self.assertEqual(r["spent"]["A0506"],[3,2])

    def test_hold_is_pre_draw(self):
        h=game(build(damage=3))
        for op,args in h.candidates("CW"):
            if op=="attempt":
                self.assertGreater(args[-1],1)
        self.assertEqual(len(h.observe("CW")["withheld"]),2)
        with self.assertRaises(ValueError):
            play(h,"attempt","A0506","tank",1)
        self.assertEqual(h.record()["cursor"],0)
        self.assertIn(["attempt",["A0506","tank",1]],game(build(damage=1)).candidates("CW"))

    def test_two_readings(self):
        for mode,expected in (("STARS",1),("TEXT",0)):
            s=start(build(mode,2))
            m.apply(s,"CW","attempt",["A0506","other",1],lambda n:3)
            self.assertEqual(s["pending"]["capacity"],expected)
            self.assertEqual(s["pending"]["adjusted"],5)
            m.apply(s,"CW","return",["A0506","other",expected],None)
            m.validate(s)
            self.assertEqual(s["balances"]["A0506"],[12,8])

    def test_marked(self):
        v=build(damage=2)
        v["rules"]["single_rows"]["MAJOR"]=[5]
        h=game(v)
        self.assertIn(["attempt",["A0506","tank",1]],h.candidates("CW"))

    def test_cities(self):
        h=game(build(split=True))
        r=settle(h)
        self.assertEqual(r["spent"],{"A0506":[9,6],"B1232":[6,4]})
        self.assertEqual(set(r["pools"]["B1232"]),{"tank"})
        self.assertEqual(len(r["attempts"]),3)
        self.assertEqual(sum(x["accepted"] for e in h.record()["events"] for x in e["draws"]),3)

    def test_full_city_after_return(self):
        def fill(v):
            w=v["layout"]
            for k in "34567":
                a=w["army"]["units"]
                a[k]=deepcopy(a["2"])|dict(physical="f"+k)
                w["services"][k]=dict(w["services"]["2"],physical="f"+k)
                w["ground"]["menus"][k]=w["ground"]["menus"]["2"].copy()
        h=game(build(tune=fill))
        r=settle(h)
        c=r["capacity"]["A0506"]
        self.assertEqual(c["before"],0)
        self.assertGreater(c["weight"],0)
        self.assertFalse(c["fit"])
        self.assertFalse(r["activated"])

    def test_same_hex_rounding(self):
        h=game()
        for k in ("tank","other"):
            play(h,"attempt","A0506",k,1)
            play(h,"return","A0506",k,1)
        self.assertEqual(settle(h)["capacity"]["A0506"]["weight"],1)

    def test_no_auto_use(self):
        h=game()
        play(h,"finish")
        self.assertFalse(h.record()["cursor"])
        r=settle(h)
        self.assertEqual(r["pools"],{})
        self.assertEqual(r["spent"]["A0506"],[0,0])

    def test_ownership(self):
        h=game()
        self.assertFalse(h.candidates("AX"))
        self.assertNotIn("balances",h.observe("AX"))
        data=h.observe("CW")
        data["balances"].clear()
        self.assertNotEqual(data,h.observe("CW"))
        with self.assertRaises(ValueError):
            move(h,"AX","finish")

    def test_no_unearned_success(self):
        h=game()
        play(h,"attempt","A0506","tank",1)
        for op,args in (("finish",[]),("return",["A0506","other",1]),
                        ("return",["A0506","tank",True]),("return",["A0506","tank",2])):
            with self.assertRaises(ValueError):
                play(h,op,*args)
        cp=h.checkpoint()
        with self.assertRaises(ValueError):
            m.release(cp,expected=digest(cp))
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,8)
        self.assertEqual(settle(h),settle(engine.restore(cp,expected=digest(cp))))

    def test_parent(self):
        v=build()
        cp=v["prior"]
        cp["record"]["events"][0]["args"][1]="B1232"
        for pin in (v["pin"],digest(cp)):
            with self.assertRaises(ValueError):
                start(v|dict(pin=pin))
        cp=parent().checkpoint()
        with self.assertRaises(ValueError):
            start(v|dict(prior=cp,pin=digest(cp)))

    def test_schema(self):
        v=build()
        for change in (dict(damage={}),dict(mode="best"),dict(proof=0),dict(damage={"A0506":True}),
                       dict(damage={"A0506":4}),dict(extra=0)):
            with self.assertRaises(ValueError):
                start(v|change)
        for bad in (dict(faces=True),dict(correction=[0,2,1,2]),dict(price=[1,False]),
                    dict(single_rows={"MAJOR":[3]}),dict(MAJOR=[10]),dict(no_single=101)):
            with self.assertRaises(ValueError):
                start(v|dict(rules=v["rules"]|bad))

    def test_resealed_credit(self):
        s=start(build())
        s["balances"]["A0506"][0]+=40
        s["data"]["initial"]["A0506"][0]+=40
        s["seal"]=digest([s["manifest"],s["data"]])
        with self.assertRaisesRegex(ValueError,"EK_ROOT"):
            engine.Engine(m.name,s,8)

    def test_zero_quantity_and_moved_stock(self):
        h=game()
        for values in (["A0506","tank",0],["A0506","tank",4],["B1232","tank",1],
                       ["A0506","tank",True],["A0506","unknown",1]):
            with self.assertRaises(ValueError):
                play(h,"attempt",*values)
        self.assertEqual(h.record()["cursor"],0)
        self.assertEqual(h.version,0)

    def test_tamper(self):
        h=game()
        play(h,"attempt","A0506","tank",2)
        for key,change in (("balances",{"A0506":[0,0]}),("status","OPEN"),
                           ("pending",dict(h.state["pending"],die=False))):
            with self.assertRaises(ValueError):
                m.validate(h.state|{key:change})
        settle(h)
        cp=deepcopy(h.checkpoint())
        cp["record"]["events"][0]["draws"][0]["raw"]+=1
        with self.assertRaises(ValueError):
            m.release(cp,expected=digest(cp))
