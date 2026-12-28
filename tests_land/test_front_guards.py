"""FE. A direct handoff with artificial movement and stack thresholds."""
from copy import deepcopy
import unittest

from land import engine,front_guards as m
from land.kernel import digest
from tests_land import test_front_losses as fd


def terms():
    return dict(capacity=4,camp=3,limit=10,free=2,infantry=1,convoy=4,guard=7,
                timing="POST",stack_cost=1,proof=digest("synthetic"))


def data(parts=(4,),seed=9,**kw):
    v,orders,first=fd.began(parts,seed=seed,**kw)
    loss=fd.choose(fd.game(first)).checkpoint()
    return [v,orders,first,loss,terms()]


def plan(inputs):
    return m.bind(*inputs,expected=digest(inputs))


def start(p):
    return engine.Engine(m.name,m.opening(p,expected=p["seal"]),33)


def accept(h):
    op,args=h.candidates("AX")[0]
    h.submit("post",0,"AX",op,args)
    return h


def shift(p,*,rules=None,route=None,change=None):
    t,r=deepcopy(p["commit"]),deepcopy(p["receipt"])
    if change:
        change(r["settlement"])
    del r["seal"]
    r["seal"]=digest(r)
    return m._plan(t,r,p["route"]|(route or {}),p["rules"]|(rules or {}))


class Handoff(unittest.TestCase):
    def test_cost_and_transfer(self):
        p=plan(data())
        h=start(p)
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.candidates("AX"),[["ACCEPT",["d"]]])
        accept(h)
        move=h.state["handoff"]
        self.assertEqual(move["route"],["B1111","B1112"])
        self.assertEqual(move["prisoners"]["spent"],0)
        self.assertEqual(move["site"],dict(count=1,guards=1,camp=False))
        self.assertEqual(move["prisoners"]["custodian"],move["guard"]["id"])
        self.assertEqual(move["guard"]["spent"],4)
        self.assertEqual(move["guard"]["cpa"],7)
        self.assertEqual(move["donor"]["after"],5)
        self.assertFalse(h.candidates("AX") or h.disposition().strict)
        self.assertEqual(h.record()["cursor"],0)

    def test_guard_crosses_shell_threshold(self):
        p=plan(data((1,),seed=5))
        m1=accept(start(p)).state["handoff"]
        self.assertEqual(m1["guard"]["cohesion"],-2)
        self.assertEqual(m1["donor"]["cohesion"],-2)
        self.assertTrue(m1["donor"]["shell"])
        self.assertFalse(p["receipt"]["settlement"]["defense"]["units"]["d"]["shell"])
        self.assertEqual(m1["donor"]["after"]+m1["guard"]["steps"],4)

    def test_first_hex_only(self):
        p=plan(data((3,4)))
        self.assertEqual(p["donors"],["b"])
        self.assertEqual(accept(start(p)).state["handoff"]["route"],["B1011","B1012"])

    def test_no_transfer_on_absent_claim(self):
        inputs=data(capture=False)
        p=plan(inputs)
        h=start(p)
        self.assertEqual(h.state["phase"],"CLEAR")
        self.assertFalse(h.candidates("AX"))
        cp=h.checkpoint()
        result=m.release(*inputs,cp,expected=digest(cp))
        self.assertIsNone(result["handoff"])
        self.assertFalse(result["activated"])

    def test_cannot_reissue_a_claim(self):
        p=plan(data())
        for x in (dict(assigned=True),dict(count=0),dict(unit="b"),
                  dict(at="B1112"),dict(target="B1111"),dict(owner="AX")):
            with self.assertRaises(ValueError):
                shift(p,change=lambda r:r["claim"].update(x))
        with self.assertRaises(ValueError):
            shift(p,change=lambda r:r.update(claim=None))

    def test_no_choice_if_escort_must_already_exist(self):
        d=data()
        d[-1]["timing"]="COMMON"
        h=start(plan(d))
        self.assertEqual(h.state["phase"],"BLOCKED")
        self.assertFalse(h.candidates("AX"))
        cp=h.checkpoint()
        r=m.release(*d,cp,expected=digest(cp))
        self.assertEqual(r["held"],"UNRESOLVED_FE_ESCORT")
        self.assertIsNone(r["handoff"])

    def test_size_or_defense_must_rule_out_control(self):
        p=plan(data())
        q=p["route"]
        self.assertEqual(q["size"],2)
        self.assertEqual(p["held"],"")
        self.assertEqual(shift(p,route=dict(cutoff=35))["held"],"UNRESOLVED_FE_CONTROL")
        self.assertFalse(shift(p,route=dict(cutoff=35,stack=2))["held"])

    def test_stop_limit_and_spent(self):
        p=plan(data())
        n=p["route"]["positions"]["B1112"]
        self.assertFalse(shift(p,route=dict(limit=n+1))["held"])
        self.assertEqual(shift(p,route=dict(limit=n))["held"],"UNRESOLVED_FE_STOP")
        self.assertEqual(shift(p,rules=dict(guard=3))["held"],"UNRESOLVED_FE_DONOR")

    def test_no_engaged_or_last_step(self):
        a=plan(data(seed=5))
        self.assertEqual(a["held"],"UNRESOLVED_FE_OCCUPANT")
        def one(s):
            d=s["defense"]
            d.update(after=1,loss=7)
            d["units"]["d"]=m.fd._after(8,7)
        p=shift(plan(data()),change=one)
        self.assertEqual(p["held"],"UNRESOLVED_FE_DONOR")

    def test_bad_contract(self):
        p=plan(data())
        for k,x in (("proof",None),("timing","ANY"),("free",0),("stack_cost",True),
                    ("infantry",2),("capacity",-1),("guard",None)):
            with self.assertRaises(ValueError):
                shift(p,rules={k:x})

    def test_group_ceiling_and_capacity(self):
        p=plan(data())
        def two(r):
            r["claim"]["count"]=2
            r["attack"].update(loss=2,captives=2,after=6)
        for k in ("camp","capacity"):
            self.assertEqual(shift(p,rules={k:1},change=two)["held"],"UNRESOLVED_FE_GROUP")
        self.assertFalse(shift(p,rules=dict(camp=2,capacity=2),change=two)["held"])

    def test_mismatched_survivors_and_costs(self):
        p=plan(data())
        for name,value in (("other",-1),("before",True),("loss",True),("after",True),
                           ("captives",-1),("assigned",0)):
            with self.assertRaises(ValueError):
                shift(p,change=lambda r:r["attack"].update({name:value}))
        for name,value in (("assigned",0),("loss",-1),("after",-1),("dp",False)):
            with self.assertRaises(ValueError):
                shift(p,change=lambda r:r["defense"].update({name:value}))
        with self.assertRaises(ValueError):
            shift(p,change=lambda r:r["defense"]["cohesion"].update(d=14))
        with self.assertRaises(ValueError):
            shift(p,change=lambda r:r["defense"]["spent"].update(d=True))

    def test_no_guessing_or_double_orders(self):
        h=start(plan(data()))
        before=h.checkpoint()
        for who,op,args in (("CW","ACCEPT",["d"]),("AX","ACCEPT",["b"]),
                            ("AX","TAKE",["d"]),("AX","ACCEPT",["d",1])):
            with self.assertRaises(ValueError):
                h.submit("x",0,who,op,args)
            self.assertEqual(h.checkpoint(),before)
        accept(h)
        self.assertNotIn("guard",h.observe("CW"))
        self.assertNotIn("donors",h.observe("CW"))
        with self.assertRaises(ValueError):
            h.submit("again",1,"AX","ACCEPT",["d"])

    def test_replay_and_parent(self):
        inputs=data()
        p=plan(inputs)
        h=start(p)
        cp=h.checkpoint()
        with self.assertRaises(ValueError):
            m.release(*inputs,cp,expected=digest(cp))
        cp=accept(h).checkpoint()
        r=m.release(*inputs,cp,expected=digest(cp))
        self.assertEqual(r["handoff"],h.state["handoff"])
        self.assertEqual(h.state,engine.restore(cp,expected=digest(cp)).state)
        changed=deepcopy(inputs)
        changed[3]["record"]["events"][0]["args"]=[]
        with self.assertRaises(ValueError):
            m.release(*changed,cp,expected=digest(cp))
        cp["record"]["events"][0]["args"]=["c"]
        with self.assertRaises(ValueError):
            m._inspect(p,cp,expected=digest(cp))

    def test_no_forged_guard(self):
        p=plan(data())
        h=accept(start(p))
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,33)
        for obj in ("guard","donor","site","prisoners"):
            s=h.state
            s["handoff"][obj].update(steps=False)
            with self.assertRaises(ValueError):
                m.validate(s)
        p["donors"].append("c")
        del p["seal"]
        p["seal"]=digest(p)
        with self.assertRaises(ValueError):
            start(p)
