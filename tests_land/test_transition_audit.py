"""BY. Coverage by paid choices, using only constructed packets."""
from copy import deepcopy
import unittest

from land import transition_audit as audit
from land.kernel import digest
from tests_land.test_exchange import ready, assign, accept
from tests_land.test_disengage import setup, retire
from tests_land.test_sortie import direct, mission
from tests_land.test_operations import send


def game():
    h = direct(mission(recon=0))
    send(h,"AX","PATROL","d",{"l":1})
    send(h,"AX","CLOSE_PATROL")
    return h


def review(h):
    cp = h.checkpoint()
    return audit.check(cp,expected=digest(cp))


class TransitionTests(unittest.TestCase):
    def test_edges_are_individual_witnesses(self):
        a = review(game())
        self.assertEqual([t["choice"] for t in a["witnesses"]],["PATROL"])
        self.assertEqual(a["status"],"RUNNING")
        self.assertEqual(a["path"][-1],"PATROL")
        self.assertEqual(a["bounds"][-1],["HANDOFF",len(a["path"])])
        self.assertEqual(len(a["bounds"]),9)
        self.assertEqual(a["accepted"],5)

    def test_one_window_not_one_edge_per_sortie(self):
        h = direct(mission(recon=0))
        send(h,"AX","PATROL","d",{"l":1})
        self.assertEqual(review(h)["witnesses"],[])
        send(h,"AX","PATROL","d",{"l":2})
        send(h,"AX","CLOSE_PATROL")
        a = review(h)
        self.assertEqual(len(a["witnesses"]),1)
        self.assertEqual(a["witnesses"][0]["quantity"],3)
        self.assertEqual(a["accepted"],8)

    def test_refusal_cannot_represent_a_launch(self):
        h = direct()
        send(h,"AX","CLOSE_PATROL")
        self.assertFalse(review(h)["witnesses"])

    def test_defensive_fire_not_credited_to_initiator(self):
        for side in ("AX","CW"):
            for x,y,expected in ((0,0,None),(2,0,"ACTIVE"),(0,2,"OTHER"),(2,2,"BOTH")):
                h = ready(first=side)
                assign(h,x,y,reverse=True)
                accept(h)
                rows = review(h)["witnesses"]
                self.assertEqual([r["choice"] for r in rows],[expected] if expected else [])
                if expected:
                    self.assertEqual(rows[0]["quantity"],x+y)
                    self.assertEqual(rows[0]["active"],side)

    def test_manifest_and_frame_fail_closed(self):
        h = game()
        cp = h.checkpoint()
        with self.assertRaises(ValueError):
            audit.check(cp,expected=digest([]))
        for key,value in (("profile","STRICT"),("domain","AS"),("extra",False)):
            trial = cp | {key:value}
            with self.assertRaises(ValueError):
                audit.check(trial,expected=digest(trial))

    def test_repaired_receipt_tip_does_not_authenticate_forged_randomness(self):
        for key,value in (("accepted",False),("raw",-3),("index",27),("faces",True)):
            cp = game().checkpoint()
            draws = cp["record"]["events"][-2]["draws"]
            draws[0][key] = value
            last = cp["record"]["events"][-1]
            last["before"] = digest(cp["record"]["events"][-2])
            cp["record"]["tip"] = digest(last)
            with self.assertRaises(ValueError):
                audit.check(cp,expected=digest(cp))

    def test_receipt_cannot_drop_a_window(self):
        cp = game().checkpoint()
        cp["record"]["events"].pop(-2)
        with self.assertRaises(ValueError):
            audit.check(cp,expected=digest(cp))

    def test_false_positive_patrol_input(self):
        h = direct(mission(recon=0))
        before = h.state
        send(h,"AX","PATROL","d",{"l":1})
        after = h.state
        for key in ("stores","patrolling"):
            bad = deepcopy(after)
            bad[key] = before[key]
            with self.assertRaises(ValueError):
                audit.dispatch(before,bad,"d",{"l":1})

    def test_anti_without_expense_is_unproven(self):
        h = ready()
        assign(h,2,2)
        before = h.state
        accept(h)
        after = h.state
        self.assertEqual(audit.volley(before,after,"BOTH"),4)
        after["stats"]["l"]["ready"][2] += 1
        with self.assertRaises(ValueError):
            audit.volley(before,after,"BOTH")

    def test_unearned_retirement_is_rejected(self):
        h = direct()
        with self.assertRaises(ValueError):
            audit.retire(h.state,h.state,"r",["e"])

    def test_moved_before_explicit_close(self):
        h = setup(attack=True)
        before = h.state
        retire(h,"e","f")
        moved = h.state
        self.assertEqual(review(h)["witnesses"],[])
        self.assertEqual(audit.retire(before,moved,"r",["e","f"]),2)
        send(h,"CW","STAY")
        edge, = review(h)["witnesses"]
        self.assertEqual(edge["quantity"],2)
        self.assertEqual(edge["choice"],"RETREAT")
        moved["turn"]["units"]["r"]["spent"] = "0"
        with self.assertRaises(ValueError):
            audit.retire(before,moved,"r",["e","f"])

    def test_no_inference_from_an_empty_pass(self):
        h = setup(attack=True)
        send(h,"CW","STAY")
        self.assertFalse(review(h)["witnesses"])

    def test_same_reading_despite_player_order(self):
        a,b = ready(),ready()
        assign(a)
        assign(b,reverse=True)
        accept(a)
        accept(b,reverse=True)
        left,right = review(a),review(b)
        self.assertNotEqual(left["receipt"],right["receipt"])
        self.assertEqual(left["witnesses"],right["witnesses"])
        self.assertEqual(left["accepted"],right["accepted"])


    def test_no_ready_stocks_for_a_silent_arrival(self):
        from tests_land.test_exchange import case
        c = case(places="de")
        c["config"]["spec"]["counters"]["s"]["ready"] = None
        h = ready(c)
        assign(h,2,0)
        before = h.state
        accept(h)
        self.assertEqual([w["choice"] for w in review(h)["witnesses"]],["RETREAT","ACTIVE"])
        altered = h.state
        altered["stats"]["s"]["ready"] = [0,0,0,0]
        with self.assertRaises(ValueError):
            audit.volley(before,altered,"ACTIVE")

    def test_volley_must_preserve_non_ammunition_supply(self):
        h = ready()
        assign(h)
        before = h.state
        accept(h)
        after = h.state
        after["stats"]["l"]["ready"][0] -= 1
        with self.assertRaises(ValueError):
            audit.volley(before,after,"BOTH")


    def test_order_identity_is_independent_of_client_ids(self):
        from land import engine
        h = game()
        cp = h.checkpoint()
        clone = engine.Engine(cp["domain"],cp["start"],cp["seed"])
        for i,event in enumerate(cp["record"]["events"]):
            clone.submit("different-"+str(i),i,event["actor"],event["action"],event["args"])
        a,b = review(h),review(clone)
        self.assertNotEqual(a["receipt"],b["receipt"])
        self.assertEqual(a["orders"],b["orders"])


    def test_malformed_payload_is_an_explicit_rejection(self):
        cp = game().checkpoint()
        for start in ({},None,False,[]):
            bad = cp | dict(start=start)
            with self.assertRaises(ValueError):
                audit.check(bad,expected=digest(bad))
