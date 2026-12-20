import unittest
from land import remount as r
from land.kernel import Session, replay


def row(**changes):
    base = dict(side="AX", at="a", unit="u", required=5, ready=2, returned=3,
                broken=1, destroyed=1, initial=7, cohesion=-1, parent="a" * 64)
    return base | changes


def launch(entry=None, **config):
    params = dict(fuel=3, mount_cost=2, truck_cpa=13, links=[["a", "b", 4, 2]])
    return Session(r, r.opening(entry or row(), **(params | config)))


def send(h, op, *args, side="AX"):
    return h.submit(str(h.version), h.version, side, op, list(args))


class Continuation(unittest.TestCase):
    def test_both_sides_hand_off_to_breakdown(self):
        for side in ("AX", "CW"):
            h = launch(row(side=side))
            initial = h.state
            for op, args in [("ASSIGN", [1]), ("ASSIGN", [2]), ("MOUNT", []),
                             ("ISSUE", []), ("END_ORG", []), ("MOVE", ["b"])]:
                send(h, op, *args, side=side)
            s = h.state
            self.assertEqual((s["at"], s["phase"], s["bp"]), ("b", "III.G.2", 2))
            self.assertEqual((s["spent"], s["fuel"], s["cohesion"]), (6, 0, -1))
            self.assertEqual(s["ready"] + s["free"] + s["broken"] + s["destroyed"], 7)
            self.assertEqual(replay(r, initial, 0, h.record()).state, s)
            self.assertFalse(h.candidates(side))

    def test_partial_short_and_failed_returns(self):
        for returned in range(3):
            h = launch(row(returned=returned, broken=4-returned))
            if returned:
                send(h, "ASSIGN", returned)
            with self.assertRaises(ValueError):
                send(h, "MOUNT")
            self.assertTrue(h.state["broken"])
            self.assertFalse(h.state["mounted"])

    def test_fuel_is_separate_and_not_a_player_parameter(self):
        h = launch(fuel=2)
        send(h, "ASSIGN", 3)
        send(h, "MOUNT")
        with self.assertRaises(ValueError):
            send(h, "ISSUE", 99)
        with self.assertRaises(ValueError):
            send(h, "ISSUE")
        send(h, "END_ORG")
        self.assertNotIn(["MOVE", ["b"]], h.candidates("AX"))
        with self.assertRaises(ValueError):
            send(h, "MOVE", "b")
        self.assertEqual(h.state["fuel"], 2)

    def test_illegal_reuse_and_phase(self):
        h = launch()
        with self.assertRaises(ValueError):
            send(h, "ASSIGN", 1, side="CW")
        for args in [(True,), (0,), (4,)]:
            with self.assertRaises(ValueError):
                send(h, "ASSIGN", *args)
        send(h, "ASSIGN", 3)
        send(h, "ISSUE")
        with self.assertRaises(ValueError):
            send(h, "ISSUE")
        send(h, "END_ORG")
        for op, args in (("MOUNT", []), ("ASSIGN", [1]), ("MOVE", ["b"])):
            with self.assertRaises(ValueError):
                send(h, op, *args)

    def test_ordered_cap_and_ownership(self):
        for option in [dict(designated=False), dict(parent_present=False)]:
            h = launch(**option)
            self.assertNotIn(["ASSIGN", [1]], h.candidates("AX"))
        h = launch(truck_cpa=5)
        send(h, "ASSIGN", 3)
        send(h, "MOUNT")
        send(h, "ISSUE")
        send(h, "END_ORG")
        self.assertNotIn(["MOVE", ["b"]], h.candidates("AX"))
        self.assertEqual(h.observe("CW")["units"], [])

    def test_bad_conservation(self):
        for entry in [row(returned=5), row(returned=True), row(destroyed=-1, broken=3)]:
            with self.assertRaises(ValueError):
                launch(entry)

    def test_no_preauthorized_lift(self):
        h = launch()
        send(h, "ASSIGN", 3)
        send(h, "MOUNT")
        send(h, "ISSUE")
        send(h, "END_ORG")
        for k in ("parent_present", "designated"):
            with self.assertRaises(ValueError):
                Session(r, h.state | {k: False})
