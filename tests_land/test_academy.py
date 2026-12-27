"""DD. Consecutive training windows on invented formations and rates."""
from copy import deepcopy
import unittest

from land import academy as m,engine,refit
from land.kernel import digest
from tests_land.test_refit import stage


def rules():
    return stage()["rules"]|dict(battalion=4,training_period=5,replacement_cost=2,
                                 home=["a"],unabsorbed=-2,company_max=3,route_stack=8)


def unit(**patch):
    return dict(side="CW",at="a",kind="infantry",level="battalion",steps=3,maximum=7,
                base=1,ceiling=1,spent="0",progress=0,cpa=4,cohesion=-4,training=False,
                combat=True,has_tanks=False,role="line",stack=1)|patch


def stock(**patch):
    return dict(side="CW",at="a",kind="infantry",to="s",trained=False,progress=0,count=4,spent="0")|patch


def tick(**costs):
    return {k:str(n) for k,n in costs.items()}


def scene(count=2,**patch):
    v=dict(side="CW",proof=digest("intake"),first=[3,3],rules=rules(),
           units=dict(t=unit(),s=unit(base=-1,level="brigade",stack=2)),pools={"p":stock()},
           sites={"a":[3,0,True]},arrivals={},costs=[{} for _ in range(count)],
           plans={"both":{"s":"t","p":"t"},"one":{"s":"t"},"rp":{"p":"t"}},
           policy=dict(interrupt="COMMON",activity="COMMON",open="COMMON",infantry="COMMON"))
    return v|patch


def start(v=None):
    v=scene() if v is None else v
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),23)


def act(h,key="both",side="CW"):
    op,args=("STUDY",[key]) if key else ("WAIT",[])
    h.submit(f"x{h.version}",h.version,side,op,args)


def output(h):
    c=h.checkpoint()
    return m.release(c,expected=digest(c))


def full(h):
    for _ in range(5):
        if h.state["phase"]!="COURSE":
            return h
        act(h)
    return h


def commando(role="SAS",count=5):
    v=scene(count,units={"s":unit(role=role),"t":unit()},pools={"p":stock(kind="commando")},
            plans={"owner":{"p":"s"},"other":{"p":"t"}})
    v["sites"]["a"][0]=4
    return v


class TrainingTests(unittest.TestCase):
    def test_same_teacher_and_capacity(self):
        h=start()
        self.assertEqual(h.candidates("CW"),[["STUDY",[k]] for k in ("both","one","rp")])
        self.assertFalse(h.candidates("AX"))
        act(h)
        self.assertEqual(h.state["reports"][0]["capacity"]["a"],[3,3])
        self.assertEqual(h.state["units"]["t"]["cohesion"],-4)
        self.assertEqual(h.state["units"]["s"]["cohesion"],-4)
        self.assertFalse(h.state["pools"]["p"]["trained"])
        act(h)
        record=output(h)
        self.assertEqual(record["next"],[4,2])
        self.assertEqual([x["at"] for x in record["reports"]],[[3,3],[4,1]])
        self.assertTrue(record["pools"]["p"]["trained"])
        self.assertEqual(record["units"]["s"]["base"],0)
        self.assertFalse(record["strict"] or record["ranked"])
        self.assertEqual(h.record()["cursor"],0)

    def test_teacher_minimum_and_combat_flags(self):
        for steps,ok in ((2,False),(3,True),(4,True)):
            v=scene()
            v["units"]["t"].update(steps=steps)
            self.assertEqual(["STUDY",["both"]] in start(v).candidates("CW"),ok)
        for patch in [dict(combat=False),dict(level="company"),dict(base=0),dict(kind="hq")]:
            v=scene()
            v["units"]["t"].update(patch)
            self.assertEqual(start(v).candidates("CW"),[["STOP",[]]])

    def test_tank_exception_and_infantry_interpretation(self):
        v=scene()
        v["units"]["s"].update(has_tanks=True)
        self.assertEqual(start(v).candidates("CW"),[["STUDY",["rp"]]])
        v["units"]["t"]["kind"]="tank"
        self.assertEqual(output(full(start(v)))["units"]["s"]["base"],0)
        v["units"]["s"]["has_tanks"]=False
        h=start(v)
        act(h)
        self.assertEqual(h.state["reason"],"UNRESOLVED_DD_INFANTRY")
        v["policy"]["infantry"]="TYPE"
        self.assertNotIn(["STUDY",["one"]],start(v).candidates("CW"))
        v["policy"]["infantry"]="ANY"
        self.assertEqual(output(full(start(v)))["units"]["s"]["base"],0)

    def test_instructor_cannot_be_a_student(self):
        v=scene(plans={"cycle":{"t":"s","s":"t"},"self":{"p":"t","t":"t"}})
        self.assertEqual(start(v).candidates("CW"),[["STOP",[]]])

    def test_friendly_same_school(self):
        v=scene(sites={"a":[4,0,True],"b":[3,0,True]})
        v["units"]["t"]["at"]="b"
        self.assertEqual(start(v).candidates("CW"),[["WAIT",[]]])
        v["units"]["t"]["at"]="a"
        v["rules"].update(schools={"CW":["b"],"AX":["z"]},home=["b"])
        self.assertEqual(start(v).candidates("CW"),[["WAIT",[]]])

    def test_axis_only_replacements(self):
        v=scene(side="AX",sites={"z":[3,0,True]})
        for row in [*v["units"].values(),*v["pools"].values()]:
            row.update(side="AX",at="z")
        h=start(v)
        self.assertEqual(h.candidates("AX"),[["STUDY",["rp"]]])
        for _ in range(2):
            act(h,"rp","AX")
        self.assertTrue(output(h)["pools"]["p"]["trained"])
        self.assertEqual(h.state["units"]["s"]["base"],-1)

    def test_arrival_phase_and_no_borrowing(self):
        h=start(scene(3,arrivals={"p":[4,1]}))
        self.assertNotIn("p",h.observe("CW")["pools"])
        self.assertNotIn(["STUDY",["rp"]],h.candidates("CW"))
        act(h,"one")
        self.assertIn("p",h.observe("CW")["pools"])
        act(h)
        self.assertEqual(h.state["pools"]["p"]["progress"],1)
        act(h,"rp")
        self.assertTrue(output(h)["pools"]["p"]["trained"])

    def test_saturation_and_other_trainees(self):
        v=scene(4)
        v["units"]["s"]["base"]=0
        v["sites"]["a"][0]=4
        h=start(v)
        act(h)
        act(h)
        self.assertEqual(h.candidates("CW"),[["WAIT",[]]])
        act(h,None)
        act(h,None)
        q=output(h)["units"]
        self.assertEqual((q["s"]["base"],q["s"]["cohesion"],q["t"]["cohesion"]),(1,0,0))

    def test_background_and_partial_battalion(self):
        v=scene(sites={"a":[3,1,True]})
        h=start(v)
        self.assertEqual(h.candidates("CW"),[["STOP",[]]])
        h.submit("stop",0,"CW","STOP",[])
        self.assertEqual(h.state["reason"],"UNRESOLVED_DD_CAPACITY")
        v["pools"]["p"]["count"]=3
        h=start(v)
        act(h)
        self.assertEqual(h.state["reason"],"UNRESOLVED_DD_PARTIAL")
        self.assertFalse(h.state["reports"])
        self.assertFalse(h.candidates("CW"))
        v["sites"]["a"][0]=4
        h=full(start(v))
        self.assertEqual(output(h)["reports"][0]["capacity"]["a"],[3,4])

    def test_interrupt_has_no_implicit_reset(self):
        for policy,credit in (("KEEP",1),("RESET",0),("COMMON",None)):
            v=scene(costs=[{},tick(p="1/2")])
            v["policy"]["interrupt"]=policy
            h=full(start(v))
            if credit is None:
                self.assertEqual(h.state["reason"],"UNRESOLVED_DD_INTERRUPT")
                self.assertEqual(len(h.state["reports"]),1)
                self.assertEqual(h.state["units"]["s"]["base"],-1)
            else:
                q=output(h)
                self.assertEqual(q["pools"]["p"]["progress"],credit)
                self.assertEqual(q["units"]["s"]["base"],0)
                self.assertFalse(q["pools"]["p"]["trained"])

    def test_teacher_cost_is_separate(self):
        for policy,progress in (("COMMON",None),("PRESENT",1),("IDLE",0)):
            v=scene(costs=[tick(t="1/2")],sites={"a":[4,0,True]})
            v["policy"]["activity"]=policy
            h=full(start(v))
            if progress is None:
                self.assertEqual(h.state["reason"],"UNRESOLVED_DD_ACTIVITY")
            else:
                q=output(h)
                self.assertEqual(q["pools"]["p"]["progress"],progress)
                self.assertEqual(q["units"]["s"]["progress"],progress)
                self.assertEqual(q["units"]["t"]["cohesion"],-4)

    def test_absent_student_cannot_hide_an_interruption(self):
        for key in (None,"one"):
            for policy in ("COMMON","KEEP","RESET"):
                v=scene(sites={"a":[4,0,True]},costs=[{},tick(p="1/2"),{}])
                v["policy"]["interrupt"]=policy
                h=start(v)
                act(h)
                act(h,key)
                if policy=="COMMON":
                    self.assertEqual(h.state["reason"],"UNRESOLVED_DD_INTERRUPT")
                    continue
                act(h,"rp")
                q=output(h)
                self.assertEqual(q["pools"]["p"]["trained"],policy=="KEEP")
                skipped,=[r for r in q["reports"][1]["log"] if r["student"]=="p"]
                self.assertEqual((skipped["instructor"],skipped["status"]),(None,"INTERRUPTED"))

    def test_spending_after_graduation_or_during_pause(self):
        v=scene(sites={"a":[4,0,True]},costs=[{},{},tick(p=1,s=1)])
        h=start(v)
        act(h)
        act(h,"rp")
        act(h,None)
        self.assertEqual(h.state["reason"],"UNRESOLVED_DD_INTERRUPT")
        v["policy"]["interrupt"]="RESET"
        h=start(v)
        act(h)
        act(h,"rp")
        act(h,None)
        self.assertTrue(output(h)["pools"]["p"]["trained"])
        self.assertEqual(output(h)["units"]["s"]["progress"],0)

    def test_special_cannot_skip_out_of_an_interruption(self):
        for kind in ("LAY","SAS"):
            v=commando(kind,3)
            v["rules"]["training_period"]=2
            v["costs"][1]=tick(p=1)
            v["policy"]["interrupt"]="RESET"
            h=start(v)
            for key in ("owner",None,"owner"):
                act(h,key)
            self.assertFalse(output(h)["special"])
            self.assertEqual(h.state["pools"]["p"]["progress"],1)

    def test_credit_cannot_predate_arrival(self):
        for v,n in ((scene(),2),(commando(),5)):
            v["arrivals"]={"p":[3,2]}
            v["pools"]["p"].update(trained=True,progress=n)
            with self.assertRaises(ValueError):
                start(v)
        v=scene(first=[1,1])
        v["units"]["s"]["progress"]=1
        with self.assertRaises(ValueError):
            start(v)
        v=scene(arrivals={"p":[3,2]})
        v["pools"]["p"]["progress"]=1
        self.assertEqual(start(v).state["pools"]["p"]["progress"],1)

    def test_special_receipts_require_the_assigned_instructor(self):
        for role in ("SAS","LAY"):
            for gt in (1,2,3):
                for os in (1,2,3):
                    for n in range(6):
                        v=commando(role,1)
                        v["arrivals"]={"p":[1,1],"s":[gt,os]}
                        v["pools"]["p"].update(progress=n,trained=n==5)
                        if n>3*(3-gt)+3-os:
                            with self.assertRaises(ValueError):
                                start(v)
                        else:
                            self.assertEqual(start(v).state["pools"]["p"]["progress"],n)

    def test_pool_limit_and_target_morale(self):
        for paid in ("4","9/2"):
            h=start(scene(costs=[tick(p=paid)]))
            if paid=="4":
                act(h)
                self.assertEqual(output(h)["pools"]["p"]["progress"],0)
            else:
                self.assertEqual(h.candidates("CW"),[["STOP",[]]])
                h.submit("q",0,"CW","STOP",[])
                self.assertEqual(h.state["reason"],"UNRESOLVED_DD_COLLAPSE")
                self.assertEqual(h.state["collapsed"],{"p":-10})
                with self.assertRaises(ValueError):
                    output(h)
        h=start()
        self.assertEqual(h.observe("CW")["morale"],{"p":-2})

    def test_uncrating_policies(self):
        for policy in ("COMMON","OPEN","TEACH"):
            v=scene(plans={"crate":{"p":""},"crew":{"p":"t"}},sites={"a":[4,0,True]})
            v["units"]["s"]["kind"]="gun"
            v["pools"]["p"]["kind"]="gun"
            v["policy"]["open"]=policy
            h=start(v)
            if policy=="COMMON":
                act(h,"crate")
                self.assertEqual(h.state["reason"],"UNRESOLVED_DD_OPEN")
            else:
                self.assertEqual(["STUDY",["crate"]] in h.candidates("CW"),policy=="OPEN")
                for _ in range(2):
                    act(h,"crate" if policy=="OPEN" else "crew")
                self.assertTrue(output(h)["pools"]["p"]["trained"])

    def test_commando_must_train_with_recipient(self):
        for kind in ("LAY","SAS"):
            h=start(commando(kind))
            for _ in range(5):
                self.assertNotIn(["STUDY",["other"]],h.candidates("CW"))
                act(h,"owner")
            q=output(h)
            self.assertTrue(q["pools"]["p"]["trained"])
            self.assertEqual(q["special"],{"s":{"stocks":["p"],"points":4,"count":2}})
            self.assertIsNone(q["refit"])
            self.assertEqual(q["units"]["s"]["steps"],3)

    def test_lay_home_station(self):
        for kind in ("LAY","SAS"):
            v=commando(kind)
            v["rules"]["home"]=["b"]
            v["rules"]["schools"]["CW"].append("b")
            self.assertEqual(["STUDY",["owner"]] in start(v).candidates("CW"),kind=="SAS")

    def test_shared_special_stock_cannot_duplicate_a_loss(self):
        v=commando()
        v["units"]["s"]["steps"]=6
        v["pools"]["x"]=stock(kind="commando")
        v["plans"]["owner"]["x"]="s"
        h=start(v)
        for _ in range(5):
            act(h,"owner")
        self.assertEqual(output(h)["special"],{"s":{"stocks":["p","x"],"points":2,"count":1}})
        v["first"]=[110,2]
        h=start(v)
        for _ in range(5):
            act(h,"owner")
        self.assertEqual(output(h)["special"],{})

    def test_no_ordinary_shortcut_for_special_points(self):
        for kind in ("LAY","SAS"):
            v=commando(kind)
            v["pools"]["p"]["kind"]="infantry"
            with self.assertRaises(ValueError):
                start(v)

    def test_absorption_only_next_stage(self):
        h=start()
        act(h)
        with self.assertRaises(ValueError):
            output(h)
        act(h)
        q=output(h)
        self.assertEqual(q["units"]["s"]["steps"],3)
        child=engine.Engine(refit.name,q["refit"],3)
        child.submit("next",0,"CW","REFIT",["p",3])
        self.assertEqual(child.state["units"]["s"]["steps"],6)
        self.assertEqual(child.state["units"]["s"]["spent"],"2")
        self.assertEqual(child.state["points"]["p"]["count"],1)
        self.assertEqual(output(h)["pools"]["p"]["count"],4)

    def test_terminal_never_creates_an_extra_stage(self):
        final=output(full(start(scene(first=[111,2]))))
        self.assertIsNone(final["next"])
        self.assertIsNone(final["refit"])
        with self.assertRaises(ValueError):
            start(scene(first=[111,3]))

    def test_bad_plan_or_receipt(self):
        for patch in (dict(first=[True,1]),dict(first=[0,2]),dict(costs=[]),
                      dict(arrivals={"s":[4,1]}),dict(arrivals={"no":[3,3]}),
                      dict(costs=[tick(p="5.5")]),dict(costs=[{"s":False}]),
                      dict(arrivals={"p":[4,1]},costs=[tick(p=1),{}]),
                      dict(costs=[tick(t=5)]),dict(plans={"x":{"s":"ghost"}}),
                      dict(plans={"x":{}}),dict(units={"p":unit()}),
                      dict(pools={"p":stock(to="t",count=False)}),
                      dict(pools={"p":stock(kind="tank")}),dict(pools={"p":stock(progress=1)},
                                                               arrivals={"p":[4,1]}),
                      dict(sites={"a":[True,0,False]}),dict(policy={}),dict(proof="fake"),
                      dict(extra="overrule")):
            with self.assertRaises(ValueError,msg=str(patch)):
                start(scene(**patch))
        for patch in (dict(training=True),dict(spent="1"),dict(combat=1),dict(side="AX"),
                      dict(stack=False),dict(steps=0),dict(at="b"),dict(progress=1),
                      dict(cpa=0),dict(extra=True)):
            v=scene()
            v["units"]["t"].update(patch)
            with self.assertRaises(ValueError,msg=str(patch)):
                start(v)

    def test_receipt_tampering_and_bad_commands(self):
        h=start()
        before=h.record()
        for actor,op,args in (("AX","STUDY",["one"]),("CW","STOP",[]),("CW","WAIT",[]),
                              ("CW","STUDY",["both",1]),("CW","STUDY",["none"])):
            with self.assertRaises(ValueError):
                h.submit("a",0,actor,op,args)
            self.assertEqual(h.record(),before)
        self.assertFalse({"plans","costs","pools","units","arrivals","proof"}&h.observe("AX").keys())
        act(h)
        with self.assertRaises(ValueError):
            h.submit("x0",1,"CW","STUDY",["both"])
        with self.assertRaises(ValueError):
            h.submit("z",0,"CW","STUDY",["both"])
        act(h)
        cp=h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).state,h.state)
        for key,val in (("reports",[]),("ledger",[]),("phase","COURSE"),("units",{}),("i",0)):
            with self.assertRaises(ValueError):
                m.validate(h.state|{key:val})
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,2)
        for key in ("events","tip","cursor","state"):
            c=deepcopy(cp)
            c["record"][key]=True
            with self.assertRaises(ValueError):
                m.release(c,expected=digest(c))
        self.assertFalse(h.disposition().ranked)
