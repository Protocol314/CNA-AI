"""BW. Fictitious protected points inside ordinary independent battalions."""
from copy import deepcopy
import unittest

from land import engine, exchange
from land.kernel import SIDES, digest
from tests_land.test_rearguard import force
from tests_land.test_operations import send, lead
from tests_land.test_fallback import reload
from tests_land.test_encounter import tables


def case(first="AX",hit=1,required=0,places="d"):
    c = force(places,first,required=required)
    cfg = c["config"]["spec"]
    cfg["combat"]["tables"]["anti"] = tables(hit)["anti"]
    cfg["combat"]["tables"]["close"]["no_defense_retreat"] = 1
    c["weapons"] = {k:dict(anti=2,armor=1) for k in cfg["counters"]}
    return c


def ready(c=None,first="AX",*,seed=0):
    h = engine.Engine(exchange.name,exchange.opening(**(case(first) if c is None else c)),seed)
    lead(h,first)
    send(h,first,"FINISH_MOVES")
    other = SIDES[first == "AX"]
    for k,u in h.state["positions"].items():
        if u["side"] == other and u["at"] == "e":
            send(h,other,"RETIRE",k,["d"])
    send(h,other,"STAY")
    send(h,first,"COMMIT","l","d")
    return h


def assign(h,left=2,right=2,*,reverse=False):
    first = h.state["turn"]["active"]
    both = [(first,"l",left),(SIDES[first=="AX"],"r",right)]
    for side,k,n in both[::-1] if reverse else both:
        send(h,side,"ASSIGN",k,n,10-n)


def accept(h,*,prefer="0",reverse=False):
    for side in SIDES[::-1] if reverse else SIDES:
        choices = [args[0] for op,args in h.candidates(side) if op == "ABSORB"]
        claim = max(choices,key=lambda x:sum(n for k,n in x.items() if k.startswith(prefer)))
        send(h,side,"ABSORB",claim)


class ExchangeTests(unittest.TestCase):
    def test_sealed_assignment_never_exposes_opposite_strength(self):
        h = ready()
        self.assertEqual(h.state["node"],"III.G.3.d")
        before = h.observe("CW")
        send(h,"AX","ASSIGN","l",2,8)
        self.assertEqual(h.candidates("AX"),[])
        now = h.observe("CW")
        self.assertEqual(before | {"version":now["version"]},now)
        self.assertNotIn("l",h.observe("CW")["allocation"]["units"])
        self.assertEqual(h.state,reload(h).state)

    def test_no_duplicate_role_assignments_or_enemy_claims(self):
        h = ready()
        cp = h.checkpoint()
        for args in (("l",3,8),("l",False,9),("r",1,1),("l",0,0)):
            with self.assertRaises(ValueError):
                send(h,"AX","ASSIGN",*args)
        self.assertEqual(h.checkpoint(),cp)
        assign(h)
        with self.assertRaises(ValueError):
            send(h,"AX","ABSORB",{"1r":1})

    def test_one_receipt_for_both_allocations_and_firing_sets(self):
        for first in SIDES:
            for left,right,edge in ((0,0,"NONE"),(2,0,"ACTIVE"),(0,2,"OTHER"),(2,2,"BOTH")):
                h = ready(first=first)
                assign(h,left,right)
                self.assertEqual(h.state["node"],"III.G.3.e")
                self.assertEqual(h.record()["cursor"],2+2*int(left>0)+2*int(right>0))
                accept(h)
                self.assertEqual(h.state["via"],[edge])
                self.assertEqual(h.state["node"],"III.G.3.f")
                expected = [side for side in SIDES if (side == first and left or side != first and right)]
                self.assertEqual(h.state["participated"],expected)

    def test_order_of_sealed_commands_cannot_change_the_dice(self):
        x,y = ready(),ready()
        assign(x)
        assign(y,reverse=True)
        accept(x)
        accept(y,reverse=True)
        self.assertEqual(x.state,y.state)
        self.assertEqual(x.record()["cursor"],y.record()["cursor"])
        self.assertEqual(x.state,reload(x).state)

    def test_armor_hits_before_close_never_debit_twice(self):
        h = ready()
        assign(h)
        accept(h,prefer="1")
        self.assertEqual(h.state["losses"],dict(l=1,r=1))
        self.assertEqual(h.record()["cursor"],6)
        send(h,"AX","ASSAULT","l","d")
        self.assertEqual(h.state["contest"]["differential"]["raw_a"],7)
        self.assertEqual(h.state["contest"]["differential"]["raw_d"],7)
        self.assertEqual(h.candidates("CW"),[["CASUALTIES",[{"r":1}]]])
        send(h,"CW","CASUALTIES",{"r":1})
        s = h.state
        self.assertEqual(s["losses"],dict(l=3,r=2))
        self.assertEqual(s["turn"]["units"]["l"]["spent"],"5")
        self.assertEqual(s["turn"]["units"]["r"]["spent"],"4")
        self.assertEqual(s["stats"]["l"]["ready"][2],3)
        self.assertEqual(s["stats"]["r"]["ready"][2],3)
        self.assertEqual(h.record()["cursor"],10)
        self.assertEqual(s,reload(h).state)

    def test_protected_but_not_exposed_no_damage_draw_still_counts(self):
        h = ready()
        send(h,"AX","ASSIGN","l",2,8)
        send(h,"CW","ASSIGN","r",0,0)
        self.assertEqual(h.record()["cursor"],2)
        accept(h)
        self.assertEqual(h.state["participated"],["AX"])
        send(h,"AX","ASSAULT","l","d")
        self.assertTrue(h.state["contest"]["automatic"])
        self.assertEqual(h.record()["cursor"],2)

    def test_lost_attack_settles_without_close_rolls(self):
        c = case()
        c["config"]["spec"]["terrain"]["zoc_stack"] = 4
        h = ready(c)
        assign(h,9,2)
        accept(h,prefer="1")
        self.assertEqual(h.state["via"],["BOTH","NONE","ACK"])
        self.assertEqual(h.state["node"],"REPEAT")
        self.assertEqual(h.record()["cursor"],6)
        self.assertEqual(h.state["stats"]["l"]["ready"][2],4)
        self.assertEqual(h.state["stats"]["r"]["ready"][2],4)
        self.assertEqual(h.state["turn"]["units"]["r"]["spent"],"4")
        self.assertEqual(h.state,reload(h).state)

    def test_fire_by_both_despite_no_hits(self):
        h = ready(case(hit=0))
        assign(h)
        accept(h)
        self.assertEqual(h.state["participated"],["AX","CW"])
        self.assertEqual(h.state["losses"],dict(l=0,r=0))
        send(h,"AX","ASSAULT","l","d")
        send(h,"CW","CASUALTIES",{"r":2})
        self.assertEqual(h.state["participated"],["AX","CW"])

    def test_mixed_arrival_target_uses_separate_slot(self):
        h = ready(case(places="de"))
        assign(h,2,0)
        self.assertTrue(any(a[0].get("2s",0) for op,a in h.candidates("CW") if op == "ABSORB"))
        accept(h,prefer="2")
        send(h,"AX","ASSAULT","l","d")
        self.assertEqual(h.state["contest"]["differential"]["raw_d"],10)
        self.assertEqual(h.state["losses"]["s"],1)
        self.assertIn(["CASUALTIES",[{"s":3}]],h.candidates("CW"))

    def test_no_initial_armored_target_needs_redirect_not_a_free_hit(self):
        c = case()
        c["weapons"]["r"]["armor"] = 0
        h = ready(c)
        assign(h,2,0)
        self.assertEqual(h.state["reason"],"UNRESOLVED_AK_REDIRECT")
        self.assertEqual(h.state["losses"],dict(l=0,r=0))
        self.assertEqual(h.state,reload(h).state)

    def test_empty_defending_close_due_to_last_hit_is_blocked(self):
        h = ready()
        assign(h,2,9)
        accept(h,prefer="1")
        self.assertEqual(h.state["reason"],"UNRESOLVED_AL_DEFENSE_LOST")
        self.assertEqual(h.state["losses"],dict(l=0,r=0))

    def test_overwhelming_hits_block_whole_invalid_post(self):
        h = ready(case(hit=8))
        assign(h)
        accept(h)
        self.assertEqual(h.state["reason"],"UNRESOLVED_BC_SIZE")
        self.assertEqual(h.state["losses"],dict(l=0,r=0))
        self.assertFalse(h.candidates("AX"))
        self.assertEqual(h.state,reload(h).state)

    def test_incomplete_coverage_and_changed_host_packet(self):
        c = case()
        for patch in ({},{"x":dict(anti=0,armor=0)},{"l":dict(anti=True,armor=1)}):
            bad = deepcopy(c)
            bad["weapons"] = patch
            with self.assertRaises(ValueError):
                exchange.opening(**bad)
        h = ready()
        cp = h.checkpoint()
        cp["start"]["weapons"]["r"]["armor"] += 1
        with self.assertRaises(ValueError):
            engine.restore(cp,expected=digest(cp))


    def test_incomplete_chart_rejected_before_either_assignment(self):
        for bad in (None,{},{"faces":1},{"faces":6,"rows":[]},{"divisor":0},
                    {"rows":[[11,42,[0,0]]]}, {"rows":[[11,66,[False]]]}):
            c = case()
            tables = c["config"]["spec"]["combat"]["tables"]
            tables["anti"] = (tables["anti"] | bad) if bad else bad
            with self.assertRaises(ValueError):
                exchange.opening(**c)

    def test_only_actual_participants_are_marked_by_id(self):
        h = ready(case(places="dd",hit=0))
        assign(h,2,10)
        send(h,"CW","ASSIGN","s",0,10)
        accept(h)
        send(h,"AX","ASSAULT","l","d")
        send(h,"CW","CASUALTIES",{"s":4})
        self.assertEqual(h.state["fought"],["l","r","s"])
        self.assertEqual(h.state["stats"]["r"]["ready"][2],4)
        self.assertEqual(h.state,reload(h).state)

    def test_held_defenders_not_marked_when_attack_is_lost(self):
        c = case(places="dd")
        c["config"]["spec"]["terrain"]["zoc_stack"] = 4
        h = ready(c)
        assign(h,9,2)
        send(h,"CW","ASSIGN","s",0,0)
        accept(h,prefer="1")
        self.assertEqual(h.state["fought"],["l","r"])
        self.assertEqual(h.state["stats"]["s"]["ready"][2],5)
        self.assertEqual(h.state["turn"]["units"]["s"]["spent"],"4")

    def test_arriving_armor_can_be_hit_without_contributing(self):
        c = case(places="e")
        h = ready(c)
        send(h,"AX","ASSIGN","l",1,9)
        self.assertEqual(h.candidates("CW"),[["ABSORB",[{"2r":1}]]])
        accept(h)
        send(h,"AX","ASSAULT","l","d")
        self.assertEqual(h.record()["cursor"],4)
        send(h,"CW","ROUTES",{"r":["e"]})
        send(h,"CW","CASUALTIES",{})
        self.assertEqual(h.state["losses"]["r"],1)
        self.assertEqual(h.state["stats"]["r"]["ready"][2],5)
        self.assertEqual(h.state,reload(h).state)


    def test_reply_alone_destroys_last_attacker_no_inferred_charges(self):
        c = case()
        c["config"]["spec"]["terrain"]["zoc_stack"] = 4
        h = ready(c)
        send(h,"AX","ASSIGN","l",0,1)
        send(h,"CW","ASSIGN","r",2,8)
        accept(h)
        self.assertEqual(h.state["reason"],"UNRESOLVED_BW_REPLY_COST")
        self.assertEqual(h.state["losses"],dict(l=0,r=0))
        self.assertTrue(all(v["spent"] == "0" for v in h.state["turn"]["units"].values()))
        self.assertEqual(h.state,reload(h).state)

    def test_anti_markers_remain_at_original_sites(self):
        h = ready(case(required=1))
        assign(h)
        accept(h)
        send(h,"AX","ASSAULT","l","d")
        send(h,"CW","ROUTES",{"r":["e"]})
        send(h,"CW","CASUALTIES",{"r":1})
        self.assertEqual(h.state["positions"]["r"]["at"],"e")
        self.assertEqual(h.state["exchanges"][-1]["markers"],{"l":["c",1],"r":["d",1]})
