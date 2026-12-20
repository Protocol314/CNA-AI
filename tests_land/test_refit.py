import unittest
from land import refit
from land.kernel import Session, replay
from tests_land.test_encounter import send


def stage():
    def row(kind, steps, level="battalion", parent=None):
        return dict(side="CW", level=level, kind=kind, steps=steps, maximum=9, at="a",
                    base=1, ceiling=1, spent="0", progress=0, cpa=3, cohesion=-2,
                    training=False, assigned=parent, attached=parent, wear=7)
    units = dict(h=row("hq", 1, "brigade"), a=row("infantry", 3, parent="h"),
                 b=row("infantry", 5), i=row("infantry", 7))
    units["b"].update(base=-1, progress=1)
    rules = dict(schools={"CW":["a"], "AX":["z"]}, periods=dict(infantry=2, tank=4, gun=2, recon=3),
                 morale_period=2, instructor_ratio=[2, 5], block=3, cost=2,
                 hq_points=3, hq_strength=1, required=[2, 3],
                 static_cpa=3, bonus_limit=5, collapse=-10, idle_gain=2, vacate_gain=1)
    points = {k:dict(side="CW", kind="infantry", at="a", count=7, progress=2, trained=True,
                     spent="0", to=dst) for k, dst in (("r", "a"), ("s", "b"))}
    points["s"].update(trained=False, progress=1)
    return refit.opening(units, points, rules, "CW", {"study":{"b":"i", "s":"i"}, "off":{}})


class Refit(unittest.TestCase):
    def test_absorption_cost_and_inheritance(self):
        s = stage()
        h = Session(refit, s)
        send(h, "CW", "REFIT", "r", 6)
        for k in ("h", "a"):
            self.assertEqual(h.state["units"][k]["cohesion"], -3)
            self.assertEqual(h.state["units"][k]["spent"], "4")
        self.assertEqual(h.state["units"]["a"]["steps"], 9)
        self.assertEqual(h.state["units"]["a"]["wear"], 7)
        self.assertEqual(h.state["points"]["r"]["count"], 1)
        self.assertEqual(replay(refit, s, 0, h.record()).state, h.state)

    def test_school_close_and_next_os(self):
        h = Session(refit, stage())
        send(h, "CW", "TRAIN", "study")
        u = h.state["units"]
        self.assertEqual(u["b"]["base"], 0)
        self.assertTrue(h.state["points"]["s"]["trained"])
        self.assertEqual(u["i"]["cohesion"], -2)
        self.assertEqual(u["b"]["cohesion"], -2)
        self.assertEqual(u["a"]["cohesion"], 0)
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.state["phase"], "DONE")

    def test_no_refit_for_dead_battalion_or_incomplete_cost(self):
        s = stage()
        s["units"]["a"]["steps"] = 0
        h = Session(refit, s)
        self.assertFalse([v for v in h.candidates("CW") if v[0] == "REFIT"])
        h = Session(refit, stage())
        for k, n in (("r", 2), ("s", 3), ("r", 9)):
            with self.assertRaises(ValueError):
                send(h, "CW", "REFIT", k, n)

    def test_revive_hq_against_frozen_roster(self):
        s = stage()
        s["units"]["h"].update(steps=0, cadre=["a", "b", "lost"])
        for k in ("a", "b"):
            s["units"][k].update(assigned="h", attached=None)
        s["points"]["r"]["to"] = "h"
        h = Session(refit, s)
        send(h, "CW", "REBUILD", "r")
        self.assertEqual(h.state["units"]["h"]["steps"], 1)
        self.assertEqual(h.state["points"]["r"]["count"], 4)
        s["units"]["b"]["attached"] = "i"
        self.assertNotIn(["REBUILD", ["r"]], Session(refit, s).candidates("CW"))
        s["units"]["b"].update(attached=None, assigned="i")
        self.assertNotIn(["REBUILD", ["r"]], Session(refit, s).candidates("CW"))

    def test_collapsed_instructor_or_trainee_is_not_available(self):
        for k in ("i", "b"):
            s = stage()
            s["units"][k]["cohesion"] = s["rules"]["collapse"]
            self.assertEqual([a for a in Session(refit, s).candidates("CW") if a[0] == "TRAIN"],
                             [["TRAIN", ["off"]]])

    def test_training_does_not_erase_spending_or_create_replacements(self):
        s = stage()
        s["units"]["b"]["spent"] = "1"
        h = Session(refit, s)
        send(h, "CW", "TRAIN", "study")
        self.assertEqual(h.state["units"]["b"]["base"], -1)
        self.assertEqual(h.state["points"]["s"]["count"], 7)

    def test_wrong_hex_and_side(self):
        s = stage()
        s["points"]["r"]["at"] = "c"
        h = Session(refit, s)
        self.assertFalse(h.candidates("AX"))
        self.assertNotIn(["REFIT", ["r", 3]], h.candidates("CW"))

    def test_no_retroactive_refit_after_withdrawal(self):
        s = stage()
        s["units"]["a"]["withdrawn"] = True
        h = Session(refit, s)
        self.assertEqual({op for op, args in h.candidates("CW")}, {"RETARGET"})
        send(h, "CW", "RETARGET", "r", "b")
        self.assertEqual(h.state["transfers"], [["r", "a", "b", 7]])
        self.assertEqual(h.state["points"]["r"]["count"], 7)
        send(h, "CW", "REFIT", "r", 3)
        self.assertEqual(h.state["units"]["b"]["steps"], 8)
