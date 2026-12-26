"""BX. Execute field patrols against moving, synthetic battalions."""
from copy import deepcopy
import unittest

from land import engine, operations, sortie
from land.kernel import SIDES, digest
from tests_land.test_operations import lead, send, walk
from tests_land.test_exchange import case, assign, accept
from tests_land.test_fallback import reload
from tests_land.test_patrol import fixture


def mission(first="AX",*,survival=None,objective=None,recon=1,places="d"):
    c = case(first,hit=0,places=places)
    spec = c["config"]["spec"]
    spec["idle"] = sorted(operations.EMPTY-{"PATROL"})
    spec["terrain"]["zoc_stack"] = 4
    f = fixture(survival=survival,objective=objective,recon=recon)
    policy = {k:f["rules"][k] for k in ("range","source_limit","target_limit","cutoff",
                                         "ammo","fuel","tolerance","recon_adjust")}
    c["scouts"] = dict(rules=policy,tables=f["tables"],bombed=[],excluded=[],
         roles={k:["recon","post-"+k] for k in c["weapons"]},
         stores={k:[6,12] for k in "abcdefgh"})
    return c


def start(c=None,first="AX",*,seed=0):
    h = engine.Engine(sortie.name,sortie.opening(**(mission(first) if c is None else c)),seed)
    lead(h,first)
    return h


def approach(h,side):
    other = SIDES[side == "AX"]
    send(h,side,"FINISH_MOVES")
    send(h,other,"STAY")
    send(h,side,"DECLINE")
    send(h,side,"END")


def direct(c=None,first="AX"):
    h = start(c,first)
    approach(h,first)
    return h


def after_fire(left,right):
    h = start()
    send(h,"AX","FINISH_MOVES")
    send(h,"CW","STAY")
    send(h,"AX","COMMIT","l","d")
    assign(h,left,right)
    accept(h)
    send(h,"AX","ASSAULT","l","d")
    send(h,"CW","CASUALTIES",{"r":2})
    send(h,"AX","LOCK")
    send(h,"AX","END")
    return h


class SortieTests(unittest.TestCase):
    def test_mandatory_explicit_host_scope(self):
        c = mission()
        c["config"]["spec"]["idle"].append("PATROL")
        c["config"]["spec"]["idle"].sort()
        with self.assertRaises(ValueError):
            sortie.opening(**c)
        for k in ("roles","stores"):
            c = mission()
            c["scouts"][k].pop(next(iter(c["scouts"][k])))
            with self.assertRaises(ValueError):
                sortie.opening(**c)

    def test_owner_and_reports_are_private(self):
        h = direct()
        self.assertEqual(h.state["node"],"III.L")
        self.assertFalse(h.candidates("CW"))
        send(h,"AX","PATROL","d",{"l":2})
        self.assertFalse(h.candidates("AX"))
        with self.assertRaises(ValueError):
            send(h,"CW","REPORT","r",30)
        send(h,"CW","REPORT","r",9)
        self.assertEqual(h.observe("AX")["reports"][0]["estimate"],9)
        self.assertEqual(h.observe("CW")["reports"],[])
        self.assertNotIn("stores",h.observe("CW"))
        self.assertEqual(h.state["stores"]["c"],[2,4])
        self.assertEqual(h.state,reload(h).state)

    def test_pass_and_patrol_are_distinct_edges(self):
        h = direct(mission(recon=0))
        p = reload(h)
        send(p,"AX","CLOSE_PATROL")
        self.assertEqual(p.state["via"],["PASS"])
        send(h,"AX","PATROL","d",{"l":1})
        self.assertEqual(h.state["node"],"III.L")
        send(h,"AX","CLOSE_PATROL")
        self.assertEqual(h.state["via"],["PATROL"])
        self.assertEqual(h.state["node"],"HANDOFF")
        self.assertEqual(h.state,reload(h).state)

    def test_no_reusable_points_or_overspending(self):
        h = direct(mission(recon=0))
        send(h,"AX","PATROL","d",{"l":2})
        before = h.checkpoint()
        with self.assertRaises(ValueError):
            send(h,"AX","PATROL","d",{"l":2})
        self.assertEqual(before,h.checkpoint())
        send(h,"AX","PATROL","d",{"l":1})
        self.assertEqual(h.state["stores"]["c"],[0,0])
        self.assertEqual(h.candidates("AX"),[["CLOSE_PATROL",[]]])

    def test_active_close_attacked_both_sides_do_not_skip_by_default(self):
        h = after_fire(0,0)
        self.assertEqual(h.state["via"][-1],"SKIP")
        self.assertEqual(h.state["node"],"HANDOFF")
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        approach(h,"CW")
        self.assertEqual(h.state["node"],"III.L")
        self.assertIn(["PATROL",["c",{"r":1}]],h.candidates("CW"))

    def test_anti_exclusion_survives_handoff_even_without_loss(self):
        h = after_fire(2,2)
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        approach(h,"CW")
        self.assertEqual(h.state["node"],"HANDOFF")
        self.assertEqual(h.state["via"][-1],"SKIP")
        self.assertFalse(any(op == "PATROL" for op,_ in h.candidates("CW")))
        send(h,"CW","HANDOFF")
        self.assertEqual(h.state["status"],"OS_COMPLETE")
        self.assertEqual(h.state,reload(h).state)

    def test_losses_and_prisoners_are_conserved_before_following_side(self):
        c = mission(survival=[0,1],objective=[1,0],recon=0)
        h = direct(c)
        send(h,"AX","PATROL","d",{"l":2})
        send(h,"AX","LOSE","l")
        send(h,"CW","LOSE","r")
        send(h,"AX","CLOSE_PATROL")
        self.assertEqual(h.state["losses"],{"l":1,"r":1})
        self.assertEqual(h.state["custody"],[{"source":"l","captor":"CW","count":1}])
        send(h,"AX","HANDOFF")
        self.assertEqual(h.observe("CW")["strength"]["r"],9)
        self.assertEqual(h.state,reload(h).state)

    def test_effective_stores_at_current_origin(self):
        c = mission(recon=0)
        c["scouts"]["stores"]["c"] = [0,0]
        h = start(c)
        send(h,"AX","MARCH","l",walk("b"))
        approach(h,"AX")
        send(h,"AX","PATROL","d",{"l":1})
        self.assertEqual(h.state["stores"]["b"],[4,8])
        self.assertEqual(h.state["stores"]["c"],[0,0])
        self.assertEqual(h.state["turn"]["units"]["l"]["spent"],"3")

    def test_target_bombardment_and_range_are_host_owned(self):
        for key in ("bombed","range","cutoff","stores"):
            c = mission(places="f")
            if key == "bombed":
                c["scouts"]["bombed"] = ["f"]
            elif key == "range":
                c["scouts"]["rules"]["range"] = 2
            elif key == "cutoff":
                c["scouts"]["rules"]["cutoff"] = -2
            else:
                c["scouts"]["stores"]["c"] = [6,0]
            h = direct(c)
            self.assertEqual(h.candidates("AX"),[["CLOSE_PATROL",[]]])

    def test_close_accounts_only_at_second_handoff(self):
        h = direct(mission(first="CW",recon=0),"CW")
        for side in ("CW","AX"):
            if side == "AX":
                send(h,"AX","START")
                approach(h,"AX")
            target,k = ("d","l") if side=="CW" else ("c","r")
            send(h,side,"PATROL",target,{k:1})
            send(h,side,"CLOSE_PATROL")
            self.assertEqual(h.state["turn"]["units"][k]["cohesion"],-2)
            send(h,side,"HANDOFF")
        self.assertEqual(h.state["status"],"OS_COMPLETE")
        self.assertEqual(len(h.state["patrol_log"]),2)
        self.assertTrue(all(u["cohesion"] == 0 for u in h.state["turn"]["units"].values()))
        self.assertEqual(h.state,reload(h).state)
        self.assertFalse(h.disposition().strict)

    def test_invalid_record_cannot_import_decisions_or_material(self):
        h = direct()
        with self.assertRaises(ValueError):
            engine.Engine(sortie.name,h.state,0)
        cp = deepcopy(h.checkpoint())
        cp["start"]["stores"]["c"][0] = 0
        with self.assertRaises(ValueError):
            engine.restore(cp,expected=digest(cp))

    def test_survival_overflow_is_a_stopped_trial(self):
        h = direct(mission(survival=[2,0]))
        send(h,"AX","PATROL","d",{"l":1})
        self.assertEqual(h.state["reason"],"UNRESOLVED_AN_OVERLOSS")
        self.assertEqual(h.state["losses"],{"l":0,"r":0})
        self.assertFalse(h.candidates("AX"))
        self.assertEqual(h.state,reload(h).state)


    def test_troops_and_projectors_on_approach_to_a_target(self):
        c = mission(places="ef",recon=0)
        c["config"]["spec"]["terrain"]["zoc_stack"] = 0
        h = direct(c)
        menu = h.candidates("AX")
        self.assertIn(["PATROL",["e",{"l":1}]],menu)
        self.assertNotIn(["PATROL",["f",{"l":1}]],menu)
        send(h,"AX","CLOSE_PATROL")
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        approach(h,"CW")
        send(h,"CW","PATROL","c",{"r":2,"s":1})
        self.assertEqual(h.candidates("CW"),[["CLOSE_PATROL",[]]])
        self.assertEqual(h.state["stores"]["e"],[2,4])
        self.assertEqual(h.state["stores"]["f"],[4,8])
        self.assertEqual(h.state,reload(h).state)

    def test_reports_complete_before_target_and_never_cross_sides(self):
        h = direct(mission(places="dd",recon=-1,objective=[1,0]))
        send(h,"AX","PATROL","d",{"l":2})
        send(h,"CW","REPORT","r",11)
        with self.assertRaises(ValueError):
            send(h,"CW","LOSE","r")
        with self.assertRaises(ValueError):
            send(h,"CW","REPORT","r",10)
        send(h,"CW","REPORT","s",9)
        send(h,"CW","LOSE","r")
        send(h,"AX","CLOSE_PATROL")
        send(h,"AX","HANDOFF")
        self.assertEqual(h.observe("CW")["reports"],[])
        self.assertEqual([r["estimate"] for r in h.observe("AX")["reports"]],[11,9])
        self.assertEqual(h.state,reload(h).state)

    def test_no_survivor_can_take_a_prisoner(self):
        h = direct(mission(survival=[1,0],objective=[0,1]))
        send(h,"AX","PATROL","d",{"l":1})
        send(h,"AX","LOSE","l")
        send(h,"CW","LOSE","r")
        self.assertFalse(h.state["custody"])
        self.assertFalse(h.state["intel"]["AX"])
        self.assertEqual(h.state["losses"],dict(l=1,r=1))
        self.assertEqual(h.state,reload(h).state)

    def test_no_partial_post_across_a_size_boundary(self):
        c = mission(survival=[1,0],objective=[0,0])
        c["config"]["spec"]["counters"]["l"]["toe"] = 1
        h = direct(c)
        send(h,"AX","PATROL","d",{"l":1})
        send(h,"AX","LOSE","l")
        self.assertEqual(h.state["reason"],"UNRESOLVED_BC_ELIMINATED")
        self.assertEqual(h.state["stats"]["l"]["toe"],1)
        self.assertFalse(h.state["custody"])
        self.assertEqual(h.state,reload(h).state)

    def test_role_and_conditions_are_never_chosen_by_a_player(self):
        for k in ("rain","sand","line","armor"):
            c = mission()
            if k in ("rain","sand"):
                c["config"]["spec"]["weather"]["rules"].update(
                    weather={"warm":{k:[11,33]}},zones=["ABCDE"]*3)
            else:
                c["scouts"]["roles"]["l"][0] = k
            h = direct(c)
            self.assertEqual(h.candidates("AX"),[["CLOSE_PATROL",[]]])


    def test_one_detached_point_per_unit_cannot_be_resold(self):
        c = mission(places="de",recon=0)
        c["config"]["spec"]["counters"]["l"]["toe"] = 1
        h = direct(c)
        send(h,"AX","PATROL","d",{"l":1})
        self.assertEqual(h.candidates("AX"),[["CLOSE_PATROL",[]]])
        self.assertEqual(h.state["stats"]["l"]["toe"],1)
        self.assertEqual(h.state,reload(h).state)

    def test_no_double_debit_of_a_lost_detachment(self):
        c = mission(recon=0,survival=[1,0])
        c["config"]["spec"]["counters"]["l"]["toe"] = 3
        h = direct(c)
        send(h,"AX","PATROL","d",{"l":2})
        send(h,"AX","LOSE","l")
        self.assertEqual(h.candidates("AX"),[["PATROL",["d",{"l":1}]],["CLOSE_PATROL",[]]])
        self.assertEqual(h.state,reload(h).state)

    def test_unconfirmed_reserve_eligibility_excluded(self):
        for repeat in (False,True):
            h = engine.Engine(sortie.name,sortie.opening(**mission()),4)
            send(h,"AX","FIRST","AX")
            send(h,"AX","DETERMINE")
            send(h,"AX","HOLD","l")
            send(h,"AX","START")
            if repeat:
                send(h,"AX","FINISH_MOVES")
                send(h,"CW","STAY")
                send(h,"AX","DECLINE")
                send(h,"AX","AGAIN")
            approach(h,"AX")
            self.assertEqual(h.candidates("AX"),[["CLOSE_PATROL",[]]])

    def test_incomplete_lists_and_bad_table_headers(self):
        for key,items in (("excluded",None),("excluded",["x","x"]),("bombed",["d","d"]),
                          ("tables",None),("tables",{})):
            c = mission()
            c["scouts"][key] = items
            with self.assertRaises(ValueError):
                sortie.opening(**c)


    def test_collapse_still_binds_when_host_patrol_cutoff_is_lower(self):
        c = mission()
        spec = c["config"]["spec"]
        spec["counters"]["l"]["cohesion"] = spec["terrain"]["collapse"]
        c["scouts"]["rules"]["cutoff"] = spec["terrain"]["collapse"]-1
        h = direct(c)
        self.assertEqual(h.candidates("AX"),[["CLOSE_PATROL",[]]])
