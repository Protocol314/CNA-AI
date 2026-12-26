"""BZ. Continuous operations on a synthetic corridor and stable inventory."""
from copy import deepcopy
from fractions import Fraction
import unittest

from land import engine, field_campaign as field, orders
from land.kernel import SIDES,digest
from tests_land.test_operations import send,walk
from tests_land.test_sortie import mission,approach
from tests_land.test_exchange import assign,accept
from tests_land.test_fallback import reload


def order(first="AX",**settings):
    c = mission(first,recon=0,**settings)
    c["config"]["spec"]["ratings"] = {str(gt):dict(AX=2,CW=3) for gt in range(1,112)}
    return c


def start(c=None,seed=0):
    return engine.Engine(field.name,field.opening(**(order() if c is None else c)),seed)


def begin(h,first="AX"):
    if h.state["node"] == "I":
        send(h,"AX","INITIATIVE")
    holder = h.state["turn"]["winner"]
    send(h,holder,"FIRST",first)
    send(h,holder,"DETERMINE")
    send(h,first,"START")


def rest(h,who,party=None):
    approach(h,who)
    if h.state["node"] == "III.L":
        if party:
            send(h,who,"PATROL",*party)
        send(h,who,"CLOSE_PATROL")
    send(h,who,"HANDOFF")


def both(h,first="AX"):
    begin(h,first)
    rest(h,first)
    second = orders._other(first)
    send(h,second,"START")
    rest(h,second)


class FieldCampaignTests(unittest.TestCase):
    def _early(self,steps):
        c = order(first="CW")
        spec = c["config"]["spec"]
        rule = spec["outcome"]["config"]
        rule["rules"]["first"] = 1
        roads = rule["network"]["truck"]
        roads[:] = [x for x in roads if x[0] != "e"]+[["f","h",1]]
        for col in spec["combat"]["tables"]["close"]["columns"]:
            col["retreat"][steps-1] = list(range(2,13))
        h = start(c)
        begin(h,"CW")
        send(h,"CW","FINISH_MOVES")
        send(h,"AX","STAY")
        send(h,"CW","COMMIT","l","d")
        assign(h)
        accept(h)
        send(h,"CW","ASSAULT","l","d")
        return h

    def test_no_retreat_through_first_decisive_site(self):
        h = self._early(2)
        self.assertNotIn(["ROUTES",[{"r":["e","f"]}]],h.candidates("AX"))
        before = h.checkpoint()
        with self.assertRaises(ValueError):
            send(h,"AX","ROUTES",{"r":["e","f"]})
        self.assertEqual(before,h.checkpoint())
        ref = self._early(1)
        for sample in (ref,h):
            send(sample,"AX","ROUTES",{"r":["e"]})
        self.assertEqual(h.candidates("AX"),ref.candidates("AX"))

    def test_decisive_route_stops_before_the_next_phase(self):
        h = self._early(1)
        send(h,"AX","ROUTES",{"r":["e"]})
        loss, = [a for op,a in h.candidates("AX") if op == "CASUALTIES"]
        send(h,"AX","CASUALTIES",*loss)
        s = h.state
        self.assertEqual(s["positions"]["r"]["at"],"e")
        self.assertEqual(s["terminal"]["winner"],"CW")
        self.assertEqual(s["terminal_event"]["node"],"III.G.3.f")
        self.assertEqual(s["terminal_event"]["version"],h.version)
        self.assertEqual(s["via"],[])
        self.assertEqual(s["completed"],0)
        self.assertFalse(h.candidates("CW") or h.candidates("AX"))
        self.assertEqual(s,reload(h).state)

    def test_new_clock_requires_a_complete_host_book(self):
        for k in ("ratings","schedule","bombs"):
            c = order()
            if k == "ratings":
                c["config"]["spec"]["ratings"].pop("111")
            elif k == "schedule":
                c["config"]["spec"]["outcome"]["ledger"]["complete"] = False
            else:
                c["scouts"]["bombed"] = ["d"]
            with self.assertRaises(ValueError):
                field.opening(**c)

    def test_three_closures_one_election_no_extra_recovery(self):
        c = order()
        c["config"]["spec"]["counters"]["l"]["cohesion"] = -5
        h = start(c)
        for i,first in enumerate(("AX","CW","AX"),1):
            both(h,first)
            s = h.state
            self.assertEqual(s["completed"],i)
            self.assertEqual(s["portions"],2*i)
            self.assertEqual(s["last"]["first"],first)
            self.assertEqual(s["turn"]["units"]["l"]["cohesion"],(-3,-1,0)[i-1])
            self.assertEqual(s["date"],[1,i+1] if i < 3 else [2,1])
            self.assertEqual(s["node"],"III.A" if i < 3 else "I")
            self.assertEqual(s["status"],"RUNNING")
            self.assertFalse(s["weather"])
            self.assertEqual(s,reload(h).state)
        self.assertEqual(h.candidates("AX"),[["INITIATIVE",[]]])
        both(h,"CW")
        self.assertEqual(h.state["turns"],1)
        self.assertEqual(sum(e["action"] == "INITIATIVE" for e in
                             h.record()["events"]),1)

    def test_only_os_quota_renews_between_patrol_cycles(self):
        h = start()
        begin(h)
        rest(h,"AX",["d",{"l":2}])
        self.assertEqual(h.state["completed"],0)
        self.assertEqual(h.state["stores"]["c"],[2,4])
        send(h,"CW","START")
        rest(h,"CW")
        begin(h)
        approach(h,"AX")
        self.assertIn(["PATROL",["d",{"l":1}]],h.candidates("AX"))
        self.assertNotIn(["PATROL",["d",{"l":2}]],h.candidates("AX"))
        send(h,"AX","PATROL","d",{"l":1})
        send(h,"AX","CLOSE_PATROL")
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        rest(h,"CW")
        begin(h)
        approach(h,"AX")
        self.assertEqual(h.candidates("AX"),[["CLOSE_PATROL",[]]])
        self.assertEqual(h.state["stores"]["c"],[0,0])
        self.assertEqual(h.state,reload(h).state)

    def test_posted_loss_changes_next_strength_and_does_not_repeat(self):
        h = start(order(objective=[1,0]))
        begin(h)
        approach(h,"AX")
        send(h,"AX","PATROL","d",{"l":1})
        send(h,"CW","LOSE","r")
        send(h,"AX","CLOSE_PATROL")
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        rest(h,"CW")
        both(h,"CW")
        self.assertEqual(h.state["stats"]["r"]["toe"],9)
        self.assertEqual(h.state["losses"],{"l":0,"r":1})
        self.assertEqual(h.state,reload(h).state)

    def test_no_guards_in_a_manifest_stops_captivity_handoff(self):
        h = start(order(survival=[0,1]))
        begin(h)
        approach(h,"AX")
        send(h,"AX","PATROL","d",{"l":2})
        send(h,"AX","LOSE","l")
        send(h,"AX","CLOSE_PATROL")
        send(h,"AX","HANDOFF")
        self.assertEqual(h.state["reason"],"UNRESOLVED_BZ_CUSTODY")
        self.assertEqual(h.state["portions"],0)
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(len(h.state["custody"]),1)
        self.assertEqual(h.state,reload(h).state)

    def test_battle_costs_persist_but_no_permanent_patrol_exclusion(self):
        h = start()
        begin(h)
        send(h,"AX","FINISH_MOVES")
        send(h,"CW","STAY")
        send(h,"AX","COMMIT","l","d")
        assign(h)
        accept(h)
        send(h,"AX","ASSAULT","l","d")
        send(h,"CW","CASUALTIES",{"r":2})
        send(h,"AX","LOCK")
        send(h,"AX","END")
        self.assertEqual(h.state["via"][-1],"SKIP")
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        rest(h,"CW")
        self.assertEqual(h.state["last"]["participated"],list(SIDES))
        self.assertEqual(h.state["participated"],[])
        self.assertEqual(h.state["stats"]["l"]["ready"][2],3)
        self.assertEqual(h.state["stats"]["r"]["toe"],8)
        begin(h,"CW")
        approach(h,"CW")
        self.assertEqual(h.state["node"],"III.L")
        self.assertEqual(h.state,reload(h).state)

    def test_forged_closure_or_restart_rejected(self):
        h = start()
        both(h)
        with self.assertRaises(ValueError):
            engine.Engine(field.name,h.state,0)
        packet = deepcopy(h.checkpoint())
        packet["record"]["events"].pop(-1)
        with self.assertRaises(ValueError):
            engine.restore(packet,expected=digest(packet))
        self.assertFalse(h.disposition().strict)

    def test_regular_movement_spent_is_separate_from_depot_stock(self):
        h = start()
        begin(h)
        send(h,"AX","MARCH","l",walk("b"))
        rest(h,"AX",["d",{"l":1}])
        send(h,"CW","START")
        rest(h,"CW")
        self.assertEqual(h.state["positions"]["l"]["at"],"b")
        self.assertEqual(h.state["turn"]["units"]["l"]["spent"],"0")
        self.assertEqual(h.state["stores"]["b"],[4,8])
        self.assertEqual(h.state["own_move"]["l"],"0")
        self.assertEqual(h.state,reload(h).state)

    def test_old_report_survives_only_in_owners_last_segment(self):
        c = order()
        c["scouts"]["tables"]["recon"] = [[1]*3]*4
        h = start(c)
        begin(h)
        approach(h,"AX")
        send(h,"AX","PATROL","d",{"l":1})
        send(h,"CW","REPORT","r",10)
        send(h,"AX","CLOSE_PATROL")
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        rest(h,"CW")
        self.assertEqual(h.observe("AX")["previous_reports"][0]["estimate"],10)
        self.assertEqual(h.observe("CW")["previous_reports"],[])
        self.assertEqual(h.observe("AX")["reports"],[])
        both(h)
        self.assertFalse(h.observe("AX")["previous_reports"])
        self.assertEqual(h.state,reload(h).state)

    def test_forced_weather_losses_reuse_the_reduced_balance(self):
        c = order()
        weather = c["config"]["spec"]["weather"]["rules"]
        weather["weather"]["warm"] = {"hot":[11,33]}
        h = start(c)
        opening = h.state["sites"]["d"]["water"]
        field_price = Fraction(100-weather["loss"],100)
        for i in range(1,5):
            both(h)
            self.assertEqual(Fraction(h.state["sites"]["d"]["water"]),opening*field_price**i)
            self.assertEqual(h.state["stores"]["c"],[6,12])

    def test_prior_closure_cannot_be_replaced_in_the_active_clock(self):
        h = start()
        both(h)
        for key in ("field_last","depot_start","field_history","positions"):
            bad = h.state
            if key == "field_last":
                bad[key]["completed"] += 1
            elif key == "field_history":
                bad[key] = digest({})
            elif key == "positions":
                bad[key]["l"]["at"] = "a"
            else:
                bad[key]["c"][0] = 0
            with self.assertRaises(ValueError):
                field.validate(bad)

    def test_blocked_second_portion_cannot_increment_completed_stages(self):
        h = start(order(survival=[0,1]))
        begin(h)
        rest(h,"AX")
        send(h,"CW","START")
        approach(h,"CW")
        send(h,"CW","PATROL","c",{"r":1})
        send(h,"CW","LOSE","r")
        send(h,"CW","CLOSE_PATROL")
        before = h.state
        send(h,"CW","HANDOFF")
        s = h.state
        self.assertEqual(s["reason"],"UNRESOLVED_BZ_CUSTODY")
        self.assertEqual((s["completed"],s["portions"]),(0,1))
        self.assertEqual(s["history"],before["history"])
        self.assertEqual(s["turn"],before["turn"])
        self.assertEqual(s,reload(h).state)

    def test_resume_during_a_partially_assigned_exchange(self):
        h = start()
        both(h)
        begin(h)
        send(h,"AX","FINISH_MOVES")
        send(h,"CW","STAY")
        send(h,"AX","COMMIT","l","d")
        send(h,"CW","ASSIGN","r",2,8)
        twin = reload(h)
        for g in (h,twin):
            send(g,"AX","ASSIGN","l",2,8)
            accept(g)
            send(g,"AX","ASSAULT","l","d")
        self.assertEqual(h.state,twin.state)
        self.assertEqual(h.record(),twin.record())

    def test_pre_assault_withdrawal_position_crosses_week_boundary(self):
        h = start()
        both(h)
        both(h)
        begin(h)
        send(h,"AX","FINISH_MOVES")
        send(h,"CW","RETIRE","r",["e"])
        send(h,"CW","STAY")
        send(h,"AX","DECLINE")
        send(h,"AX","END")
        send(h,"AX","CLOSE_PATROL")
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        rest(h,"CW")
        self.assertEqual(h.state["positions"]["r"]["at"],"e")
        self.assertFalse(h.state["retirements"])
        self.assertNotEqual(h.state["field_last"]["effects"]["retirements"],digest([]))
        self.assertEqual(h.state["date"],[2,1])
        self.assertEqual(h.state,reload(h).state)
