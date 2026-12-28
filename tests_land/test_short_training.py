"""EY. One artificial stationary class and a separate moving column."""
from copy import deepcopy
import unittest

from land import engine,opening_stacks,short_column
from land.kernel import SIDES,digest
from tests_land.test_academy import rules
from tests_land.test_short_column import source as column,send
from tests_land.test_opening_lift import finish as issue,game as choose
from tests_land.test_opening_march import plan as route
from tests_land.test_opening_ready import refresh
from tests_land.test_short_placement import stamp,plan as place
from land import short_training as m


def source():
    v=column()
    t=v["ticket"]
    q=t["source"]["source"]
    b=q["base"]
    b.pop("trucks",None)
    for k in "bd":
        b["units"][k]["received"]=[0]*3
    for k in "ab":
        q["army"]["units"][k]["holds"]=["TRAINING"]
    q["army"]["units"]["d"]["at"]="A0101"
    q["arrival"]["units"]["d"]["morale"]=[2,2]
    q["arrival"]["units"]["d"]["printing"]["entry"]=None
    q["school"].update(students=["a","b"],teacher="d")
    r=rules()
    r.update(home=["A0101"],schools={"CW":["A0101"],"AX":[]},morale_period=2)
    rates=v["march"]["area"]["rules"]
    r.update({k:rates[k] for k in r.keys()&rates.keys()})
    return rebuild(dict(trial=v,proof=digest("school"),rules=r))


def rebuild(data):
    v=data["trial"]
    t=v["ticket"]
    q=t["source"]["source"]
    b=refresh(q)["base"]
    w=t["stacks"]
    w["army"]=q["army"]
    t["stop"]=opening_stacks.review(w,expected=digest(w))
    b["stop"]=t["stop"]["seal"]
    h=choose(t["source"])
    issue(h)
    t["lift"]=h.checkpoint()
    v["march"]=route(t)
    e=v["entry"]
    e.update(base=deepcopy(b),stacks=deepcopy(w))
    stamp(e)
    v["admission"]=place(e)
    assert b["seal"]==e["base"]["seal"]
    return data


def plan(v):
    return m.bind(v,expected=digest(v))


def start(v):
    p=plan(v)
    return engine.Engine(m.name,m.opening(p,expected=p["seal"]),33)


def play(h,phase="END",train=True):
    while h.state["phase"]!=phase:
        assert h.version<100
        op,args=h.candidates(h.state["actor"])[-1]
        if op=="STUDY" and not train:
            op,args="WAIT",[]
        send(h,op,*args)


def finish(v,h):
    play(h)
    c=h.checkpoint()
    return m.release(v,c,expected=digest(c))


class Class(unittest.TestCase):
    def test_stationary(self):
        v=source()
        h=start(v)
        out=finish(v,h)
        self.assertEqual(out["students"],["a","b"])
        self.assertEqual(out["morale"],{"a":2,"b":2})
        self.assertEqual([r["base"] for r in out["reports"]],[0,1,1,2,2,2])
        self.assertEqual([r["remaining"] for r in out["reports"]],[3,2,1,0,0,0])
        self.assertEqual([r["teacher"] for r in out["reports"]],["d"]*4+[None]*2)
        self.assertEqual(out["stop"],[2,3])
        self.assertEqual(out["strict"],"UNRESOLVED")
        self.assertFalse(out["activated"] or h.disposition().ranked or h.disposition().strict)
        self.assertFalse(any(h.candidates(side) for side in SIDES))
        self.assertEqual(out.pop("seal"),digest(out))

    def test_late_credit_and_one_actor(self):
        h=start(source())
        send(h,"FIRST","AX")
        send(h,"WEATHER")
        self.assertEqual(h.candidates("AX"),[])
        self.assertEqual(h.candidates("CW"),[["WAIT",[]],["STUDY",["d"]]])
        send(h,"STUDY","d")
        self.assertEqual(h.state["actor"],"AX")
        send(h,"STOP")
        self.assertEqual(h.state["classroom"]["i"],0)
        self.assertEqual(h.state["reports"],[])
        send(h,"STOP")
        self.assertEqual(h.state["classroom"]["i"],1)
        self.assertEqual(h.state["reports"][0]["progress"],1)

    def test_capacity_at_arrival(self):
        v=source()
        x=finish(v,start(v))
        self.assertEqual([r["reserved"] for r in x["reports"]],[0]+[2]*5)
        self.assertEqual([r["occupied"] for r in x["reports"]],[7,9,9,9,11,11])
        self.assertEqual([r["at"] for r in x["reports"]],
                         [[1,1],[1,2],[1,3],[2,1],[2,2],[2,3]])

    def test_no_prepayment(self):
        v=source()
        h=start(v)
        play(h,train=False)
        x=finish(v,h)
        self.assertEqual(x["morale"],{"a":0,"b":0})
        self.assertEqual([r["occupied"] for r in x["reports"]],[9]+[11]*5)
        self.assertTrue(all(r["remaining"]==4 for r in x["reports"]))

    def test_morale_ceiling(self):
        v=source()
        q=v["trial"]["ticket"]["source"]["source"]
        a=q["arrival"]["units"]["d"]
        a["morale"]=[2,1]
        a["printing"]["entry"]=1
        h=start(rebuild(v))
        play(h,"COURSE")
        self.assertEqual(h.candidates("CW"),[["WAIT",[]]])
        with self.assertRaises(ValueError):
            send(h,"STUDY","d")

    def test_printed_rating_can_be_negative(self):
        v=source()
        q=v["trial"]["ticket"]["source"]["source"]
        a=q["arrival"]["units"]["d"]
        a["morale"]=[-1,-1]
        a["printing"]["basic"]=-1
        h=start(rebuild(v))
        play(h,"COURSE")
        self.assertIn(["STUDY",["d"]],h.candidates("CW"))

    def test_threshold(self):
        for n,ratio,allowed in ((3,[1,4],False),(4,[5,8],False),(5,[5,8],True),(6,[5,8],True)):
            v=source()
            v["rules"]["instructor_ratio"]=ratio
            q=v["trial"]["ticket"]["source"]["source"]
            q["army"]["units"]["d"]["current"]=n
            q["loads"]["units"]["d"]["toe"]=n
            a=q["arrival"]["units"]["d"]
            a["printing"]["strength"]="U"+str(n)
            a.update(kind="UNDER",toe=n)
            h=start(rebuild(v))
            play(h,"COURSE")
            self.assertEqual(["STUDY",["d"]] in h.candidates("CW"),allowed)

    def test_remote(self):
        v=source()
        v["trial"]["ticket"]["source"]["source"]["army"]["units"]["d"]["at"]="B1010"
        h=start(rebuild(v))
        play(h,"COURSE")
        self.assertEqual(h.candidates("CW"),[["WAIT",[]]])

    def test_inconsistent_cohort(self):
        v=source()
        q=v["trial"]["ticket"]["source"]["source"]
        a=q["arrival"]["units"]["b"]
        a["morale"]=[2,1]
        a["printing"]["entry"]=1
        with self.assertRaisesRegex(ValueError,"EY_COHORT"):
            plan(rebuild(v))

    def test_location_and_tariff(self):
        v=source()
        v["rules"].update(home=[],schools={"CW":["B1010"],"AX":[]})
        with self.assertRaisesRegex(ValueError,"EY_SITE"):
            plan(v)
        v=source()
        v["rules"]["idle_gain"]+=1
        with self.assertRaisesRegex(ValueError,"EY_RATES"):
            plan(v)

    def test_not_early_or_twice(self):
        h=start(source())
        play(h,"COURSE")
        before=h.checkpoint()
        for op,args in (("STOP",[]),("ARRIVE",[]),("STUDY",["a"]),("STUDY",["b"]),
                        ("STUDY",["c"]),("STUDY",["d","d"])):
            with self.assertRaises(ValueError):
                send(h,op,*args)
        self.assertEqual(h.checkpoint(),before)
        send(h,"STUDY","d")
        with self.assertRaises(ValueError):
            send(h,"WAIT")

    def test_visibility(self):
        h=start(source())
        play(h,"COURSE")
        send(h,"STUDY","d")
        y=h.observe("CW")
        self.assertEqual(y["selected"],["STUDY",["d"]])
        y["selected"][1].clear()
        self.assertEqual(h.observe("CW")["selected"],["STUDY",["d"]])
        self.assertFalse({"selected","students","training","reports"}&h.observe("AX").keys())

    def test_parents(self):
        v=source()
        h=start(v)
        play(h)
        cp=h.checkpoint()
        v["rules"]["morale_period"]+=1
        with self.assertRaisesRegex(ValueError,"EY_REBIND"):
            m.release(v,cp,expected=digest(cp))
        cp["record"]["events"][2].update(action="WAIT",args=[])
        with self.assertRaises(ValueError):
            m.release(source(),cp,expected=digest(cp))

    def test_only_replay_between_portions(self):
        v=source()
        h=start(v)
        play(h,"COURSE")
        send(h,"STUDY","d")
        send(h,"STOP")
        cp=h.checkpoint()
        copy=engine.restore(cp,expected=digest(cp))
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,33)
        with self.assertRaisesRegex(ValueError,"EY_PARTIAL"):
            m.release(v,cp,expected=digest(cp))
        self.assertEqual(finish(v,h),finish(v,copy))

    def test_private_plan_and_seal(self):
        v=source()
        expected=digest(v)
        p=plan(v)
        v["rules"]["morale_period"]=1
        self.assertEqual(p["classroom"]["rules"]["morale_period"],2)
        with self.assertRaises(ValueError):
            m.bind(v,expected=expected)
        p["classroom"]["units"]["a"]["progress"]=1
        with self.assertRaises(ValueError):
            m.opening(p,expected=p["seal"])

    def test_study_independent_of_other_moves(self):
        v=source()
        h=start(v)
        play(h,"PORTION")
        op,args=next((k,a) for k,a in h.candidates("CW") if k=="STEP")
        send(h,op,*args)
        x=finish(v,h)
        self.assertEqual(x["morale"]["a"],2)
        witness=x["column"]
        history=short_column.release(v["trial"],witness,expected=digest(witness))
        self.assertEqual(history["periods"][0]["steps"][0]["at"],args[0])
        self.assertEqual(history["positions"]["a"],"A0101")
        self.assertEqual(witness["record"]["cursor"],h.record()["cursor"])
