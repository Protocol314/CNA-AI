import unittest
from land import convoys as c
from land.kernel import Session, replay
from tests_land.test_encounter import send


def booking():
    ports = {k:dict(side=side, space=9, throughput=12, level=5, efficient=True, open=True)
             for k, side in zip("ABCD", ("AX", "AX", "CW", "CW"))}
    rules = dict(axis_home="A", diversion="B", cw_home="C", cw_special="D", west_clear=True,
                 min_level=4, max_companies=3, max_trucks=7, tonnage=6, lane_limit=3)
    def lot(side, kind, dest, subject, tons, **kw):
        return dict(side=side, kind=kind, route=[dest], subject=subject, tons=tons,
                    scheduled=kind=="reinforcement", special=False, load=2, stack=1,
                    battalions=int(kind=="reinforcement"), companies=0, trucks=0, due=[3, 1],
                    ship="", origin="", lane="") | kw
    cargo = dict(u=lot("AX", "reinforcement", "A", "a", 50),
                 p=lot("AX", "stock", "A", "b", 4, lane="R"),
                 q=lot("AX", "ammunition", "A", "c", 3, lane="R"),
                 t=lot("AX", "coastal", "B", "d", 3, ship="s", origin="A"),
                 r=lot("CW", "reinforcement", "D", "m", 8, special=True))
    receipts = {k:c.receipt(k, v, "ARRIVED") for k,v in cargo.items()}
    receipts["p"] = c.receipt("p", cargo["p"], "LOST")
    plans = {"AX":{"include":["u","p"],"swap":["u","q"]},"CW":{"fixed":["r"]}}
    coast = {"AX":{"send":["t"]},"CW":{"none":[]}}
    return c.opening([3, 1], ports, rules, cargo, plans, coast, {"s":5}, receipts)


def seal(h, op="include"):
    send(h, "AX", "PLAN", op)
    send(h, "CW", "PLAN", "fixed")
    send(h, "CW", "PLAN", "none")
    send(h, "AX", "PLAN", "send")


def deliver(h):
    for _ in range(24):
        if h.state["phase"] in ("DONE", "BLOCKED"):
            return
        for side in ("AX", "CW"):
            if menu := h.candidates(side):
                send(h, side, *[menu[0][0], *menu[0][1]])
                break
        else:
            raise AssertionError("stall")
    raise AssertionError("loop")


class Arrival(unittest.TestCase):
    def test_fog_and_conservation(self):
        s = booking()
        h = Session(c, s)
        self.assertNotIn("LOST", str(h.observe("AX")))
        send(h, "AX", "PLAN", "include")
        self.assertNotIn("include", str(h.observe("CW")))
        send(h, "CW", "PLAN", "fixed")
        send(h, "AX", "PLAN", "send")
        send(h, "CW", "PLAN", "none")
        self.assertEqual(h.state["tonnage"], 4)
        deliver(h)
        self.assertEqual(h.state["phase"], "DONE")
        self.assertEqual(h.state["landed"]["u"]["cp"], 0)
        self.assertEqual(h.state["landed"]["r"]["site"], "D")
        self.assertEqual(h.state["landed"]["t"]["site"], "B")
        self.assertEqual(h.state["outcomes"]["p"], "LOST")
        self.assertNotIn("q", h.state["outcomes"])
        self.assertEqual(h.state["ports"]["A"]["throughput"], 10)
        self.assertEqual(replay(c, s, 0, h.record()).state, h.state)

    def test_cancel_no_reroute(self):
        s = booking()
        s["ports"]["A"]["side"] = "CW"
        s["coast"]["AX"] = {"send":[]}
        h = Session(c, s)
        seal(h, "swap")
        deliver(h)
        self.assertEqual(h.state["outcomes"]["q"], "CANCELLED")
        self.assertNotIn("q", h.state["landed"])

    def test_illegal_overbooking(self):
        for mode in ("weight", "ship", "date", "receipt", "duplicate"):
            s = booking()
            if mode == "weight":
                s["plans"]["AX"]["include"].append("q")
            elif mode == "ship":
                s["ships"]["s"] = 2
            elif mode == "date":
                s["cargo"]["p"]["due"] = [4, 1]
            elif mode == "receipt":
                s["receipts"]["p"] = s["receipts"]["q"]
            else:
                s["plans"]["AX"]["include"].append("p")
            with self.assertRaises(ValueError):
                Session(c, s)

    def test_no_port_capacity_no_disembarkation(self):
        s = booking()
        s["ports"]["B"]["throughput"] = 0
        h = Session(c, s)
        seal(h)
        deliver(h)
        self.assertEqual(h.state["phase"], "BLOCKED")
        self.assertNotIn("t", h.state["landed"])

    def test_pending_is_not_reinforcement(self):
        s = booking()
        s["receipts"]["p"] = c.receipt("p", s["cargo"]["p"], "DELAYED")
        h = Session(c, s)
        seal(h)
        deliver(h)
        self.assertEqual(h.state["outcomes"]["p"], "DELAYED")
        self.assertNotIn("p", h.state["landed"])

    def test_scheduled_exemption_never_erases_diversion_charge(self):
        s = booking()
        s["cargo"]["u"].update(route=["B"], load=9)
        s["receipts"]["u"] = c.receipt("u", s["cargo"]["u"], "ARRIVED")
        s["ports"]["B"]["throughput"] = 8
        h = Session(c, s)
        seal(h)
        deliver(h)
        self.assertEqual(h.state["phase"], "BLOCKED")
        self.assertNotIn("u", h.state["landed"])

    def test_planning_once_covers_three_windows(self):
        from copy import deepcopy
        s = booking()
        for n, key in [(2, "u"), (3, "r")]:
            s["later"][str(n)] = deepcopy(s["ports"])
            s["cargo"][key]["due"][1] = n
            s["receipts"][key] = c.receipt(key, s["cargo"][key], "ARRIVED")
        h = Session(c, s)
        seal(h)
        deliver(h)
        self.assertEqual(h.state["landed"]["u"]["at"], [3, 2])
        self.assertEqual(h.state["landed"]["r"]["at"], [3, 3])
        self.assertEqual(h.state["tonnage"], 4)
        self.assertEqual(replay(c, s, 0, h.record()).state, h.state)

    def test_early_order_does_not_leak_later_losses(self):
        views = []
        for result in ("ARRIVED", "LOST"):
            s = booking()
            s["receipts"]["t"] = c.receipt("t", s["cargo"]["t"], result)
            h = Session(c, s)
            seal(h)
            send(h, "AX", "POST", "p")
            views.append((h.observe("CW"), h.candidates("CW")))
        self.assertEqual(*views)

    def test_different_sides_cannot_land_same_counter(self):
        s = booking()
        s["cargo"]["r"]["subject"] = "a"
        s["receipts"]["r"] = c.receipt("r", s["cargo"]["r"], "ARRIVED")
        with self.assertRaises(ValueError):
            Session(c, s)

    def test_no_lane_split_or_scheduled_lane(self):
        s = booking()
        s["rules"]["tonnage"] = 50
        s["cargo"]["q"]["route"] = ["B"]
        s["receipts"]["q"] = c.receipt("q", s["cargo"]["q"], "ARRIVED")
        s["plans"]["AX"]["include"].append("q")
        with self.assertRaises(ValueError):
            Session(c, s)
        s = booking()
        s["cargo"]["u"]["lane"] = "lane"
        s["receipts"]["u"] = c.receipt("u", s["cargo"]["u"], "ARRIVED")
        with self.assertRaises(ValueError):
            Session(c, s)
