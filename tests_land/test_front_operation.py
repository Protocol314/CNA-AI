"""FG. Synthetic single-writer contact, hidden assignment and replay through both sites."""
from copy import deepcopy
import unittest

from land import engine,front_operation as m
from land.kernel import digest
from tests_land import test_front_approach as fa,test_front_commitment as fb
from tests_land import test_front_losses as fd,test_front_guards as fe,test_front_sequence as ff


def source(capture=True,chart=True,stop=False,retreat=False):
    v,_=fd.ticket((1,4),capture=capture,retreat=retreat)
    b=v["book"]
    b["rules"].update(forced_row=-7,surrender_row=-4 if stop else -6)
    if chart:
        b["chart"]["-4"]=[[66,-2]]
    for row in b["close"]["columns"]:
        row["engage"]=[] if capture else list(range(2,13))
    b["certificate"]["table"]=digest(b["close"])
    base=v["commitment"]
    del base["contact"]
    return dict(base=base,book=b,escort=fe.terms())


def plan(v):
    return m.bind(v,expected=digest(v))


def start(v,seed=9):
    p=plan(v)
    return engine.Engine(m.name,m.opening(p,seed,expected=p["seal"]),seed)


def staged(v,single=False,way="",seed=9):
    h=start(v,seed)
    fa.reach(h,"B1111" if single else "B1011",way)
    for op in ("BACK","NO_FIRE","STAND"):
        fa.send(h,"AX",op)
    return h


def locked(v,parts=(1,4),way="",first="CW",seed=9):
    h=staged(v,len(parts)==1,way,seed)
    fb.lock(h,list(parts),first)
    return h


def finish(h,reverse=False):
    for i in range(6):
        who="CW" if h.candidates("CW") else "AX"
        orders=h.candidates(who)
        if not orders:
            break
        op,args=orders[-1 if reverse else 0]
        fa.send(h,who,op,*args)
    return h


class Operation(unittest.TestCase):
    def test_destination_is_an_order(self):
        h=start(source())
        self.assertEqual(h.candidates("AX"),[["PASS",[]]])
        fa.send(h,"AX","PASS")
        self.assertEqual(h.candidates("CW"),[["STEP",["B1011",""]],["STEP",["B1111",""]],
                                            ["STEP",["B1111","track"]]])
        fa.send(h,"CW","STEP","B1011","")
        with self.assertRaises(ValueError):
            fa.send(h,"AX","BACK")
        self.assertFalse(h.record()["cursor"])
        self.assertEqual(h.candidates("AX"),[["DECLINE",[]]])
        fa.send(h,"AX","DECLINE")
        fa.send(h,"CW","CLOSE")
        self.assertEqual(h.candidates("AX"),[["BACK",[]]])
        self.assertEqual(h.observe("CW")["targets"],["B1012","B1112"])

    def test_no_preloaded_contact(self):
        v=source()
        v["base"]["contact"]={}
        with self.assertRaisesRegex(ValueError,"FG_SOURCE"):
            plan(v)

    def test_plan_cannot_drop_paths_or_change_the_arrival(self):
        p=plan(source())
        for key in ("track","arrival"):
            t=deepcopy(p)
            ways=t["legs"]["B1111"]
            if key=="track":
                del ways[key]
            else:
                ways[""]=ways["track"]
            del t["seal"]
            t["seal"]=digest(t)
            with self.assertRaises(ValueError):
                m.opening(t,9,expected=t["seal"])

    def test_hide_own_share_from_defender(self):
        h=staged(source())
        x=h.observe("AX")
        fa.send(h,"CW","PARTS",4,4)
        self.assertEqual(h.observe("AX"),x|dict(version=h.version))
        self.assertFalse(h.candidates("CW"))
        self.assertFalse(h.record()["cursor"])
        fa.send(h,"AX","DEFEND")
        self.assertNotIn("parts",h.observe("AX"))
        self.assertEqual(h.candidates("CW"),[["FIGHT",[at]] for at in ("B1012","B1112")])

    def test_shortfall_consumes_nothing(self):
        v=source()
        v["base"]["threshold"]=-4
        v["book"]["cost"].update(threshold=-4,probe_worse_than=-3)
        h=locked(v,(1,1))
        cp=h.checkpoint()
        r=m.release(v,cp,expected=digest(cp))
        self.assertEqual(r["phase"],"SHORTFALL")
        self.assertIsNone(r["ledger"])
        self.assertFalse(h.candidates("CW") or h.candidates("AX") or h.record()["cursor"])

    def test_one_clock_matches_individual_replays(self):
        inputs=ff.chain()
        old=ff.finish(ff.start(inputs))
        h=finish(locked(source()))
        self.assertEqual(h.state["phase"],"COMPLETE")
        a=h.state["combats"]
        self.assertEqual(a[1]["report"],old.state["report"])
        self.assertEqual(a[1]["settlement"],old.state["settlement"])
        self.assertEqual(h.state["ledger"]["attack"],ff.m._ledger(old.state)["attack"])
        self.assertEqual(h.version,15)
        self.assertEqual(h.record()["cursor"],old.record()["cursor"])
        events=h.record()["events"]
        before=[e for cp in [*inputs[2:4],inputs[5],old.checkpoint()] for e in cp["record"]["events"]]
        self.assertEqual([e["draws"] for e in events],[[]]*9+[e["draws"] for e in before])
        self.assertFalse(h.disposition().strict)

    def test_transfer_must_precede_second_target(self):
        h=locked(source(),first="AX")
        fa.send(h,"CW","FIGHT","B1112")
        op,args=h.candidates("AX")[0]
        fa.send(h,"AX",op,*args)
        before=h.checkpoint()
        with self.assertRaises(ValueError):
            fa.send(h,"CW","FIGHT","B1012")
        self.assertEqual(h.checkpoint(),before)
        fa.send(h,"AX","ACCEPT","d")
        self.assertEqual(h.candidates("CW"),[["FIGHT",["B1012"]]])
        finish(h)
        self.assertEqual(h.state["combats"][1]["report"]["attack"]["price"],0)
        self.assertEqual(h.state["ledger"]["attack"]["spent"],"16")
        self.assertEqual(len({f["handoff"]["guard"]["id"] for f in h.state["combats"]}),2)

    def test_single_site_and_halted_cost_carry(self):
        v=source()
        states=[finish(locked(v,(4,),way)).state for way in ("","track")]
        for s in states:
            self.assertEqual(s["phase"],"COMPLETE")
            self.assertEqual(list(s["ledger"]["sites"]),["B1112"])
            self.assertEqual(s["ledger"]["attack"]["held"],4)
            self.assertEqual(len(s["combats"]),1)
        self.assertNotEqual(*[s["ledger"]["attack"]["spent"] for s in states])

    def test_no_capture_does_not_consume_a_capture_roll(self):
        h=finish(locked(source(False)))
        self.assertEqual(h.state["phase"],"COMPLETE")
        self.assertEqual(h.version,13)
        self.assertEqual([e["action"] for e in h.record()["events"] if e["draws"]],["FIGHT","FIGHT"])
        self.assertFalse(h.state["ledger"]["attack"]["captives"])

    def test_guard_and_collapse_hold(self):
        for stop in (False,True):
            v=source(stop=stop)
            if not stop:
                v["escort"]["timing"]="COMMON"
            h=finish(locked(v))
            self.assertEqual(h.state["phase"],"BLOCKED")
            self.assertIsNone(h.state["ledger"])
            self.assertEqual(h.state["remaining"],["B1112"])
            self.assertEqual(h.state["reason"],"UNRESOLVED_FG_COHESION" if stop else
                             "UNRESOLVED_FE_ESCORT")
            self.assertEqual(bool(h.state["combats"][0]["handoff"]),stop)

    def test_unknown_morale_and_out_of_scope_result(self):
        for v,reason,n in ((source(chart=False),"UNRESOLVED_MORALE_ROW",2),
                           (source(retreat=True),"UNRESOLVED_FD_SCOPE",1)):
            h=finish(locked(v))
            self.assertEqual(h.state["phase"],"BLOCKED")
            self.assertEqual(h.state["reason"],reason)
            self.assertEqual(len(h.state["combats"]),n)
            self.assertFalse(h.candidates("AX") or h.candidates("CW"))
            cp=h.checkpoint()
            self.assertIsNone(m.release(v,cp,expected=digest(cp))["ledger"])

    def test_required_casualty_fields_and_morale_scope(self):
        for key in ("dp","dp_percent","prisoners","min_morale"):
            v=source()
            b=v["book"]
            if key=="min_morale":
                b["rules"][key]=0
            elif key=="prisoners":
                b["close"][key]=[0]*6
            else:
                del b["close"][key]
            b["certificate"]["table"]=digest(b["close"])
            with self.subTest(key=key),self.assertRaises(ValueError):
                plan(v)

    def test_missing_size_is_limited_to_the_current_combat(self):
        v=source()
        t=v["book"]["close"]
        t["sizes"].remove(["brigade","company",3])
        v["book"]["certificate"]["table"]=digest(t)
        for reverse in (False,True):
            h=finish(locked(v),reverse=reverse)
            self.assertEqual(h.state["phase"],"BLOCKED")
            self.assertEqual(h.state["reason"],"UNRESOLVED_SIZE_EQUIVALENCE")
            self.assertEqual(len(h.state["combats"]),int(reverse))
            self.assertEqual(bool(h.record()["cursor"]),reverse)
        h=finish(locked(v,(4,4)))
        self.assertEqual(h.state["phase"],"COMPLETE")

    def test_combined_probe_single_cost(self):
        for parts in ((1,1),(2,1),(1,2)):
            for reverse in (False,True):
                h=finish(locked(source(),parts),reverse)
                self.assertEqual(h.state["phase"],"COMPLETE")
                self.assertEqual(h.state["ledger"]["attack"]["spent"],"13")
                self.assertEqual([f["report"]["attack"]["price"] for f in h.state["combats"]],[3,0])
                self.assertTrue(all(f["report"]["attack"]["probe"] for f in h.state["combats"]))

    def test_untaken_route_remains_bound(self):
        s=locked(source()).state
        del s["plan"]["legs"]["B1111"]
        with self.assertRaises(ValueError):
            m.validate(s)

    def test_partial_restore_every_window(self):
        v=source()
        h=locked(v)
        while h.candidates("AX") or h.candidates("CW"):
            c=h.checkpoint()
            with self.assertRaisesRegex(ValueError,"FG_INCOMPLETE"):
                m._inspect(c["start"]["plan"],c,expected=digest(c))
            h=engine.restore(c,expected=digest(c))
            side="CW" if h.candidates("CW") else "AX"
            op,args=h.candidates(side)[0]
            fa.send(h,side,op,*args)
        cp=h.checkpoint()
        out=m.release(v,cp,expected=digest(cp))
        self.assertEqual(out["phase"],"COMPLETE")
        self.assertFalse(out["activated"])
        self.assertEqual(out["ledger"],h.state["ledger"])

    def test_no_restart_or_rebind(self):
        v=source()
        h=finish(locked(v,(3,4)))
        c=h.checkpoint()
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,9)
        with self.assertRaises(ValueError):
            engine.Engine(m.name,c["start"],10)
        v["escort"]["capacity"]+=1
        with self.assertRaisesRegex(ValueError,"FG_REBIND"):
            m.release(v,c,expected=digest(c))
        c["record"]["events"][10]["draws"][0]["index"]=0
        with self.assertRaises(ValueError):
            engine.restore(c,expected=digest(c))

    def test_stale_duplicate_and_edited_state(self):
        h=locked(source())
        snap=h.checkpoint()
        with self.assertRaises(ValueError):
            h.submit("old",1,"CW","FIGHT",["B1012"])
        with self.assertRaises(ValueError):
            h.submit("a1",h.version,"CW","FIGHT",["B1012"])
        self.assertEqual(h.checkpoint(),snap)
        for key in ("phase","walk","parts","history","remaining","ledger"):
            s=h.state
            s[key]=[]
            with self.assertRaises(ValueError):
                m.validate(s)
