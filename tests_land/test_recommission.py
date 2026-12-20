"""Integrated depot-to-next-stop accounting over fabricated stock."""
import unittest

from land import recommission as r
from land.kernel import Session, replay
from tests_land.test_remount import row,send
from tests_land.test_wear import table


def setup(**changes):
    return r.opening(**(dict(row=row(),fuel=3,mount=2,allowance=14,chart=table(),
                 nation="Q",model="M",legs=[["a","b",4,16,"normal"]]) | changes))


class ReturnLedger(unittest.TestCase):
    def test_no_repaired_vehicle_counted_twice(self):
        start = setup()
        for seed in range(6):
            h = Session(r,start,seed)
            for op,args in (("ASSIGN",[3]),("MOUNT",[]),("ISSUE",[]),("END_ORG",[]),("MOVE",["b"])):
                send(h,op,*args)
            self.assertEqual(h.candidates("AX"),[["CHECK",[]]])
            send(h,"CHECK")
            s = h.state
            self.assertEqual(s["totals"]["ready"]+s["totals"]["new"],5)
            self.assertEqual(sum(s["totals"].values()),7)
            self.assertEqual(s["at"],"b")
            self.assertEqual(s["return"]["at"],"b")
            self.assertEqual(s["prior_site"],"a")
            self.assertFalse(h.candidates("AX"))
            self.assertEqual(h.record()["cursor"],2)
            self.assertEqual(replay(r,start,seed,h.record()).state,s)
            with self.assertRaises(ValueError):
                Session(r,s,seed)

    def test_nonmovers_never_roll_for_the_new_leg(self):
        start = setup(fuel=0)
        h = Session(r,start)
        send(h,"END_ORG")
        send(h,"HOLD")
        self.assertEqual(h.state["totals"]["new"],0)
        self.assertEqual(h.state["totals"]["free"],3)
        self.assertEqual(h.record()["cursor"],0)
        with self.assertRaises(ValueError):
            send(h,"CHECK")

    def test_stale_repair_or_unverified_weather_fails_before_issue(self):
        for cfg in (dict(row=row(parent="forged")),dict(legs=[["a","b",3,2,"invalid"]]),
                    dict(legs=[["c","b",3,0,"rain"]]),dict(row=row(returned=4))):
            with self.assertRaises(ValueError):
                setup(**cfg)
