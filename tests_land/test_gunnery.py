"""AK point-based fire on a toy three-face chart."""
from copy import deepcopy
from itertools import product
import unittest

from land.gunnery import allocate, anti, barrage


def guns():
    return dict(faces=3, divisor=7,
                columns=[[1, 3, [[11, 13, "NONE"], [21, 33, "PIN"]]],
                         [4, 8, [[11, 33, "PIN"]]]])


def armor():
    return dict(faces=3, divisor=8, zero_raw_max=2, phasing_shift=-1,
                rows=[[11, 13, [0, 2, 3]], [21, 23, [1, 4, 7]], [31, 33, [2, 8, 9]]])


class Gunnery(unittest.TestCase):
    def test_dice_are_ordered_and_barrage_is_bounded(self):
        table = guns()
        self.assertEqual(barrage(table, 21, [1, 3]), "NONE")
        self.assertEqual(barrage(table, 21, [3, 1]), "PIN")
        self.assertEqual(barrage(table, 28, [1, 3]), "PIN")
        for raw in (20, 63):
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                barrage(table, raw, [1, 2])
        self.assertEqual(table, guns())

    def test_floor_shift_zero_band_and_saturation(self):
        table = armor()
        self.assertEqual(anti(table, 2, [2, 1], False), 1)
        self.assertEqual(anti(table, 2, [1, 2], True), 0)
        self.assertEqual(anti(table, 11, [2, 3], True), 2)
        self.assertEqual(anti(table, 12, [2, 3], False), 7)
        self.assertEqual(anti(table, 90, [3, 1], True), 7)
        for raw in (3, 4):
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                anti(table, raw, [2, 1], False)
        self.assertEqual(table, armor())

    def test_missing_or_ambiguous_cell_is_blocked(self):
        for bands in ([[11, 33, "unsupported"]], [[11, 22, "NONE"]],
                      [[11, 33, "PIN"], [23, 33, "NONE"]]):
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                barrage(guns() | {"columns": [[1, 2, bands]]}, 7, [3, 3])
        for rows in ([[11, 12, [0]]], [[11, 33, [0, None]]],
                     [[11, 33, [0]], [32, 33, [1]]]):
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                anti(armor() | {"rows": rows}, 8, [3, 3], False)

    def test_strict_numeric_types(self):
        for dice in ([True, 1], [1, 4], [0, 1], [1], (1, 1)):
            with self.assertRaises(ValueError):
                barrage(guns(), 7, dice)
            with self.assertRaises(ValueError):
                anti(armor(), 5, dice, False)
        with self.assertRaises(ValueError):
            anti(armor(), 8, [1, 1], 1)
        for raw in (True, 0, -1, "7"):
            with self.assertRaises(ValueError):
                barrage(guns(), raw, [1, 1])

    def test_loss_menu_matches_every_irredundant_choice(self):
        targets = {"u": [3, 2], "j": [2, 5], "z": [2, 3]}
        initial = deepcopy(targets)
        for points in range(30):
            accepted = []
            need = min(points, sum(n * r for n, r in targets.values()))
            for x, y, z in product(range(4), range(3), range(3)):
                credit = 2*x + 5*y + 3*z
                if credit >= need and all(not n or credit-r < need
                                          for n, r in [(x, 2), (y, 5), (z, 3)]):
                    accepted.append({"u": x, "j": y, "z": z})
            result = allocate(points, targets)
            self.assertCountEqual(result, accepted)
            self.assertEqual(result, allocate(points, dict(reversed(list(targets.items())))))
        self.assertEqual(targets, initial)
        self.assertEqual(allocate(83, {}), [{}])

    def test_invalid_allocation_and_search_limit(self):
        for row in ([1, 0], [False, 2], [1, 2, 3], [-1, 2], [1, True]):
            with self.assertRaises(ValueError):
                allocate(1, {"j": row})
        with self.assertRaises(ValueError):
            allocate(True, {})
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            allocate(13, {str(i): [1, 1] for i in range(26)})
