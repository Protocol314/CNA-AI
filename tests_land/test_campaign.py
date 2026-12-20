"""BD. Synthetic continuous turns, ledger closure and automatic boundaries."""
from copy import deepcopy
import unittest

from land import campaign, engine, operations
from land.kernel import SIDES, Session, digest, replay
from tests_land.test_operations import close, lead, prepare, send, walk


def setup(**kwargs):
    data = prepare(**kwargs)
    spec = data["spec"]
    spec["ratings"] = {str(gt):dict(AX=0,CW=0) for gt in range(1,112)}
    return data


def stage(h, first="AX"):
    if h.state["node"] == "I":
        send(h,"AX","INITIATIVE")
    winner = h.state["turn"]["winner"]
    send(h,winner,"FIRST",first)
    send(h,winner,"DETERMINE")
    for side in (first, "CW" if first=="AX" else "AX"):
        send(h,side,"START")
        close(h,side)


def held_game():
    data = setup(ax="a",cw="g")
    # A third synthetic piece holds the other goal.
    from land import initial
    c = data["setup"]["config"]
    c["catalog"]["wing"] = dict(c["catalog"]["l"])
    c["pieces"]["wing"] = dict(c["pieces"]["l"],physical="wing")
    c["entries"].append(dict(id="wing",sites=["c"]))
    c["plans"]["AX"]["start"]["at"]["wing"] = "c"
    w = c.pop("window")
    start = initial.opening(**c,provenance=w["provenance"],initiative=w["initiative"])
    h = Session(initial,start,data["seed"])
    for side in SIDES:
        send(h,side,"PLACE","start")
    data.update(setup=start,receipt=h.record())
    data["spec"]["counters"]["wing"] = dict(data["spec"]["counters"]["l"])
    data["spec"]["outcome"]["config"]["goals"] = [["a"],["c"]]
    return data


class Continuity(unittest.TestCase):
    def test_one_close_per_os_one_roll_per_gt(self):
        start = campaign.opening(**setup())
        h = engine.Engine(campaign.name,start,31)
        self.assertTrue(h.integrated)
        prior = h.state["history"]
        for i,first in enumerate(("AX","CW","AX","CW")):
            stage(h,first)
            s = h.state
            self.assertEqual(s["completed"],i+1)
            self.assertEqual(s["portions"],2*i+2)
            self.assertEqual(s["turns"],(i+1)//3)
            self.assertEqual(s["date"],[(i+1)//3+1,(i+1)%3+1])
            self.assertEqual(s["last"]["first"],first)
            self.assertEqual(s["last"]["previous"],prior)
            self.assertEqual(s["history"],digest(s["last"]))
            prior = s["history"]
            self.assertEqual(s["conditions"],None)
            self.assertEqual(s["weather"],{})
            if i<2:
                self.assertEqual(s["turn"]["winner"],"AX")
            if i==2:
                self.assertEqual(h.candidates("AX"),[["INITIATIVE",[]]])
                self.assertEqual(h.candidates("CW"),[])
                self.assertEqual(s["turn"]["winner"],"")
        history = h.record()
        self.assertEqual(sum(e["action"]=="INITIATIVE" for e in history["events"]),1)
        self.assertEqual(replay(campaign,start,31,history).state,h.state)

    def test_vehicle_motion_and_exposed_stores_persist(self):
        a = setup(motor="l")
        a["spec"]["weather"]["rules"]["weather"]["warm"] = {"hot":[11,33]}
        h = Session(campaign,campaign.opening(**a),3)
        lead(h)
        send(h,"AX","MARCH","l",walk("b"))
        close(h,"AX")
        self.assertEqual(h.state["portions"],1)
        self.assertEqual(h.state["completed"],0)
        self.assertEqual(h.state["turn"]["units"]["l"]["spent"],"5")
        send(h,"CW","START")
        close(h,"CW")
        carry = h.state
        for first in ("CW","AX"):
            stage(h,first)
        s = h.state
        self.assertEqual(s["node"],"I")
        self.assertEqual(s["positions"]["l"]["at"],"b")
        self.assertEqual(s["stats"]["l"]["ready"][3],7)
        self.assertEqual(s["vehicles"],carry["vehicles"])
        self.assertEqual(s["broken"],carry["broken"])
        self.assertEqual(s["sites"]["a"]["water"],"4913/400")
        self.assertTrue(all(row["spent"] == "0" for row in s["turn"]["units"].values()))

    def test_combat_pair_survives_stage_but_loss_and_ammo_never_refill(self):
        c = setup(ax="b",cw="c")
        for row in c["spec"]["combat"]["tables"]["close"]["columns"]:
            row["engage"] = list(range(2,13))
        h = Session(campaign,campaign.opening(**c),19)
        lead(h)
        for actor,uid,foe in (("AX","l","r"),("CW","r","l")):
            if actor == "CW":
                send(h,actor,"START")
            send(h,actor,"FINISH_MOVES")
            send(h,actor,"ASSAULT",uid,foe)
            send(h,actor,"LOCK")
            send(h,actor,"END")
            send(h,actor,"HANDOFF")
        self.assertEqual(h.state["engaged"],["l","r"])
        self.assertEqual(h.state["participated"],[])
        self.assertEqual(h.state["last"]["participated"],list(SIDES))
        losses, stats = h.state["losses"],h.state["stats"]
        self.assertGreater(sum(losses.values()),0)
        self.assertTrue(all(u["ready"][2] == 3 for u in stats.values()))
        lead(h)
        send(h,"AX","MARCH","l",walk("a"))
        close(h,"AX")
        send(h,"CW","START")
        close(h,"CW")
        stage(h)
        self.assertEqual(h.state["date"],[2,1])
        self.assertEqual(h.state["stats"],stats)
        self.assertEqual(h.state["losses"],losses)
        self.assertEqual(h.state["engaged"],[])

    def test_full_turn_occupancy_and_single_terminal_event(self):
        start = campaign.opening(**held_game())
        h = Session(campaign,start)
        for first in ("AX","CW"):
            stage(h,first)
            self.assertIsNone(h.state["terminal"])
        stage(h)
        s = h.state
        self.assertEqual(s["date"],[1,3])
        self.assertEqual(s["terminal"]["winner"],"AX")
        self.assertEqual(s["terminal_event"]["version"],h.version)
        self.assertEqual(s["terminal_event"]["result"],digest(s["terminal"]))
        self.assertEqual(s["status"],"TERMINAL")
        record = h.record()
        for side in SIDES:
            self.assertFalse(h.candidates(side))
            with self.assertRaises(ValueError):
                send(h,side,"HANDOFF")
        self.assertEqual(record,h.record())
        self.assertEqual(replay(campaign,start,0,record).state,h.state)

    def test_interruption_and_reoccupation_require_a_fresh_turn(self):
        h = Session(campaign,campaign.opening(**held_game()))
        for dest in ("b","a"):
            lead(h)
            send(h,"AX","MARCH","l",walk(dest))
            close(h,"AX")
            send(h,"CW","START")
            close(h,"CW")
            self.assertFalse(h.state["held"])
        stage(h)
        self.assertTrue(h.state["held"])
        self.assertIsNone(h.state["terminal"])
        self.assertEqual(h.state["date"],[2,1])
        for _ in range(3):
            stage(h)
        self.assertEqual(h.state["terminal"]["at"],[2,3])

    def test_early_commonwealth_exact_start_boundary_and_no_post_result_dice(self):
        a = setup(ax="f",cw="a")
        cfg = a["spec"]["outcome"]["config"]
        cfg["rules"]["first"] = 2
        h = Session(campaign,campaign.opening(**a))
        for _ in range(3):
            stage(h)
        self.assertEqual(h.state["terminal"]["winner"],"CW")
        self.assertEqual(h.state["terminal_event"]["at"],[2,1])
        self.assertEqual(h.state["terminal_event"]["node"],"I")
        self.assertEqual(h.record()["cursor"],6)
        self.assertFalse(h.candidates("AX"))

    def test_cannot_cross_an_automatic_ending_inside_one_march(self):
        c = setup()
        v = c["spec"]["outcome"]["config"]
        v["rules"]["first"] = 1
        v["network"]["truck"] = [row for row in v["network"]["truck"] if row[0] != "b"]
        h = Session(campaign,campaign.opening(**c))
        lead(h)
        before = h.record()
        self.assertNotIn(["MARCH",["l",walk("b","c")]],h.candidates("AX"))
        with self.assertRaises(ValueError):
            send(h,"AX","MARCH","l",walk("b","c"))
        self.assertEqual(before,h.record())
        send(h,"AX","MARCH","l",walk("b"))
        self.assertEqual(h.state["terminal"]["winner"],"CW")
        self.assertEqual(h.state["positions"]["l"]["at"],"b")

    def test_opening_victory_and_late_climate_hold(self):
        c = setup(ax="f",cw="a")
        c["spec"]["outcome"]["config"]["rules"]["first"] = 1
        h = Session(campaign,campaign.opening(**c))
        self.assertEqual(h.state["terminal_event"]["version"],0)
        self.assertEqual(h.candidates("CW"),[])
        c = setup()
        c["spec"]["weather"]["calendar"] = {"warm":[[1,1]],"wet":[[2,111]]}
        h = Session(campaign,campaign.opening(**c))
        for _ in range(3):
            stage(h)
        send(h,"AX","INITIATIVE")
        actor = h.state["turn"]["winner"]
        send(h,actor,"FIRST",actor)
        send(h,actor,"DETERMINE")
        self.assertEqual(h.state["status"],"BLOCKED")
        self.assertIsNone(h.state["terminal"])
        self.assertEqual(h.state["completed"],3)
        self.assertEqual(h.record()["events"][-1]["draws"],[])

    def test_long_heat_exposure_keeps_rational_stores_separate_from_ids(self):
        from fractions import Fraction
        from land import weather
        from land.kernel import token
        w = setup()["spec"]["weather"]
        w["rules"]["weather"]["warm"] = {"hot":[11,33]}
        w["rules"]["loss"] = 1
        sites = {"a":w["sites"]["a"]}
        for i in range(333):
            q = weather.opening(date=[i//3+1,i%3+1],initiative="AX",rules=w["rules"],
                                calendar=w["calendar"],sites=sites)
            weather.apply(q,"AX","DETERMINE",[],lambda f:1)
            weather.validate(q)
            sites = {"a":{k:v for k,v in q["sites"]["a"].items()
                           if k not in ("flight","construction","demand","weather")}}
        self.assertEqual(Fraction(sites["a"]["water"]),20*Fraction(99,100)**333)
        self.assertFalse(token(sites["a"]["water"]))

    def test_bad_receipt_edges_and_remaining_range(self):
        h = Session(campaign,campaign.opening(**setup(motor="l")))
        stage(h)
        for distort in (lambda s:s["turn"].update(portion=2),lambda s:s.update(held=True),
                        lambda s:s.update(node="REACT"),lambda s:s.update(participated=["X"]),
                        lambda s:s["last"].update(previous=None),lambda s:s["last"].update(carry="bad"),
                        lambda s:s["last"].update(completed=True),lambda s:s["last"].update(carry="0"*64),
                        lambda s:s["last"].update(participated=["CW","CW"]),
                        lambda s:s["last"].update(conditions={}),
                        lambda s:s["last"].update(holder="CW"),
                        lambda s:s["vehicles"]["l"].update(range="999")):
            state = h.state
            distort(state)
            state["history"] = digest(state["last"])
            state["portions"] = 2*state["completed"]+state["turn"]["portion"]
            with self.subTest(change=distort), self.assertRaises(ValueError):
                campaign.validate(state)

    def test_malformed_future_calendar_rejected_before_first_decision(self):
        for calendar in (None,{"wet":[[2,3,6]]},{"wet":[[2,120]]}):
            c = setup()
            w = c["spec"]["weather"]
            w.update(dev_rows={"1":"warm","2":"wet"},calendar=calendar)
            w["rules"]["weather"]["wet"] = {"normal":[11,33]}
            with self.assertRaises(ValueError):
                campaign.opening(**c)

    def test_missing_or_uncertified_future_inputs(self):
        for path in ("ratings","outcome","ledger","short"):
            c = setup()
            if path == "ratings":
                c["spec"]["ratings"].pop("33")
            if path == "outcome":
                c["spec"]["outcome"] = None
            if path == "ledger":
                c["spec"]["outcome"]["ledger"]["complete"] = False
            if path == "short":
                c["setup"]["config"]["window"]["profile"] = "DEV-SHORT"
            with self.subTest(path=path), self.assertRaises(ValueError):
                campaign.opening(**c)

    def test_replay_rejects_missing_stage_and_cross_domain_seed(self):
        start = campaign.opening(**setup())
        h = Session(campaign,start,4)
        stage(h)
        old = h.record()
        for fake in (h.state,operations.opening(**setup())):
            with self.assertRaises(ValueError):
                Session(campaign,fake,4)
        with self.assertRaises(ValueError):
            replay(campaign,start,5,old)
        bad = deepcopy(old)
        bad["events"].pop(3)
        with self.assertRaises(ValueError):
            replay(campaign,start,4,bad)
        for key in ("completed","actions","portions","turns"):
            forged = h.state
            forged[key] = True
            with self.assertRaises(ValueError):
                campaign.validate(forged)
