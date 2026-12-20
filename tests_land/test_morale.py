"""Invented small dice bands for the morale and surrender boundary."""
from copy import deepcopy
from itertools import product
import unittest

from land.morale import adjudicate, collapse, raw, resolve


class MoraleTest(unittest.TestCase):
    def setUp(self):
        self.rules = dict(faces=4, min_morale=-2, max_morale=2, low_row=-9,
                          high_row=5, surrender_row=-2, forced_row=-5,
                          ratio=4, fallback=-7)
        self.table = {"5": [[44, 9]], "0": [[14, 7], [23, -6], [44, 1]],
                      "-1": [[21, None], [44, -5]], "-2": [[44, None]],
                      "-5": [[13, 1], [44, None]]}

    def judge(self, level, base=0, pair=(4, 4), **overrides):
        return adjudicate(self.table, base=base, cohesion=level, dice=list(pair),
                          rules=self.rules | overrides)

    def test_ordered_dice_and_edge_of_each_band(self):
        expected = [7] * 4 + [-6] * 3 + [1] * 9
        self.assertEqual([raw(self.table, 0, list(d), 4)
                          for d in product(range(1, 5), repeat=2)], expected)
        self.assertIsNone(raw(self.table, -1, [2, 1], 4))
        self.assertIsNone(raw(self.table, -5, [1, 4], 4))

    def test_raw_does_not_infer_unread_cells(self):
        for row in ([], [[11, 4]], [[40, 1], [44, 1]], [[44, 1], [44, 0]],
                    [[31, 2], [23, 1], [44, 0]], [[44, False]], [[44]], "bad"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                raw({"0": row}, 0, [1, 1], 4)
        with self.assertRaisesRegex(ValueError, "UNRESOLVED_MORALE_ROW"):
            self.judge(4)
        with self.assertRaisesRegex(ValueError, "UNRESOLVED_MORALE_GAP"):
            self.judge(-1, pair=(2, 1))

    def test_cap_after_addition_and_high_row(self):
        self.assertEqual(self.judge(0, 1, (2, 1)),
                         dict(shift=-6, rating=-2, surrender=False))
        self.assertEqual(self.judge(12, -2), dict(shift=9, rating=2, surrender=False))
        self.assertEqual(self.judge(0, -2)["rating"], -1)

    def test_certain_and_conditional_surrender(self):
        for level, base in [(-10, 2), (-9, 2), (-5, 1), (-2, 0), (-2, -1)]:
            self.assertEqual(self.judge(level, base), dict(rating=0, shift=0, surrender=True))
        self.assertFalse(self.judge(-5, 2, (1, 3))["surrender"])
        self.assertTrue(self.judge(-2, 1, defending=True, enemy=20, own=5)["surrender"])
        self.assertEqual(self.judge(-2, 1, defending=True, enemy=19, own=5),
                         dict(rating=-2, shift=-7, surrender=False))
        for rules in [{}, dict(defending=False, enemy=20, own=5), dict(defending=True)]:
            with self.assertRaisesRegex(ValueError, "UNRESOLVED_SURRENDER_RATIO"):
                self.judge(-2, 1, **rules)

    def test_dual_surrender_excludes_combat_and_capture(self):
        capitulation = self.judge(-2)
        low, high = self.judge(0, -2), self.judge(0, 1)
        before = deepcopy((capitulation, low, high, self.table))
        self.assertEqual(resolve(low, high), dict(assault=True, engaged=False,
                                                  surrendered="", shift=-3))
        self.assertEqual(resolve(capitulation, capitulation),
                         dict(assault=False, engaged=True, surrendered="", shift=0))
        self.assertEqual(resolve(capitulation, low)["surrendered"], "ATTACKER")
        self.assertEqual(resolve(low, capitulation)["surrendered"], "DEFENDER")
        self.assertEqual((capitulation, low, high, self.table), before)

    def test_incapacity_needs_new_entry(self):
        self.assertFalse(collapse(-21, -20, False))
        self.assertFalse(collapse(-19, -20, True))
        self.assertTrue(collapse(-20, -20, True))
        self.assertTrue(collapse(-21, -20, True))

    def test_strict_inputs(self):
        for check in (lambda: self.judge(0, False), lambda: self.judge(0, 5),
                      lambda: self.judge(True), lambda: self.judge(0, pair=(2, True)),
                      lambda: self.judge(-10, pair=(0, 1)), lambda: self.judge(0, faces=10),
                      lambda: self.judge(0, forced_row=5), lambda: self.judge(0, ratio=True),
                      lambda: self.judge(-2, 1, defending=True, enemy=7, own=0),
                      lambda: self.judge(0, high_row=True), lambda: collapse(0, -20, 1),
                      lambda: resolve({}, {}), lambda: resolve(self.judge(-2) | {"shift": 5},
                                                               self.judge(0))):
            with self.assertRaises(ValueError):
                check()
