import unittest
from land import orders
from land.kernel import Session, replay


def setup(cycles=3, preset="AX"):
    def row(side, parent=None, cpa=8):
        return dict(side=side, parent=parent, size=3, cpa=cpa, transport=None,
                    cohesion=0, spent="0", training=False)
    units = dict(G=row("AX"), A=row("AX", "G"), B=row("AX", "G", 6), C=row("CW"))
    rules = dict(bonus_limit=7, collapse=-6, idle_gain=3, vacate_gain=2, static_cpa=4)
    offers = {u:dict(step=["MOVE", "1", False, False], contact=["MOVE", "2", True, True],
                     far=["MOVE", "1", False, True], assault=["ASSAULT", "1", False, False],
                     probe=["PROBE", "1", False, False], defense=["DEFEND", "2", False, False])
              for u in ("G", "C")}
    return orders.opening(units, rules, offers, cycles=cycles, preset=preset,
                          ratings={"CW":2, "AX":2}, reserve_dp=2)


class Orders(unittest.TestCase):
    def setUp(self):
        self.s = setup()
        self.h = Session(orders, self.s)

    def send(self, op, *args, side="AX"):
        self.h.submit(str(self.h.version), self.h.version, side, op, list(args))

    def test_previous_portion_spending_counts(self):
        self.send("FIRST", "CW")
        self.send("START", side="CW")
        self.send("USE", "G", "defense")
        self.send("END", side="CW")
        self.send("HOLD", "G")
        self.send("START")
        self.send("NEXT")
        self.send("CONTINUE")
        self.assertNotIn(["USE", ["G", "step"]], self.h.candidates("AX"))
        self.send("NEXT")
        self.send("RELEASE", "G")
        self.send("CONTINUE")
        self.send("USE", "G", "probe")
        for key in ("A", "B"):
            self.assertEqual(self.h.state["units"][key]["cohesion"], -2)
            self.assertEqual(self.h.state["units"][key]["spent"], "3")
        self.assertNotIn(["USE", ["G", "step"]], self.h.candidates("AX"))
        self.send("END")
        self.assertEqual(self.h.state["os"], 2)
        self.assertEqual(self.h.state["units"]["A"]["spent"], "0")
        self.assertEqual(self.h.state["units"]["A"]["cohesion"], -2)
        self.send("FIRST", "AX")
        self.assertEqual(replay(orders, self.s, 0, self.h.record()).state, self.h.state)

    def test_release_exception_lasts_one_window(self):
        self.send("FIRST", "AX")
        self.send("HOLD", "G")
        self.send("START")
        self.assertNotIn(["USE", ["G", "contact"]], self.h.candidates("AX"))
        self.send("USE", "G", "step")
        self.assertNotIn(["USE", ["G", "step"]], self.h.candidates("AX"))
        self.send("NEXT")
        self.send("RELEASE", "G")
        self.send("CONTINUE")
        self.send("USE", "G", "far")
        self.send("USE", "G", "assault")
        self.send("NEXT")
        self.assertNotIn(["RELEASE", ["G"]], self.h.candidates("AX"))
        self.send("CONTINUE")
        menu = self.h.candidates("AX")
        for oid in ("far", "assault", "probe"):
            self.assertNotIn(["USE", ["G", oid]], menu)

    def test_reject_subunit_or_enemy(self):
        self.send("FIRST", "AX")
        for args in (["A"], ["C"], ["G", "A"]):
            with self.assertRaises(ValueError):
                self.send("HOLD", *args)
        self.send("HOLD", "G")
        self.assertNotIn("G", str(self.h.observe("CW").get("units")))
        with self.assertRaises(ValueError):
            self.send("HOLD", "G")

    def test_tie_then_same_winner_all_stages(self):
        opening = setup(1, "")
        for seed in range(100):
            h = Session(orders, opening, seed)
            h.submit("r", 0, "AX", "INITIATIVE", [])
            if len(h.state["scores"]) > 1:
                break
        self.assertGreater(len(h.state["scores"]), 1)
        self.assertEqual(*h.state["scores"][0])
        winner = h.state["winner"]
        for first in ("CW", "AX", "CW"):
            h.submit(str(h.version), h.version, winner, "FIRST", [first])
            for side in (first, "AX" if first == "CW" else "CW"):
                h.submit(str(h.version), h.version, side, "START", [])
                h.submit(str(h.version), h.version, side, "END", [])
        self.assertEqual(h.state["phase"], "DONE")
        self.assertTrue(all(not h.candidates(side) for side in ("AX", "CW")))
        self.assertEqual(replay(orders, opening, seed, h.record()).record(), h.record())

    def test_preset_is_not_global(self):
        with self.assertRaises(ValueError):
            orders.opening({}, {}, {}, cycles=1, preset="AX", ratings={}, reserve_dp=1, gt=2)

    def test_no_resuming_from_snapshot_without_receipts(self):
        self.send("FIRST", "AX")
        self.send("HOLD", "G")
        self.send("START")
        self.send("USE", "G", "step")
        forged = self.h.state
        forged["used"].clear()
        with self.assertRaisesRegex(ValueError, "AJ_USE_REPLAY"):
            Session(orders, forged)
        roundtrip = replay(orders, self.s, 0, self.h.record())
        self.assertNotIn(["USE", ["G", "step"]], roundtrip.candidates("AX"))

    def test_flag_precedence_and_interval(self):
        table = dict(faces=6, ax=dict(leader=12, german=8, other=3), cw=[[2, 5, 9]])
        self.assertEqual(orders.ratings(table, 5, leader=True, german=True), dict(AX=12, CW=9))
        for gt in (1, 6):
            with self.assertRaises(ValueError):
                orders.ratings(table, gt, leader=False, german=False)

    def test_illegal_price_or_child_template(self):
        for price in ("-1", True, "1/0", "2/2"):
            s = setup()
            s["offers"]["G"]["step"][1] = price
            with self.assertRaises(ValueError):
                Session(orders, s)
        s = setup()
        s["offers"]["A"] = s["offers"]["G"]
        with self.assertRaises(ValueError):
            Session(orders, s)
