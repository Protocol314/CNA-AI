import unittest
from land import theater
from land.kernel import Session, replay
from tests_land.test_encounter import mixed, send


def two():
    base = mixed()
    tables = base["tables"]
    tables["close"].update(no_defense_retreat=2, no_defense_dp=3)
    def row(origin, k, **kw):
        return base["units"][k] | dict(origin=origin, pinned=False) | kw
    units = dict(A=row("x", "AXi", steps=5), B=row("y", "AXi"),
                 X=row("u", "CWi"), Y=row("v", "CWi"), Z=row("v", "CWi", arrived=True))
    edges = [["x", "u"], ["x", "v"], ["u", "v"], ["y", "v"]]
    plans = dict(AX=dict(left=[["A", "u", 0, 3], ["A", "v", 0, 2], ["B", "v", 0, 2]]),
                 CW=dict(both=[["X", "u", 0, 2], ["Y", "v", 0, 1]], empty=[]))
    return theater.opening(units, "AX", edges, plans, tables)


def complete(start, defender="both", reverse=False):
    h = Session(theater, start, seed=18)
    sides = ["CW", "AX"] if reverse else ["AX", "CW"]
    for side in sides:
        send(h, side, "SEAL", "left" if side == "AX" else defender)
    for _ in range(16):
        if h.state["phase"] != "ABSORB":
            break
        for side in sides:
            menu = h.candidates(side)
            if menu:
                op, args = menu[0]
                send(h, side, op, *args)
    return h


class Theater(unittest.TestCase):
    def test_simultaneous_fronts(self):
        initial = two()
        h = complete(initial)
        self.assertEqual(h.state["phase"], "DONE")
        self.assertEqual(h.state, complete(initial, reverse=True).state)
        self.assertEqual(h.state["reports"]["u"]["points"], dict(AX=6, CW=4))
        second = h.state["reports"]["v"]
        self.assertEqual(second["points"], dict(AX=8, CW=2))
        self.assertEqual(second["exposed"]["CW"], dict(Y=2, Z=2))
        self.assertEqual(second["exposed"]["AX"], dict(A=2, B=2))
        self.assertEqual(replay(theater, initial, 18, h.record()).state, h.state)

    def test_undefended_is_not_a_percentage_roll(self):
        h = complete(two(), "empty")
        self.assertEqual(h.record()["cursor"], 0)
        for r in h.state["reports"].values():
            self.assertEqual(r["case"], "NO_DEFENSE")
            self.assertEqual(r["result"]["retreat"], 2)
            self.assertEqual(r["dp"], 3)

    def test_reject_split_overspend(self):
        s = two()
        s["plans"]["AX"]["left"][0][3] += 1
        with self.assertRaises(ValueError):
            Session(theater, s)

    def test_seal_hidden_until_both(self):
        h = Session(theater, two())
        send(h, "CW", "SEAL", "empty")
        self.assertNotIn("empty", str(h.observe("AX")))
        self.assertEqual(h.candidates("CW"), [])
        self.assertEqual(h.record()["cursor"], 0)
        with self.assertRaises(ValueError):
            Session(theater, h.state)

    def test_second_front_gap_stops_entire_batch(self):
        s = two()
        s["units"]["X"]["close"] = 8
        s["tables"]["close"]["gaps"] = [[0, "defend", 11, 66]]
        h = complete(s)
        self.assertEqual(h.state["phase"], "BLOCKED")
        self.assertFalse(h.state["reports"])
        self.assertEqual(sum(d["accepted"] for r in h.record()["events"] for d in r["draws"]), 8)
        self.assertEqual(h.state, replay(theater, s, 18, h.record()).state)

    def test_joint_armor_losses_are_debited_once_at_origin(self):
        s = two()
        for k in ("A", "X", "Y"):
            s["units"][k].update(role="armor", armor=1, anti=7, steps=6)
        s["plans"]["AX"]["left"] = [["A", "u", 1, 2], ["A", "v", 1, 2]]
        s["plans"]["CW"] = dict(both=[["X", "u", 1, 2], ["Y", "v", 1, 2]])
        h = complete(s)
        self.assertEqual(h.state["losses"], dict(A=2, X=1, Y=1))
        self.assertEqual(complete(s, reverse=True).state, h.state)
        self.assertEqual(replay(theater, s, 18, h.record()).state, h.state)

    def test_sealed_attacker_order(self):
        s = two()
        s["plans"]["AX"]["left"].reverse()
        self.assertEqual(complete(s).state["order"], ["v", "u"])

    def test_no_defense_requires_an_eligible_defender(self):
        for field, value in (("pinned", True), ("close", 0)):
            s = two()
            del s["plans"]["CW"]["both"]
            s["units"]["Y"][field] = value
            self.assertEqual(complete(s, "empty").state["phase"], "BLOCKED")
        s = two()
        del s["plans"]["CW"]["both"]
        s["units"]["Y"]["arrived"] = True
        with self.assertRaisesRegex(ValueError, "UNRESOLVED_AL_ARRIVALS"):
            Session(theater, s)

    def test_no_attacker_is_distinct_from_no_defense(self):
        original = mixed()
        original["assignments"] = {"AXt":[0, 2], "CWt":[0, 2]}
        original["claims"] = {"AX":{"1AXt":2}, "CW":{"1CWt":2}}
        original["points"] = dict(AX=0, CW=0)
        r = theater.classify(original)
        self.assertEqual(r["case"], "ATTACK_LOST")
        self.assertEqual(r["result"]["retreat"], 0)
        self.assertTrue(r["recheck"])
