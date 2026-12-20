import unittest
from land import objectives as o
from land.kernel import Session, replay
from tests_land.test_encounter import send


def rules():
    return dict(faces=3, rommel=["no", "guard", "temp", "permanent", "guard"], temporary=4,
                sas=[0, 20, 40], absent_initiative=7, raid_cost=4, raid_gap=3,
                campaign_limit=2, scenario_limit=1, rommel_cost=8)


def mission(**changes):
    p = dict(actor="LRDG", attempts=0, campaign=True, present=True, colocated=True,
             remaining=11, guarded=False, rules=rules())
    return o.opening(**(p | changes))


class Objective(unittest.TestCase):
    def test_guard_and_initiative(self):
        r = rules()
        self.assertFalse(o.effect(r, [1, 2], guarded=False)["lost"])
        self.assertTrue(o.effect(r, [1, 2], guarded=True)["lost"])
        self.assertEqual(o.effect(r, [2, 2], guarded=False)["checks"], 4)
        permanent = o.effect(r, [2, 3], guarded=True)
        self.assertFalse(permanent["present"])
        self.assertEqual(permanent["initiative"], 7)
        with self.assertRaises(ValueError):
            o.effect(r, [4, 1], guarded=True)

    def test_capped_charge_with_replay(self):
        s = mission(remaining=8)
        h = Session(o, s)
        self.assertEqual(h.candidates("AX"), [])
        send(h, "CW", "ATTEMPT")
        self.assertTrue(h.state["result"]["lost"])
        self.assertEqual(h.state["remaining"], 0)
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(replay(o, s, 0, h.record()).state, h.state)
        with self.assertRaises(ValueError):
            Session(o, h.state)
        for bad in [dict(present=False), dict(campaign=False, attempts=1),
                    dict(remaining=7), dict(actor="DSA")]:
            with self.assertRaises(ValueError):
                mission(**bad)

    def test_sas_separate_makes(self):
        self.assertEqual(o.planes(rules(), 2, {"x":15, "y":10}), {"x":3, "y":2})
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            o.planes(rules(), 3, {"x":3, "y":2})
        with self.assertRaises(ValueError):
            o.planes(rules(), True, {"x":3})
