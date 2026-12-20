import unittest
from land import custody as c
from land.kernel import Session, replay
from tests_land.test_encounter import send


def case(windows=None):
    def unit(side, at, n):
        return dict(side=side, at=at, steps=n, spent=0, receive_limit=6)
    units = dict(a=unit("AX", "1", 3), b=unit("AX", "1", 4), f=unit("AX", "8", 2),
                 x=unit("CW", "0", 5), y=unit("CW", "2", 4))
    rules = dict(maximum=31, threshold=4, capacity=3, convoy=4, guard=6,
                 recovery=2, dry_divisor=7, accept=1)
    edges = [[str(i), str(i+1), 2] for i in range(8)]
    return c.opening(units, edges, windows or [["CONVOY"], ["WALK"], ["CLOSE", [], False]],
                     rules, owner="AX", at="1", recipient="x")


def capture(h):
    send(h, "AX", "SURRENDER")
    send(h, "CW", "ACCEPT")


class Custody(unittest.TestCase):
    def test_guard_transfer_does_not_refund(self):
        s = case()
        h = Session(c, s)
        capture(h)
        self.assertEqual(h.state["initial"], {"a":3, "b":4})
        self.assertEqual(h.state["units"]["x"]["spent"], 1)
        self.assertNotIn("a", h.state["units"])
        send(h, "CW", "DETAIL", "x", 3)
        self.assertTrue(c.sites(h.state)["0"]["camp"])
        send(h, "CW", "MARCH", "0", "1")
        send(h, "CW", "MARCH", "1", "2")
        send(h, "CW", "DETAIL", "y", 3)
        self.assertNotIn(["MARCH", ["2", "3"]], h.candidates("CW"))
        self.assertEqual(replay(c, s, 0, h.record()).state, h.state)

    def test_surplus_escapes_then_starves(self):
        h = Session(c, case())
        capture(h)
        send(h, "CW", "DETAIL", "x", 1)
        send(h, "CW", "MARCH", "0", "1")
        self.assertEqual(c.totals(h.state), dict(held=3, free=4, wait=0, training=0, lost=0))
        send(h, "CW", "END")
        send(h, "AX", "END")
        send(h, "CW", "TICK")
        self.assertEqual(c.totals(h.state)["lost"], 1)
        self.assertEqual(h.state["phase"], "DONE")

    def test_recapture_entry_before_second_convoy(self):
        s = case([["CONVOY"], ["WALK"], ["ENTRY", "y", "1"], ["CONVOY"]])
        h = Session(c, s)
        capture(h)
        send(h, "CW", "END")
        for lid in list(h.state["lots"]):
            send(h, "AX", "WALK", lid, "1")
            self.assertNotIn(["WALK", [lid, "2"]], h.candidates("AX"))
        send(h, "AX", "END")
        send(h, "CW", "TICK")
        self.assertEqual(c.totals(h.state)["held"], 7)
        self.assertEqual(len(h.state["initial"]), 2)
        self.assertEqual(sum(v["count"] for v in h.state["lots"].values()), 7)
        send(h, "CW", "DETAIL", "y", 3)
        send(h, "CW", "MARCH", "1", "2")
        self.assertNotIn(["MARCH", ["2", "3"]], h.candidates("CW"))
        self.assertEqual(replay(c, s, 0, h.record()).state, h.state)

    def test_near_contact_and_month(self):
        s = case([["CONVOY"], ["CLOSE", [], True]])
        s["units"]["f"]["at"] = "0"
        with self.assertRaises(ValueError):
            Session(c, s)
        s = case([["CONVOY"], ["CLOSE", [], True]])
        s["rules"]["recovery"] = 16
        h = Session(c, s)
        capture(h)
        send(h, "CW", "END")
        self.assertEqual(c.totals(h.state)["wait"], 7)
        send(h, "CW", "TICK")
        self.assertEqual(c.totals(h.state)["training"], 7)

    def test_illegal_orders_atomic(self):
        h = Session(c, case())
        capture(h)
        before = h.record()
        for k, n in (("a", 1), ("x", 5), ("x", True), ("y", 1)):
            with self.assertRaises(ValueError):
                send(h, "CW", "DETAIL", k, n)
        self.assertEqual(before, h.record())

    def test_surrender_declined(self):
        h = Session(c, case())
        send(h, "AX", "SURRENDER")
        with self.assertRaises(ValueError):
            send(h, "CW", "DECLINE")
        self.assertEqual(h.candidates("CW"), [["ACCEPT", []]])
        s = case()
        s["units"]["x"]["receive_limit"] = 0
        h = Session(c, s)
        self.assertEqual(h.candidates("AX"), [["KEEP", []]])
        self.assertFalse(h.state["lots"])

    def test_morale_acceptance_and_bilateral_failure(self):
        for attack, both in [(0, False), (-3, True)]:
            s = case()
            spec = dict(table={"0":[[44, 0]], "-3":[[44, None]]},
                        rules=dict(faces=4, min_morale=-2, max_morale=2, low_row=-9,
                                   high_row=5, surrender_row=-2, forced_row=-5, ratio=4, fallback=-7),
                        attacker=dict(base=0, cohesion=attack), defender=dict(base=0, cohesion=-3))
            h = Session(c, c.opening(**{k:s[k] for k in ("units", "edges", "windows", "rules",
                          "owner", "at", "recipient")}, contest=spec))
            send(h, "CW", "TEST")
            self.assertEqual(h.state["decision"]["engaged"], both)
            self.assertEqual(h.state["units"]["x"]["spent"], 0)
            self.assertEqual(c.totals(h.state)["held"], 0 if both else 7)
            self.assertEqual(h.state["phase"], "DONE" if both else "CONVOY")

    def test_convoy_does_not_refund_a_returned_detail(self):
        h = Session(c, case())
        capture(h)
        send(h, "CW", "DETAIL", "x", 3)
        send(h, "CW", "MARCH", "0", "1")
        send(h, "CW", "MARCH", "1", "0")
        send(h, "CW", "RETURN", "x")
        self.assertEqual(h.state["units"]["x"]["spent"], 5)
        self.assertEqual(h.state["units"]["x"]["steps"], 5)

    def test_cannot_repeat_free_detail_or_bypass_contest(self):
        s = case()
        params = {k:s[k] for k in ("units", "edges", "windows", "rules", "owner", "at", "recipient")}
        for bad in ({}, False, [], {"rules":{}}):
            with self.assertRaises(ValueError):
                c.opening(**params, contest=bad)
        h = Session(c, s)
        capture(h)
        send(h, "CW", "DETAIL", "x", 1)
        send(h, "CW", "RETURN", "x")
        self.assertNotIn(["DETAIL", ["x", 1]], h.candidates("CW"))
