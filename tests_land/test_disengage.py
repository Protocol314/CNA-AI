"""BU. Fictitious limits and clear lanes, with two independently acting sides."""
from copy import deepcopy
import unittest

from land import disengage, engine
from land.kernel import digest
from tests_land.test_fallback import front, reload
from tests_land.test_operations import lead, prepare, send, walk


def setup(*,first="AX",case=None,cap=6,reach=3,attack=False):
    spec = front() if case is None else case
    h = engine.Engine(disengage.name,disengage.opening(**spec,cap=cap,reach=reach,radius=2),0)
    lead(h,first)
    if attack:
        send(h,first,"ATTACK",*(["l","r"] if first == "AX" else ["r","l"]))
    else:
        send(h,first,"FINISH_MOVES")
    return h


def quiet(ax="a",cw="d"):
    c = prepare(ax=ax,cw=cw)
    c["spec"]["terrain"]["zoc_stack"] = 1
    return dict(config=c,sinks={})


def retire(h,*steps,who="CW",key="r"):
    send(h,who,"RETIRE",key,list(steps))


class DisengageTests(unittest.TestCase):
    def test_independent_defense_window_and_receipt(self):
        h = setup(attack=True)
        self.assertEqual(h.state["node"],"III.G.3.c")
        self.assertEqual(h.candidates("AX"),[])
        self.assertIn(["STAY",[]],h.candidates("CW"))
        self.assertIn(["RETIRE",["r",["e","f","g"]]],h.candidates("CW"))
        self.assertNotIn("intent",h.observe("CW"))
        self.assertEqual(h.state,reload(h).state)

    def test_empty_target_no_combat_charge_or_automatic_recovery(self):
        h = setup(attack=True)
        before = h.state
        retire(h,"e")
        send(h,"CW","STAY")
        s = h.state
        self.assertEqual(s["node"],"REPEAT")
        self.assertEqual(s["via"],["RETREAT","ACK","NONE","NONE","ACK"])
        self.assertEqual(s["stats"],before["stats"])
        self.assertEqual(s["turn"]["units"]["l"],before["turn"]["units"]["l"])
        self.assertEqual(s["turn"]["units"]["r"]["spent"],"3")
        self.assertEqual(s["vacated"],["d"])
        self.assertEqual(s["pending"],[])
        self.assertEqual(h.record()["cursor"],2)
        self.assertEqual(h.state,reload(h).state)

    def test_declared_attack_after_no_withdrawal_reaches_bt(self):
        h = setup(attack=True)
        send(h,"CW","STAY")
        self.assertEqual(h.state["via"],["PASS","ACK","NONE"])
        send(h,"AX","ASSAULT","l","r")
        self.assertEqual(h.observe("CW")["required"],1)
        send(h,"CW","FALL_BACK",["e"])
        self.assertEqual(h.state["losses"],dict(l=2,r=2))
        self.assertEqual(h.state,reload(h).state)

    def test_zone_fee_once_and_mandatory_target_removed(self):
        c = quiet("c","d")
        c["config"]["spec"]["terrain"]["zoc_stack"] = 0
        h = setup(case=c)
        retire(h,"e","f")
        send(h,"CW","STAY")
        self.assertEqual(h.state["turn"]["units"]["r"]["spent"],"8")
        self.assertEqual(h.state["node"],"REPEAT")
        same = setup(case=c)
        send(same,"CW","STAY")
        self.assertEqual(same.state["pending"],["l","r"])

    def test_one_path_per_defender_and_no_actor_swap(self):
        h = setup()
        retire(h,"e")
        cp = h.checkpoint()
        self.assertEqual(h.candidates("CW"),[["STAY",[]]])
        for actor,op,args in (("AX","STAY",[]),("CW","RETIRE",["r",["f"]]),
                              ("AX","MARCH",["l",walk("b")])):
            with self.assertRaises(ValueError):
                send(h,actor,op,*args)
        self.assertEqual(cp,h.checkpoint())

    def test_nonadjacent_budget_and_minimum_single_step(self):
        for cap,allowed in ((1,1),(5,1),(6,2),(8,2),(9,3)):
            h = setup(case=quiet(),cap=cap)
            options = h.candidates("CW")
            self.assertIn(["RETIRE",["r",["e"]]],options)
            self.assertEqual(max(len(a[1]) for op,a in options if op == "RETIRE"),allowed)

    def test_stops_at_enemy_control_and_never_revisits(self):
        c = quiet("c","e")
        c["config"]["spec"]["terrain"]["zoc_stack"] = 0
        h = setup(case=c)
        self.assertIn(["RETIRE",["r",["d"]]],h.candidates("CW"))
        for path in (["d","c"],["f","e"],["f","g","f"],["d","e"],["g"],[]):
            with self.assertRaises(ValueError):
                retire(h,*path)
        retire(h,"d")
        send(h,"CW","STAY")
        self.assertEqual(h.state["reason"],"UNRESOLVED_BU_ARRIVAL")
        self.assertFalse(h.candidates("AX"))

    def test_nonactive_movement_can_exceed_cpa_without_resetting_the_os(self):
        c = front()
        c["config"]["spec"]["counters"]["r"]["cpa"] = 4
        h = setup(case=c)
        retire(h,"e","f")
        row = h.state["turn"]["units"]["r"]
        self.assertEqual([row["spent"],row["cohesion"]],["6",-4])
        for who,op in (("CW","STAY"),("AX","END"),("AX","HANDOFF"),("CW","START")):
            send(h,who,op)
        self.assertEqual(h.state["turn"]["units"]["r"],row)

    def test_cp_collapse_never_offered_as_ordinary_movement(self):
        c = front()
        c["config"]["spec"]["counters"]["r"]["cpa"] = 4
        h = setup(case=c)
        self.assertNotIn(["RETIRE",["r",["e","f","g"]]],h.candidates("CW"))

    def test_later_side_has_own_window_and_closes_both_together(self):
        h = setup(attack=True)
        retire(h,"e")
        send(h,"CW","STAY")
        send(h,"AX","END")
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        send(h,"CW","FINISH_MOVES")
        retire(h,"b",who="AX",key="l")
        send(h,"AX","STAY")
        send(h,"CW","END")
        send(h,"CW","HANDOFF")
        self.assertEqual(h.state["status"],"OS_COMPLETE")
        self.assertEqual(len(h.state["retirements"]),2)
        self.assertEqual(h.state,reload(h).state)

    def test_first_automatic_claim_on_retirement_cannot_be_skipped(self):
        c = front()
        v = c["config"]["spec"]["outcome"]["config"]
        v["rules"]["first"] = 1
        n = v["network"]
        n["truck"] = [e for e in n["truck"] if e[0] != "b"]
        h = setup(first="CW",case=c)
        with self.assertRaises(ValueError):
            retire(h,"b","a",who="AX",key="l")
        retire(h,"b",who="AX",key="l")
        self.assertEqual(h.state["terminal"]["winner"],"CW")
        self.assertFalse(any(h.candidates("CW")))

    def test_earlier_engagement_breaks_on_first_step_only(self):
        c = front(0)
        close = c["config"]["spec"]["combat"]["tables"]["close"]
        for row in close["columns"]:
            row["engage"] = list(range(2,13))
        h = setup(case=c,attack=True)
        for who,op,args in (("CW","STAY",[]),("AX","ASSAULT",["l","r"]),("AX","LOCK",[]),
                            ("AX","AGAIN",[]),("AX","FINISH_MOVES",[])):
            send(h,who,op,*args)
        self.assertEqual(h.state["engaged"],["l","r"])
        retire(h,"e","f")
        self.assertEqual(h.state["engaged"],[])
        self.assertEqual(h.state["turn"]["units"]["r"]["spent"],"14")

    def test_replay_only_and_host_controls(self):
        c = front()
        for cap,reach in ((False,3),(-1,2),(1,4),(1,0),(1,True)):
            with self.assertRaises(ValueError):
                disengage.opening(**c,cap=cap,reach=reach,radius=2)
        h = setup(case=deepcopy(c))
        with self.assertRaises(ValueError):
            engine.Engine(disengage.name,h.state,0)
        cp = h.checkpoint()
        cp["start"]["retreat_rules"]["cap"] += 1
        with self.assertRaises(ValueError):
            engine.restore(cp,expected=digest(cp))


    def test_paid_entry_on_next_leg_after_voluntary_retirement(self):
        h = setup(attack=True)
        retire(h,"e","f","g")
        send(h,"CW","STAY")
        self.assertEqual(h.state["fought"],[])
        self.assertEqual(h.state["participated"],[])
        send(h,"AX","AGAIN")
        send(h,"AX","MARCH","l",walk("d"))
        self.assertEqual(h.state["vacated"],[])
        self.assertEqual(h.state["turn"]["units"]["l"]["spent"],"3")
        self.assertEqual(h.state,reload(h).state)

    def test_radius_measured_before_opponent_moves(self):
        h = setup(case=quiet("a","d"))
        retire(h,"c")
        send(h,"CW","STAY")
        self.assertNotIn(["AGAIN",[]],h.candidates("AX"))


    def test_non_engaged_contact_still_pays_one_break_fee(self):
        for required in (0,1):
            h = setup(attack=True,case=front(required))
            send(h,"CW","STAY")
            send(h,"AX","ASSAULT","l","r")
            if required:
                send(h,"CW","FALL_BACK",[])
            for op in ("LOCK","AGAIN","FINISH_MOVES"):
                send(h,"AX",op)
            retire(h,"e","f")
            self.assertEqual(h.state["retirements"][-1]["cp"],["5","3"])
            self.assertEqual(h.state["contact"],[])

    def test_leave_contact_by_ordinary_movement_clears_both_sides(self):
        h = setup(attack=True,case=front(0))
        send(h,"CW","STAY")
        send(h,"AX","ASSAULT","l","r")
        for op in ("LOCK","AGAIN"):
            send(h,"AX",op)
        send(h,"AX","MARCH","l",walk("b"))
        self.assertEqual(h.state["contact"],[])
        self.assertEqual(h.state["turn"]["units"]["l"]["spent"],"10")
        send(h,"AX","FINISH_MOVES")
        retire(h,"e")
        self.assertEqual(h.state["retirements"][-1]["cp"],["3"])

    def test_shared_expenditure_separate_voluntary_allowance(self):
        c = front()
        spec = c["config"]["spec"]
        spec["terrain"].update(nonmotor_max=7,voluntary_factor="4/3")
        spec["counters"]["r"]["cpa"] = 6
        h = setup(case=c)
        retire(h,"e","f")
        for who,op in (("CW","STAY"),("AX","END"),("AX","HANDOFF"),("CW","START")):
            send(h,who,op)
        send(h,"CW","MARCH","r",walk("g"))
        self.assertEqual(h.state["turn"]["units"]["r"]["spent"],"9")
        self.assertEqual(h.state["turn"]["units"]["r"]["cohesion"],-5)
        self.assertEqual(h.state["own_move"]["r"],"3")
        self.assertEqual(h.state,reload(h).state)


    def test_reaction_vacancy_opens_only_after_movement(self):
        c = prepare(cw="d",motor="r")
        c["spec"]["terrain"]["zoc_stack"] = 1
        s = disengage.opening(config=c,sinks={},cap=6,reach=3,radius=2)
        h = engine.Engine(disengage.name,s,0)
        lead(h)
        send(h,"AX","MARCH","l",walk("b","c"))
        send(h,"CW","REACT","r",walk("e"))
        self.assertEqual(h.state["vacated"],[])
        send(h,"AX","FINISH_MOVES")
        send(h,"CW","STAY")
        send(h,"AX","AGAIN")
        self.assertEqual(h.state["vacated"],["d"])
        self.assertEqual(h.state["own_move"]["r"],"0")
        send(h,"AX","FINISH_MOVES")
        self.assertEqual(h.state["vacated"],[])
        self.assertEqual(h.state,reload(h).state)

    def test_host_limit_pair_validation(self):
        for patch in ({"nonmotor_max":3},{"voluntary_factor":"7/5"},
                      {"nonmotor_max":2,"voluntary_factor":"1/2"}):
            x = front()
            x["config"]["spec"]["terrain"].update(patch)
            with self.assertRaises(ValueError):
                disengage.opening(**x,cap=6,reach=3,radius=2)
