"""Synthetic stop checks with a small invented three-face table."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from fractions import Fraction as F
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import wear
finally:
    sys.path.pop(0)


def fixture():
    return dict(
        faces=3, lower=[0, 6, 9, 14], single_ignore=20, hot=2,
        alternate=dict(percent=42, ratio="3/7"),
        bar=dict(recon=-2, truck=-1), bar_range=[-2, 3],
        rows=[
            [0,  [[11, 33], [11, 21], [11, 12], None]],
            [20, [None, [22, 31], [13, 21], [11, 12]]],
            [42, [None, [32, 33], [22, 32], [13, 23]]],
            [80, [None, None, [33, 33], [31, 33]]],
        ],
    )


class WearTests(unittest.TestCase):
    def setUp(self):
        self.rules = fixture()
        self.stock = wear.Stock("alpha", "rated", 0, 7)

    def stop(self, bp, dice=(), stock=None, weather="normal"):
        p = wear.plan(stock or self.stock, F(bp), self.rules, weather=weather)
        return wear.resolve(p, dice, self.rules)

    def test_gate_before_modifiers_and_exact_ceiling(self):
        boosted = replace(self.stock, bar=3)
        untouched = self.stop(5, stock=boosted, weather="hot")
        self.assertEqual(untouched, wear.Result(boosted, 0, 0))
        for bp, raw in [(F(5001, 1000), 1), (8, 1), (F(81, 10), 2),
                        (13, 2), (F(131, 10), 3), (10**12, 3)]:
            p = wear.plan(self.stock, F(bp), self.rules)
            self.assertEqual((p.raw, p.column, p.dice_count), (raw, raw, 2))

    def test_shifts_combine_before_clamping(self):
        recon = wear.Stock("b", "recon", -2, 7)
        truck = wear.Stock("c", "truck", -1, 7)
        for group, bp, weather, column in [(truck, 6, "normal", 0),
                                          (recon, 6, "hot", 1),
                                          (truck, 14, "hot", 3),
                                          (recon, 90, "normal", 1)]:
            p = wear.plan(group, F(bp), self.rules, weather=weather)
            self.assertEqual((p.column, p.dice_count), (column, 2 if column else 0))
        self.assertEqual(self.stop(6, stock=truck).stock.checked, 1)

    def test_both_sides_share_raw_column_history_until_close(self):
        first = self.stop(6, (1, 1))
        self.assertEqual(first.stock, replace(self.stock, checked=1))
        same = self.stop(8, stock=first.stock)
        self.assertEqual(same, first)
        later = self.stop(75, (3, 3), same.stock)
        self.assertEqual((later.stock.ready, later.broken, later.stock.checked), (1, 6, 3))
        self.assertEqual(self.stop(80, stock=later.stock).stock, later.stock)
        reset = wear.reset(later.stock)
        self.assertEqual(reset, replace(self.stock, ready=1))
        self.assertEqual(wear.plan(reset, F(6), self.rules).dice_count, 2)
        with self.assertRaises(ValueError):
            self.stop(8, stock=later.stock)

    def test_ordered_dice_and_whole_table(self):
        # Each sequence runs from the first die minimum to the last pair.
        for bp, expected in [
            (6, [0]*4 + [20]*3 + [42]*2),
            (9, [0]*2 + [20]*2 + [42]*4 + [80]),
            (14, [20]*2 + [42]*4 + [80]*3),
        ]:
            p = wear.plan(self.stock, F(bp), self.rules)
            for i, percent in enumerate(expected):
                dice = (i//3+1, i%3+1)
                result = wear.resolve(p, dice, self.rules)
                self.assertEqual(result.percent, percent)
                self.assertEqual(result.broken, {0: 0, 20: 2, 42: 3, 80: 6}[percent])
                self.assertEqual(result.broken + result.stock.ready, self.stock.ready)

    def test_single_point_exception_preserves_percentage(self):
        single = replace(self.stock, ready=1)
        ignored = self.stop(9, (1, 3), single)
        self.assertEqual((ignored.percent, ignored.broken, ignored.stock.ready), (20, 0, 1))
        lost = self.stop(9, (3, 1), single)
        self.assertEqual((lost.broken, lost.stock.ready), (1, 0))
        self.assertEqual(wear.reset(lost.stock).ready, 0)
        with self.assertRaises(ValueError):
            self.stop(14, (1, 1), lost.stock)

    def test_ambiguous_rounding_blocks_only_when_material(self):
        # ceil(19 * 42 / 100) differs from ceil(19 * 3 / 7).
        group = replace(self.stock, ready=19)
        with self.assertRaisesRegex(ValueError, "UNRESOLVED_WEAR_ROUNDING"):
            self.stop(9, (2, 2), group)
        self.assertEqual(self.stop(9, (1, 3), group).broken, 4)

    def test_invalid_dice_or_forged_plan(self):
        p = wear.plan(self.stock, F(6), self.rules)
        for dice in (None, [1, 2], (1,), (), (1, 2, 3), (1, False), (0, 1),
                     (1, 4), (2.0, 1)):
            with self.subTest(dice=dice), self.assertRaises(ValueError):
                wear.resolve(p, dice, self.rules)
        for change in (dict(raw=2), dict(column=True), dict(dice_count=0)):
            with self.assertRaises(ValueError):
                wear.resolve(replace(p, **change), (1, 1), self.rules)
        with self.assertRaises(ValueError):
            self.stop(1, (1, 1))
        with self.assertRaises(ValueError):
            self.stop(7, (1, 1), replace(self.stock, checked=1))

    def test_invalid_or_unresolved_inputs(self):
        for change in (dict(key=""), dict(kind="hq"), dict(kind="mixed"),
                       dict(kind="truck"), dict(bar=4), dict(bar=True),
                       dict(checked=0), dict(checked=-2), dict(checked=True),
                       dict(ready=-1), dict(ready=1.0)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.stop(6, (1, 1), replace(self.stock, **change))
        for bp in (1, 1.0, True, F(-1)):
            with self.assertRaises(ValueError):
                wear.plan(self.stock, bp, self.rules)
        for weather in ("rain", "sandstorm", "other", None):
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                self.stop(6, (1, 2), weather=weather)

    def test_malformed_table_fails_even_on_unused_columns(self):
        for change in (dict(faces=True), dict(lower=[0, 1, 1, 3]),
                       dict(alternate={"percent": 42, "ratio": "1/0"}),
                       dict(bar={}), dict(single_ignore=True), dict(hot=False),
                       dict(rows=[]), dict(bar_range=[2, -2])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                wear.plan(self.stock, F(6), self.rules | change)
        for span in ([12, 23], [21, 23], [13, 24], [13, 12], None, [True, 23]):
            altered = fixture()
            altered["rows"][2][1][-1] = span
            with self.subTest(span=span), self.assertRaises(ValueError):
                wear.plan(self.stock, F(6), altered)

    def test_pure_and_frozen(self):
        before = deepcopy(self.rules)
        p = wear.plan(self.stock, F(9), self.rules)
        result = wear.resolve(p, (3, 3), self.rules)
        self.assertEqual(result, wear.resolve(p, (3, 3), self.rules))
        self.assertEqual(self.rules, before)
        self.assertEqual(self.stock, wear.Stock("alpha", "rated", 0, 7))
        for obj, name in ((self.stock, "ready"), (p, "raw"), (result, "broken")):
            with self.assertRaises(FrozenInstanceError):
                setattr(obj, name, 42)
