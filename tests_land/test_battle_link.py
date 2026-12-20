"""Synthetic BC duel fixtures. No private chart or map values are used."""
from copy import deepcopy
import unittest

from land import accounts, battle_link, encounter
from land.kernel import Session, canonical


def rates():
    return dict(attack=5, under_barrage=3, probe=2, defend=4, defend_probe=1, refund=1,
                reduced=3, threshold=-3, probe_worse_than=-2)


def tables():
    def column(lo, hi):
        return dict(lo=lo, hi=hi, attack=[66], defend=[66], capt_a=[], capt_d=[],
                    retreat=[[], [], []], engage=[])
    close = dict(divisor=9, ratio=4, shift=1, sizes=[], prisoners=[0]*6, loss=[20],
                 columns=[column(None, -3), column(-2, -1), column(0, None)], gaps=[],
                 correction=dict(column=999, printed=11, corrected=12, id="test"),
                 dp=2, dp_percent=41, overrun_start=3, refused_percent=27)
    return dict(barrage={}, anti={}, close=close)


def fixture():
    def piece(side):
        return dict(physical="face." + side, side=side, at="site." + side, parent="",
                    assigned=None, over=False, trucks={}, motor=False, size="battalion",
                    kind="line", on_route=False, combat=True, stack=1)
    units = {"red": piece("CW"), "blue": piece("AX")}
    stats = {key: dict(toe=10, defense=10, close=1, ready=None) for key in units}
    return units, stats, tables()


def fight(units, stats, data, *, attacker="red", defender="blue", die=2):
    duel = battle_link.duel(attacker, defender, units, stats, data)
    return battle_link.resolve(duel, lambda faces: die)


class BattleLink(unittest.TestCase):
    def test_replayable_commands_and_unchanged_inputs(self):
        args = fixture()
        before = deepcopy(args)
        duel = battle_link.duel("red", "blue", *args)
        start = deepcopy(duel)
        calls = []
        result = battle_link.resolve(duel, lambda faces: calls.append(faces) or 2)
        self.assertEqual(calls, [6]*4)
        self.assertEqual(duel, start)
        self.assertEqual(args, before)
        self.assertEqual(result["reason"], "")
        self.assertEqual(result["losses"], {"red": 2, "blue": 2})
        self.assertFalse(result["engaged"])
        report = result["report"]
        self.assertEqual(report["penalty"], {"red": 0, "blue": 0})
        self.assertEqual(battle_link.charges(report, rates()), {"red": 5, "blue": 4})
        host = Session(encounter, start, seed=5)
        for i, (side, action, command) in enumerate(report["commands"]):
            host.submit(str(i), i, side, action, command)
        self.assertEqual(host.state["phase"], "DONE")
        self.assertEqual(host.state["result"], report["result"])
        self.assertEqual(host.state["differential"], report["differential"])
        self.assertEqual(host.state["assignments"], {"red": [0, 10], "blue": [0, 10]})
        self.assertTrue(canonical(result))

    def test_charges_use_final_column_and_actual_roles(self):
        units, stats, data = fixture()
        stats["red"].update(close=6)
        result = fight(units, stats, data, attacker="blue", defender="red")
        self.assertEqual(result["reason"], "")
        self.assertEqual(result["report"]["points"], {"CW": 60, "AX": 10})
        self.assertEqual(result["losses"], {"blue": 2, "red": 2})
        self.assertEqual(battle_link.charges(result["report"], rates()), {"blue": 5, "red": 3})
        with self.assertRaises(ValueError):
            battle_link.charges(result["report"], rates() | {"threshold": True})

    def test_rounding_and_dp_use_toe_not_weighted_strength(self):
        units, stats, data = fixture()
        for stat in stats.values():
            stat.update(toe=7, close=3, defense=7, maximum=9)
        data["close"]["dp_percent"] = 21
        data["close"]["columns"][-1]["engage"] = [4]
        result = fight(units, stats, data)
        self.assertEqual(result["losses"], {"red": 2, "blue": 1})
        self.assertEqual(result["report"]["penalty"], {"red": 2, "blue": 0})
        self.assertTrue(result["engaged"])

    def test_exact_half_stays_full_size(self):
        args = fixture()
        args[2]["close"]["loss"] = [50]
        result = fight(*args)
        self.assertEqual(result["losses"], {"red": 5, "blue": 5})
        self.assertEqual(result["report"]["penalty"], {"red": 2, "blue": 2})

    def test_two_independent_ordered_rolls(self):
        units, stats, data = fixture()
        table = data["close"]
        table["loss"] = [0, 20]
        table["columns"][-1].update(attack=[24, 66], defend=[24, 66])
        start = battle_link.duel("red", "blue", units, stats, data)
        table["loss"] = [100]
        for dice, due in (([1, 3, 3, 1], {"red": 0, "blue": 2}),
                          ([3, 1, 1, 3], {"red": 2, "blue": 0})):
            stream = iter(dice)
            result = battle_link.resolve(start, lambda _: next(stream))
            self.assertEqual(result["losses"], due)
            self.assertEqual(list(stream), [])

    def test_ceiling_only_when_host_identifies_overrun(self):
        units, stats, data = fixture()
        for row in stats.values():
            row.update(toe=7, maximum=8, defense=7)
        data["close"]["overrun_start"] = 2
        self.assertEqual(fight(units, stats, data)["losses"], {"red": 2, "blue": 2})
        del data["close"]["overrun_start"]
        result = fight(units, stats, data)
        self.assertEqual(result["losses"], {})
        self.assertEqual(result["reason"], "UNRESOLVED_BC_LOSS_TABLE")

    def test_post_only_final_quote_and_loss_penalty(self):
        units, stats, data = fixture()
        data["close"]["dp_percent"] = 19
        report = fight(units, stats, data)["report"]
        costs = battle_link.charges(report, rates())
        rules = dict(bonus_limit=4, collapse=-13, idle_gain=2, vacate_gain=1, static_cpa=8)
        before = {k: dict(side=u["side"], parent=None, size=1, cpa=12, transport=None,
                          cohesion=0, spent="3", training=False) for k,u in units.items()}
        after = before
        for key, activity in (("red", "ATTACK"), ("blue", "DEFEND")):
            after = accounts.charge(after, key, rules, activity, str(costs[key]),
                                    penalty=report["penalty"][key])
        self.assertEqual((after["red"]["spent"], after["blue"]["spent"]), ("8", "7"))
        self.assertTrue(all(row["cohesion"] == -2 for row in after.values()))
        self.assertTrue(all(row["spent"] == "3" for row in before.values()))

    def test_zero_losses_are_explicit(self):
        args = fixture()
        args[2]["close"]["loss"] = [0]
        result = fight(*args)
        self.assertEqual(result["losses"], {"red": 0, "blue": 0})
        self.assertEqual(result["reason"], "")

    def test_unsupported_effect_is_atomic(self):
        for change in (lambda t: t["columns"][-1].update(retreat=[[4], [], []]),
                       lambda t: t["columns"][-1].update(capt_a=[4]),
                       lambda t: t["columns"][-1].update(capt_d=[4]),
                       lambda t: t.update(loss=[60]),
                       lambda t: t.update(loss=[100]),
                       lambda t: t.update(gaps=[[0, "defend", 11, 66]])):
            args = fixture()
            change(args[2]["close"])
            saved = deepcopy(args)
            result = fight(*args)
            self.assertEqual(args, saved)
            self.assertEqual(result["losses"], {})
            self.assertFalse(result["engaged"])
            self.assertTrue(result["reason"].startswith("UNRESOLVED_"))
            self.assertEqual(result["report"]["phase"], "BLOCKED")
            with self.assertRaises(ValueError):
                battle_link.charges(result["report"], rates())

    def test_only_one_side_would_change_size(self):
        units, stats, data = fixture()
        stats["blue"]["maximum"] = 18
        result = fight(units, stats, data)
        self.assertEqual(result["losses"], {})
        self.assertIn("SIZE", result["reason"])

    def test_not_a_valid_duel(self):
        for patch in (dict(kind="hq"), dict(motor=True), dict(parent="blue"), dict(over=True),
                      dict(assigned="elsewhere"), dict(combat=False), dict(size="company"),
                      dict(trucks={"light": 1}), dict(stack=True), dict(side="AX"),
                      dict(at="site.AX"), dict(physical="face.AX")):
            units, stats, data = fixture()
            units["red"].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                battle_link.duel("red", "blue", units, stats, data)
        for patch in (dict(toe=0), dict(toe=True), dict(close=False), dict(defense="3"),
                      dict(ready=[1, 2, 3, False]), dict(maximum=21), dict(maximum=1),
                      dict(morale=7)):
            units, stats, data = fixture()
            stats["red"].update(patch)
            stats["blue"].update(morale=2)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                battle_link.duel("red", "blue", units, stats, data)

    def test_screen_or_unlisted_subordinate(self):
        for patch in (dict(), dict(at="far", assigned="red"), dict(at="far", parent="red")):
            units, stats, data = fixture()
            units["third"] = units["red"] | dict(physical="other") | patch
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                battle_link.duel("red", "blue", units, stats, data)

    def test_partial_encounter_and_bad_dice_rejected(self):
        duel = battle_link.duel("red", "blue", *fixture())
        with self.assertRaises(ValueError):
            battle_link.resolve(duel, lambda _: True)
        duel["assignments"]["red"] = [0, 3]
        with self.assertRaises(ValueError):
            battle_link.resolve(duel, lambda _: 2)

class IndependentCounter(unittest.TestCase):
    def test_no_organizational_module_for_unattached_battalions(self):
        self.assertFalse(hasattr(battle_link,"_org"))

    def test_cutoff_across_even_and_odd_strengths(self):
        for full in range(1,51):
            for before in range((full+1)//2,full+1):
                for due in range(before+1):
                    left = before-due
                    if left*2 >= full:
                        self.assertEqual(battle_link.remaining(full,before,due),left)
                    else:
                        reason = "SIZE" if left else "ELIMINATED"
                        with self.assertRaisesRegex(ValueError,"UNRESOLVED_BC_"+reason):
                            battle_link.remaining(full,before,due)
        for values in ((1,1,True),(4,3,-1),(7,5,6),(3,4,0)):
            with self.assertRaises(ValueError):
                battle_link.remaining(*values)
