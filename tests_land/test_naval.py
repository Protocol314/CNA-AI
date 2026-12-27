"""CY. Synthetic naval calendar, scripted exposure and sealed planning."""
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import unittest

from land import engine,fleet,naval as m
from land.kernel import digest


def ship(due=1,gun=5,aa=9,heavy=True):
    return dict(due=due,gun=gun,aa=aa,heavy=heavy)


def scene(end=6,**edits):
    rates = dict(away_limit=2,range=40,sea_limit=2,recovery=2,barrage_wait=2,
                 repair_period=3,far_divisor=2)
    roster = dict(a=ship(),b=ship(gun=3,aa=7,heavy=False),c=ship(3))
    sea = dict(bay=dict(coastal=True,distance=16,adjacent=["hill"]),
               far=dict(coastal=True,distance=41,adjacent=[]))
    return dict(proof=digest("audit"),roster=roster,rules=rates,sea=sea,hits=[],
                remote=[[1,["a","b"]]],raid=[2,1,1,0],delay=[1,2],first=1,
                timing="FOLLOWING",campaign=True,end=end)|edits


def act(h,op,*args):
    side = "AX" if op in ("WAIT","SEAL","HIT") else "CW"
    h.submit("p"+str(h.version),h.version,side,op,list(args))


def start(v=None,seed=2,remote=()):
    v = v or scene()
    h = engine.Engine(m.name,m.opening(v,expected=digest(v)),seed)
    if remote is not None:
        act(h,"BASE",list(remote))
    return h


def turn(h,send=False):
    act(h,"SEAL" if send else "WAIT")
    act(h,"RECALL")
    act(h,"END_FLEET")


def ready(seed=2,**kw):
    h = start(scene(**kw),seed)
    turn(h,True)
    turn(h)
    act(h,"WAIT")
    act(h,"RECALL")
    return h


def exhaust(h):
    while h.state["phase"]=="LOSS":
        act(h,"HIT",h.candidates("AX")[0][1][0])


class NavalTests(unittest.TestCase):
    def test_basing_preflight_uses_shared_limit_before_enumerating(self):
        ids = ["h"+str(i) for i in range(13)]
        for groups in ([[len(ids),ids]],[[1,[k]] for k in ids]):
            v = scene(roster={k:ship() for k in ids},remote=groups)
            for limit,size in ((1,14),(2,92)):
                v["rules"]["away_limit"] = limit
                h = start(v,remote=None)
                self.assertEqual(len(h.candidates("CW")),size)
                act(h,"BASE",[])
            v["rules"]["away_limit"] = len(ids)
            with self.assertRaisesRegex(ValueError,"UNRESOLVED_CY_BASES"):
                start(v)

    def test_oversize_choice_must_prevent_opening(self):
        ids = [chr(0x1f341)*95+str(i) for i in range(8)]
        v = scene(roster={k:ship() for k in ids},remote=[[len(ids),ids]])
        v["rules"]["away_limit"] = len(ids)
        with self.assertRaisesRegex(ValueError,"ORDER_SIZE"):
            start(v)
        v["rules"]["away_limit"] = 1
        self.assertEqual(len(start(v,remote=None).candidates("CW")),9)

    def test_ship_position_and_damage_need_a_record(self):
        h = start(remote=["a"])
        for n in range(4):
            s = h.state
            if n==0:
                s["remote"] = []
            elif n==1:
                s["board"]["ships"]["a"]["at"] = "HOME"
            elif n==2:
                s["board"]["ships"]["a"]["gun"] -= 1
            else:
                s["board"]["losses"].append(dict(ship="missing",stage=1,loss=1,kind="air"))
            with self.assertRaises(ValueError):
                m.validate(s)

    def test_remote_deployments(self):
        h = start(remote=None)
        self.assertEqual(h.candidates("CW"),[["BASE",[[]]],["BASE",[["a"]]],["BASE",[["b"]]]])
        with self.assertRaises(ValueError):
            act(h,"BASE",["a","b"])
        act(h,"BASE",["b"])
        self.assertEqual(h.state["board"]["ships"]["b"]["at"],"AWAY")
        self.assertEqual(h.candidates("CW"),[])

    def test_reinforcement_before_assignment_and_once(self):
        h = start()
        turn(h)
        self.assertNotIn("c",h.state["board"]["ships"])
        turn(h)
        self.assertEqual(h.state["board"]["ships"]["c"]["at"],"HOME")
        act(h,"WAIT")
        act(h,"ASSIGN","c","bay")
        act(h,"RECALL")
        self.assertIn(["BARRAGE",["c","hill"]],h.candidates("CW"))
        act(h,"END_FLEET")
        self.assertEqual(h.state["board"]["ships"]["c"]["sea"],1)

    def test_no_planning_before_month_after_window_or_in_scenario(self):
        for v in (scene(first=2),scene(campaign=False),scene(end=2)):
            h = start(v)
            self.assertEqual(h.candidates("AX"),[["WAIT",[]]])
            with self.assertRaises(ValueError):
                act(h,"SEAL")
        h = start(scene(first=2))
        turn(h)
        self.assertIn(["SEAL",[]],h.candidates("AX"))

    def test_recall_returns_and_preserves_away(self):
        h = start(remote=["a"])
        act(h,"WAIT")
        act(h,"ASSIGN","b","bay")
        act(h,"RECALL")
        act(h,"END_FLEET")
        turn(h)
        self.assertEqual(h.state["board"]["ships"]["a"]["at"],"AWAY")
        self.assertEqual(h.state["board"]["ships"]["b"]["at"],"HOME")
        self.assertEqual(h.state["board"]["ships"]["b"]["debt"],1)

    def test_deadline_is_private_and_binds_once(self):
        h,g = start(),start()
        for step in (("SEAL","WAIT"),("RECALL",)*2,("END_FLEET",)*2,("WAIT",)*2,
                     ("RECALL",)*2,("END_FLEET",)*2,("WAIT",)*2):
            act(h,step[0])
            act(g,step[1])
            self.assertEqual(h.observe("CW"),g.observe("CW"))
            self.assertEqual(h.candidates("CW"),g.candidates("CW"))
        self.assertEqual(h.observe("AX")["order"],[1,3])
        self.assertEqual(h.record()["cursor"],0)
        act(h,"RECALL")
        self.assertIsNotNone(h.observe("CW")["strike"])
        exhaust(h)
        act(h,"END_FLEET")
        self.assertEqual(h.candidates("AX"),[["WAIT",[]]])

    def test_disputed_date_stops_after_assignment_without_dice(self):
        h = start(scene(timing="COMMON"))
        turn(h,True)
        act(h,"WAIT")
        act(h,"ASSIGN","a","bay")
        act(h,"RECALL")
        self.assertEqual(h.state["phase"],"UNRESOLVED")
        self.assertEqual(h.state["board"]["ships"]["a"]["at"],"bay")
        self.assertEqual(h.record()["cursor"],0)
        self.assertFalse(h.candidates("CW") or h.candidates("AX"))
        self.assertFalse(h.disposition().strict)

    def test_interval_variant_reaches_earlier_date(self):
        h = start(scene(timing="INTERVAL"))
        turn(h,True)
        act(h,"WAIT")
        act(h,"RECALL")
        self.assertEqual(h.state["strike"]["os"],2)
        self.assertTrue(h.record()["cursor"])

    def test_only_after_assignment_and_only_live_at_home(self):
        h = start(scene(raid=[2]*4),remote=["a"])
        turn(h,True)
        turn(h)
        act(h,"WAIT")
        act(h,"ASSIGN","c","bay")
        self.assertEqual(h.record()["cursor"],0)
        act(h,"RECALL")
        self.assertEqual(h.candidates("AX"),[["HIT",["b"]]])
        before = h.record()
        with self.assertRaises(ValueError):
            act(h,"HIT","a")
        self.assertEqual(h.record(),before)

    def test_no_unit_in_home_does_not_retarget(self):
        h = start(scene(roster={"a":ship(),"b":ship()},raid=[2]*4),remote=["a"])
        turn(h,True)
        turn(h)
        act(h,"WAIT")
        act(h,"ASSIGN","b","bay")
        act(h,"RECALL")
        raid = h.state["strike"]
        self.assertEqual(raid["wasted"],sum(raid["dice"][1:]))
        self.assertEqual(h.state["phase"],"BARRAGE")
        self.assertEqual(h.candidates("AX"),[])

    def test_no_effect_and_trigger_dependent_consumption(self):
        seen = set()
        for face in range(4):
            seed = next(n for n in range(256) if sha256(f"land/v1/{n}/0".encode()).digest()[0]%4==face)
            h = ready(seed)
            r = h.state["strike"]
            die = r["dice"][0]
            self.assertEqual(die,face+1)
            seen.add(die)
            self.assertEqual(len(r["dice"]),1+scene()["raid"][die-1])
            self.assertEqual(len(r["dice"]),sum(x["accepted"] for x in h.record()["events"][-1]["draws"]))
            self.assertEqual(r["left"],sum(r["dice"][1:]))
            self.assertEqual(h.state["phase"]=="LOSS",die!=4)
        self.assertEqual(seen,{1,2,3,4})

    def test_all_individual_assignments_trigger_immediately(self):
        h = start(scene(timing="INTERVAL",raid=[1]*4))
        turn(h,True)
        act(h,"WAIT")
        act(h,"ASSIGN","a","bay")
        act(h,"ASSIGN","b","HOME")
        self.assertEqual(h.state["phase"],"LOSS")
        self.assertEqual(h.candidates("AX"),[["HIT",["b"]]])
        self.assertEqual(h.candidates("CW"),[])

    def test_multiple_hits_lock_sinking_and_aa_ratio(self):
        h = ready(raid=[4]*4)
        act(h,"HIT","b")
        self.assertEqual(fleet.aa(h.state["board"]["ships"]["b"]),Fraction(14,3))
        act(h,"HIT","b")
        self.assertTrue(h.state["board"]["ships"]["b"]["locked"])
        act(h,"HIT","b")
        self.assertNotIn(["HIT",["b"]],h.candidates("AX"))
        self.assertEqual(h.state["board"]["ships"]["b"]["gun"],0)
        self.assertIn(["HIT",["a"]],h.candidates("AX"))
        exhaust(h)
        act(h,"END_FLEET")
        turn(h)
        self.assertEqual(h.state["board"]["ships"]["b"]["gun"],0)

    def test_partial_damage_repairs_on_consecutive_stay(self):
        h = ready(end=7,raid=[1]*4)
        act(h,"HIT","a")
        while h.state["phase"]=="LOSS":
            act(h,"HIT","c")
        act(h,"END_FLEET")
        for _ in range(2):
            turn(h)
        self.assertEqual(h.state["board"]["ships"]["a"]["gun"],4)
        turn(h)
        self.assertEqual(h.state["board"]["ships"]["a"]["gun"],5)

    def test_bombardment_recovery_and_reduced_strength(self):
        hit = dict(stage=1,kind="coast",at="bay",ship="a",damage=2)
        h = start(scene(hits=[hit]))
        act(h,"WAIT")
        act(h,"ASSIGN","a","bay")
        act(h,"RECALL")
        act(h,"BARRAGE","a","hill")
        self.assertEqual(h.state["board"]["shots"][0]["strength"],"3/2")
        self.assertEqual(h.candidates("CW"),[["END_FLEET",[]]])
        act(h,"END_FLEET")
        for _ in range(2):
            act(h,"WAIT")
            self.assertNotIn(["ASSIGN",["a","bay"]],h.candidates("CW"))
            act(h,"RECALL")
            act(h,"END_FLEET")
        act(h,"WAIT")
        self.assertIn(["ASSIGN",["a","bay"]],h.candidates("CW"))

    def test_replay_mid_assignment_and_target_priority(self):
        h = ready(raid=[3]*4)
        act(h,"HIT","a")
        cp = h.checkpoint()
        g = engine.restore(cp,expected=digest(cp))
        for game in (g,h):
            exhaust(game)
            act(game,"END_FLEET")
        self.assertEqual(g.record(),h.record())
        forged = deepcopy(cp)
        forged["record"]["events"][-1]["args"] = ["b"]
        with self.assertRaises(ValueError):
            engine.restore(forged,expected=digest(forged))
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,1)

    def test_destroyed_force_still_receives_later_arrivals(self):
        hits = [dict(stage=1,kind="air",at="HOME",ship=k,damage=9) for k in ("a","b")]
        h = start(scene(hits=hits))
        turn(h)
        turn(h)
        self.assertEqual(fleet._survivors(h.state["board"]),{"c"})
        self.assertEqual(len(h.state["board"]["losses"]),2)

    def test_terminal_and_private_commands(self):
        h = start(scene(end=1))
        turn(h)
        self.assertEqual(h.state["phase"],"DONE")
        self.assertFalse(h.candidates("CW") or h.candidates("AX"))
        self.assertNotIn("ships",h.observe("AX"))
        self.assertNotIn("order",h.observe("CW"))

    def test_wrong_parent_and_untrusted_setup(self):
        v = scene()
        with self.assertRaises(ValueError):
            m.opening(v,expected=digest("elsewhere"))
        for patch in (dict(timing="GUESS"),dict(end=334),dict(raid=[-1,0]),
                      dict(delay=[2,1]),dict(remote=[[1,["b"]],[1,["b"]]]),
                      dict(remote=[[1,["c"]]]),dict(first=True),dict(campaign=0),
                      dict(roster={}),dict(roster={"a":ship(2)})):
            with self.assertRaises(ValueError):
                start(v|patch)

    def test_forbidden_duplicate_raid_and_hit_before_arrival(self):
        hit = dict(stage=1,kind="air",at="HOME",ship="c",damage=1)
        for x in (hit,hit|dict(kind="chariot",ship="a"),hit|dict(at="far",stage=0),
                  hit|dict(ship="missing"),hit|dict(at="unknown",stage=4)):
            with self.assertRaises(ValueError):
                start(scene(hits=[x]))

    def test_release_constraints_and_forged_history(self):
        h = ready(raid=[2]*4)
        act(h,"HIT","c")
        for change in ({"left":0},{"dice":[1]},{"assigned":{}},{"os":1}):
            s = h.state
            s["strike"].update(change)
            with self.assertRaises(ValueError):
                m.validate(s)
