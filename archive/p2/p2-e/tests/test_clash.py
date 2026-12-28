"""Invented bands, sizes and cutoffs, independent of the sealed readings."""
from dataclasses import FrozenInstanceError, replace
from copy import deepcopy
from pathlib import Path
import sys
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
try:
    import clash
finally:
    sys.path.pop(0)


def invented():
    bounds = [(None, -5), (-4, -2), (-1, -1), (0, 0), (1, 1), (2, 4), (5, 6)]
    bands = [
        dict(lo=lo, hi=hi, attack=[24, 45, 66], defend=[12, 32, 66],
             capt_a=[4], capt_d=[2], engage=[6, 12], retreat=[[5], [9], [10]])
        for lo, hi in bounds
    ]
    return dict(divisor=8, ratio=3, shift=2, dp_percent=35, dp=4, prisoners=[9, 15, 27, 41, 62, 83],
                sizes=[["brigade", "battalion", 1], ["division", "brigade2", 2],
                       ["division", "brigade3", 1]], loss=[45, 15, 0], columns=bands,
                correction=dict(id="SEP-034-1", column=2, loss=15, printed=11, corrected=13),
                gaps=[])


def extension():
    sample = invented()["columns"][-1]
    return dict(refs=["fixture"], columns=[
        dict(deepcopy(sample), lo=lo, hi=hi, attack=[0, 13, 66], defend=[31, 66, 0],
             engage=[], capt_a=[], retreat=[[6], [7], [8]])
        for lo, hi in ((7, 8), (9, 11), (12, None))
    ])


class ClashTests(unittest.TestCase):
    def setUp(self):
        self.t = invented()
        self.equal = clash.calculate(11, 11, "battalion", "battalion", self.t)

    def calc(self, a, d, x="battalion", y="battalion"):
        return clash.calculate(a, d, x, y, self.t)

    def roll(self, a, b, *, diff=None, **options):
        return clash.resolve(diff or self.equal, a, b, self.t, **options)

    def test_both_small_then_half_up_on_the_totals(self):
        for a, d, x, y in [(3, 5, 3, 5), (4, 8, 1, 1), (8, 3, 1, 0), (11, 12, 1, 2),
                           (12, 11, 2, 1)]:
            result = self.calc(a, d)
            self.assertEqual((result.actual_a, result.actual_d, result.basic), (x, y, x-y))

    def test_shift_counts_columns_and_combines_size_with_raw_ratio(self):
        normal = self.calc(16, 6)
        self.assertEqual((normal.basic, normal.ratio, normal.final), (1, 0, 1))
        x = self.calc(18, 6, "battalion", "brigade")
        self.assertEqual((x.basic, x.ratio, x.size, x.final), (1, 2, -1, 2))
        y = self.calc(6, 18, "brigade", "battalion")
        self.assertEqual((y.basic, y.ratio, y.size, y.final), (-1, -2, 1, -2))
        self.assertEqual(self.calc(18, 6).final, 5)
        self.assertEqual(self.calc(6, 18).final, -5)
        self.assertEqual(self.calc(12, 12, "brigade3", "division").size, -1)
        self.assertEqual(self.calc(12, 12, "brigade2", "division").size, -2)
        with self.assertRaises(FrozenInstanceError):
            y.size = 0

    def test_signed_morale_changes_column_after_other_adjustments(self):
        x = clash.calculate(16, 6, "battalion", "brigade", self.t, morale=-2)
        self.assertEqual((x.basic, x.size, x.morale, x.final), (1, -1, -2, -2))
        y = clash.calculate(16, 6, "battalion", "brigade", self.t, morale=2)
        self.assertEqual(y.final, 2)
        self.assertEqual(self.roll((3, 2), (4, 2), diff=y),
                         clash.read(y.column, (3, 2), (4, 2), self.t))
        with self.assertRaises(ValueError):
            clash.calculate(1, 1, "company", "company", self.t, morale=False)

    def test_no_guessing_above_table_or_missing_size(self):
        for args in ((0, 2), (2, 0), (True, 4), (2.0, 1), (90, 2), (22, 6),
                     (2, 2, "brigade", "division"), (2, 2, "x", "x")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.calc(*args)
        self.assertEqual(self.calc(1, 90).final, -5)

    def test_extended_table_shifts_and_open_right_boundary(self):
        extra = extension()
        t = clash.extend(self.t, extra)
        self.assertEqual(t["columns"], self.t["columns"] + extra["columns"])
        x = clash.calculate(22, 6, "company", "company", t)
        self.assertEqual((x.column, x.final), (7, 7))
        for a in (90, 900):
            end = clash.calculate(a, 2, "battalion", "battalion", t, morale=5)
            self.assertEqual((end.column, end.final), (9, 12))
            self.assertEqual(clash.resolve(end, (5, 5), (4, 4), t),
                             clash.Result(0, 15, False, False, False, 3))
        back = clash.calculate(900, 2, "company", "company", t, morale=-3)
        self.assertEqual(back.final, 9)
        t["columns"][0]["engage"].clear()
        t["columns"][-1]["capt_d"].clear()
        self.assertEqual(self.t, invented())
        self.assertEqual(extra, extension())

    def test_reject_incomplete_or_invalid_extensions(self):
        first, second, last = extension()["columns"]
        for rows in ([], [first, last], [first, first, last], [first, second],
                     [dict(first, lo=8), second, last], [first, second, dict(last, hi=16)],
                     [first, dict(second, hi=None), last], [first, second, dict(last, defend=[])],
                     [first, second, dict(last, retreat=[[4], [4], []])]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                clash.extend(self.t, dict(refs=["fixture"], columns=rows))
        with self.assertRaises(ValueError):
            clash.extend(clash.extend(self.t, extension()), extension())

    def test_each_ordered_pair_drives_its_own_sum_and_percentage(self):
        x = self.roll((2, 4), (1, 1))
        y = self.roll((4, 2), (1, 1))
        self.assertEqual((x.loss_a, y.loss_a, x.loss_d, y.loss_d), (45, 15, 45, 45))
        self.assertTrue(x.engaged and y.engaged and x.capt_d)
        self.assertFalse(x.capt_a)
        z = self.roll((1, 3), (3, 2))
        self.assertTrue(z.capt_a)
        self.assertFalse(z.capt_d)
        self.assertEqual((z.loss_d, z.retreat), (15, 1))
        self.assertEqual(self.roll((1, 3), (2, 3)).loss_d, 15)
        self.assertEqual(self.roll((1, 3), (4, 1)).loss_d, 0)

    def test_retreat_beats_engagement_even_on_zero_loss(self):
        for pair, distance in [((4, 1), 1), ((6, 3), 2), ((4, 6), 3), ((6, 6), 0)]:
            x = self.roll((6, 6), pair)
            self.assertEqual((x.loss_a, x.loss_d, x.retreat, x.engaged), (0, 0, distance, not distance))

    def test_correction_requires_explicit_private_choice_and_no_interpolated_cells(self):
        diff = self.calc(18, 6, "battalion", "brigade")
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            self.roll((6, 6), (1, 2), diff=diff)
        self.assertEqual(self.roll((6, 6), (1, 2), diff=diff, corrected=True).loss_d, 45)
        self.assertEqual(self.roll((6, 6), (1, 3), diff=diff).loss_d, 15)
        self.t["gaps"] = [[0, "defend", 26, 31]]
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            self.roll((6, 6), (3, 1), corrected=True)

    def test_percent_ceiling_and_post_loss_threshold(self):
        self.assertEqual(clash.captured(0, 6, self.t), 0)
        self.assertEqual(clash.captured(9, 3, self.t), 3)
        self.assertEqual(clash.dp(7, 20, self.t), 4)
        self.assertEqual(clash.dp(6, 20, self.t), 0)
        # Defending losses may include counters which were withheld.
        self.assertEqual(clash.dp(5, 2, self.t), 4)
        for bad in (0, True, 1.0, 7, -1):
            with self.assertRaises(ValueError):
                clash.captured(1, bad, self.t)
        with self.assertRaises(ValueError):
            clash.dp(3, 0, self.t)

    def test_malformed_pairs_and_invalid_index(self):
        for pair in ((True, 2), (0, 3), (7, 1), (1.0, 2), [1, 2], (1,), (1, 2, 3)):
            with self.assertRaises(ValueError):
                self.roll(pair, (1, 1))
        with self.assertRaises(ValueError):
            self.roll((1, 1), (1, 1), diff=replace(self.equal, column=-1))
        with self.assertRaises(ValueError):
            self.roll((1, 1), (1, 1), diff=replace(self.equal, final=3))
        with self.assertRaises(ValueError):
            self.roll((1, 1), (1, 1), diff=replace(self.equal, actual_a=True))
        with self.assertRaises(ValueError):
            self.roll((1, 1), (1, 1), corrected=1)
        with self.assertRaises(ValueError):
            clash.read(-1, (1, 1), (2, 3), self.t)
        self.t["columns"][3]["defend"][-1] = 65
        with self.assertRaises(ValueError):
            self.roll((1, 1), (6, 6))
