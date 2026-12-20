"""Hand-computed, invented duels for the isolated BC verifier."""
from copy import deepcopy
from itertools import product
import unittest

from land.replay_duel import resolve


def sample():
    def column(lo, hi):
        return dict(lo=lo, hi=hi, attack=[13, 33], defend=[13, 33],
                    retreat=[[], [], []], capt_a=[], capt_d=[], engage=[])

    table = dict(columns=[column(None, -2), column(-1, 0), column(1, None)],
                 divisor=8, ratio=3, shift=1, loss=[0, 20], prisoners=[0, 0, 0],
                 correction=dict(column=94, printed=21, corrected=23, id="trial"),
                 gaps=[], dp=3, dp_percent=26, refused_percent=17, overrun_start=3)
    costs = dict(attack=9, defend=7, reduced=5, refund=2, threshold=-2,
                 defend_probe=2, probe=4, under_barrage=2, probe_worse_than=-1)
    combat = dict(rates=costs, tables=dict(close=table), certified=True)
    positions, stats = {}, {}
    for k, side in (("elm", "CW"), ("oak", "AX")):
        positions[k] = dict(side=side, at="tile-"+k, physical="card-"+k, kind="line",
                            size="battalion", parent="", assigned=None, over=False,
                            on_route=False, combat=True, motor=False, stack=1, trucks={})
        stats[k] = dict(toe=7, maximum=9, morale=2, close=1, defense=8, ready=[1, 2, 3, 4])
    return dict(positions=positions, stats=stats, turn=dict(active="CW"), pending=["elm","oak"],
                node="III.G.3.f", status="RUNNING", config=dict(spec=dict(combat=combat)))


def fight(s, dice=None):
    return resolve(s, "elm", "oak", [2, 1, 2, 1] if dice is None else dice)


class DuelReplay(unittest.TestCase):
    def test_report_uses_roles_and_toe(self):
        s = sample()
        s["config"]["spec"]["combat"]["tables"]["close"]["columns"][1]["engage"] = [3]
        before = deepcopy(s)
        out = fight(s)
        self.assertEqual(s, before)
        self.assertEqual(out["losses"], {"elm":2, "oak":1})
        self.assertEqual(out["charges"], {"elm":9, "oak":7})
        self.assertTrue(out["engaged"])
        r = out["report"]
        self.assertEqual(r["penalty"], {"elm":3, "oak":0})
        self.assertEqual(r["points"], {"CW":7, "AX":7})
        self.assertEqual(r["commands"], [
            ["CW", "ASSIGN", ["elm",0,7]], ["AX", "ASSIGN", ["oak",0,7]],
            ["CW", "ABSORB", [{}]], ["AX", "ABSORB", [{}]]])
        self.assertEqual(r["differential"], dict(raw_a=7, raw_d=7, actual_a=7, actual_d=7,
                         basic=0, ratio=0, morale=0, size=0, column=1, final=-1))
        self.assertEqual(r["result"], dict(loss_a=20, loss_d=20, capt_a=False, capt_d=False,
                                           engaged=True, retreat=0))

    def test_scaling_shift_and_reverse_charge(self):
        s = sample()
        s["stats"]["oak"]["close"] = 4
        out = fight(s, [1,3,3,1])
        self.assertEqual(out["charges"], {"elm":9, "oak":5})
        self.assertEqual(out["losses"], {"elm":0, "oak":1})
        self.assertEqual(out["report"]["differential"], dict(raw_a=7, raw_d=28, actual_a=1,
                         actual_d=4, basic=-3, ratio=-1, morale=0, size=0, column=0, final=-2))
        s["turn"]["active"] = "AX"
        s["pending"].reverse()
        s["config"]["spec"]["combat"]["tables"]["close"]["overrun_start"] = 2
        result = resolve(s, "oak", "elm", [1,3,3,1])
        self.assertEqual(result["losses"], {"oak":0, "elm":2})
        self.assertEqual(result["report"]["differential"]["column"], 2)

    def test_unresolved_has_no_partial_posting(self):
        for reason,change in [
            ("BC_RETREAT", lambda t,r:r.update(retreat=[[], [3], []])),
            ("RETREAT", lambda t,r:r.update(retreat=[[3], [3], []])),
            ("BC_CAPTIVES", lambda t,r:r.update(capt_a=[3])),
            ("BC_CAPTIVES", lambda t,r:r.update(capt_d=[3])),
            ("BC_ELIMINATED", lambda t,r:t.update(loss=[0,100])),
            ("BC_SIZE", lambda t,r:t.update(loss=[0,50])),
            ("CRT_GAP", lambda t,r:t.update(gaps=[[-1, "attack", 21, 21]])),
            ("CRT_OVERLAP", lambda t,r:t["correction"].update(column=-1)),
        ]:
            s = sample()
            table = s["config"]["spec"]["combat"]["tables"]["close"]
            change(table, table["columns"][1])
            with self.subTest(reason=reason):
                out = fight(s)
                self.assertEqual(out["reason"], "UNRESOLVED_"+reason)
                self.assertEqual(out["report"]["phase"], "BLOCKED")
                self.assertEqual(out["report"]["reason"], out["reason"])
                self.assertEqual(len(out["report"]["commands"]), 4)
                self.assertEqual((out["losses"], out["charges"], out["engaged"]), ({}, {}, False))

    def test_malformed_evidence(self):
        for dice in ([True,1,1,1], [0,2,2,2], [4,2,2,2], [1]*3, [1]*5):
            with self.assertRaises(ValueError):
                fight(sample(), dice)
        for change in (lambda s:s["positions"]["oak"].update(motor=True),
                       lambda s:s["stats"]["oak"].update(morale=3),
                       lambda s:s["pending"].reverse(),
                       lambda s:s["positions"]["oak"].update(physical="card-elm"),
                       lambda s:s["stats"]["elm"].update(ready=None),
                       lambda s:s["config"]["spec"]["combat"]["rates"].update(reduced=True),
                       lambda s:s["config"]["spec"]["combat"]["tables"]["close"].pop("ratio")):
            s = sample()
            change(s)
            with self.assertRaises(ValueError):
                fight(s)

    def test_exact_half_and_repeated_loss_against_original_maximum(self):
        s = sample()
        for row in s["stats"].values():
            row.update(toe=6, maximum=6)
        table = s["config"]["spec"]["combat"]["tables"]["close"]
        table["loss"] = [0, 50]
        out = fight(s)
        self.assertEqual(out["losses"], {"elm":3, "oak":3})
        s["stats"]["oak"]["maximum"] = 7
        self.assertEqual(fight(s)["reason"], "UNRESOLVED_BC_SIZE")

    def test_ordered_dice_are_independent_of_engagement_sums(self):
        s = sample()
        table = s["config"]["spec"]["combat"]["tables"]["close"]
        table["columns"][1]["engage"] = [3]
        for roll, due in (([1,2,2,1], {"elm":0,"oak":1}), ([2,1,1,2], {"elm":2,"oak":0})):
            out = fight(s, roll)
            self.assertTrue(out["engaged"])
            self.assertEqual(out["losses"], due)

    def test_all_outcomes_of_the_small_chart(self):
        s = sample()
        row = s["config"]["spec"]["combat"]["tables"]["close"]["columns"][1]
        row.update(engage=[4], capt_a=[6], capt_d=[2], retreat=[[], [5], []])
        for a,b,c,d in product((1,2,3), repeat=4):
            result = fight(s, [a,b,c,d])
            if c+d == 5:
                self.assertEqual(result["reason"], "UNRESOLVED_BC_RETREAT")
            elif a == b == 3 or c == d == 1:
                self.assertEqual(result["reason"], "UNRESOLVED_BC_CAPTIVES")
            else:
                self.assertEqual(result["reason"], "")
                self.assertEqual(result["engaged"], a+b == 4)
                self.assertEqual(result["losses"], {"elm":0 if a == 1 else 2,
                                                    "oak":0 if c == 1 else 1})
                self.assertEqual(result["report"]["penalty"], {"elm":0 if a == 1 else 3,
                                                               "oak":0})

    def test_finite_table_cannot_consume_dice_outside_its_range(self):
        s = sample()
        table = s["config"]["spec"]["combat"]["tables"]["close"]
        table["columns"][-1]["hi"] = 2
        s["stats"]["elm"]["close"] = 6
        self.assertEqual(fight(s, [])["reason"], "UNRESOLVED_OVERRUN")
        with self.assertRaises(ValueError):
            fight(s)

    def test_inconsistent_table_never_authorizes_posting(self):
        for change in (lambda t:t.update(prisoners=[True]*3),
                       lambda t:t["columns"][1].update(capt_a=[False]),
                       lambda t:t["columns"][1].update(defend=[11,12]),
                       lambda t:t.update(gaps=[[-1, "attack", 23, 22]]),
                       lambda t:t["correction"].update(corrected=21),
                       lambda t:t["columns"][1].update(engage=[3,3])):
            s = sample()
            change(s["config"]["spec"]["combat"]["tables"]["close"])
            with self.assertRaises(ValueError):
                fight(s)
