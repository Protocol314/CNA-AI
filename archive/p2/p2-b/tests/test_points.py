"""Synthetic witnesses for a single operations-stage ledger."""

import sys
import unittest
from dataclasses import FrozenInstanceError, replace
from fractions import Fraction as F
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from points import (
        Account, aggregate, allowance, close, formation_allowance,
        incapacitated, recover, spend, surrender, validate_activity,
    )
finally:
    sys.path.pop(0)


def rules():
    return dict(bonus_limit=7, collapse=-13, idle_gain=4, vacate_gain=2, static_cpa=8)


class SpendingTests(unittest.TestCase):
    def setUp(self):
        self.r = rules()

    def test_immutable_os_balance_and_incremental_excess(self):
        original = Account(7, -2)
        with self.assertRaises(FrozenInstanceError):
            original.spent = F(1)
        early = spend(original, F(9, 2), self.r)
        at_limit = spend(early, F(5, 2), self.r, movement=False)
        over = spend(at_limit, F(2), self.r)
        later = spend(over, F(1), self.r, movement=False)
        self.assertEqual(original, Account(7, -2))
        self.assertEqual(early, Account(7, -2, F(9, 2)))
        self.assertEqual(at_limit, Account(7, -2, F(7)))
        self.assertEqual(over, Account(7, -4, F(9)))
        self.assertEqual(later, Account(7, -5, F(10)))
        self.assertEqual(close(later, self.r), Account(7, -5))
        self.assertEqual(spend(later, F(), self.r), later)

    def test_fractional_overage_cannot_be_silently_rounded(self):
        before = Account(7, -2, F(13, 2))
        with self.assertRaisesRegex(ValueError, "^UNRESOLVED_FRACTIONAL_DP$"):
            spend(before, F(1), self.r)
        self.assertEqual(spend(before, F(3, 2), self.r), Account(7, -3, F(8)))
        self.assertEqual(before.spent, F(13, 2))

    def test_account_types(self):
        for invalid in (dict(cpa=False), dict(cpa=-1), dict(cohesion=True),
                        dict(cohesion=F(1)), dict(training=0), dict(spent=1.0),
                        dict(spent=F(-1))):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                replace(Account(7), **invalid)
        for cost in (True, F(-1), 0.5, "1", None):
            with self.assertRaises(ValueError):
                spend(Account(7), cost, self.r)

    def test_no_rule_fallback(self):
        for key in self.r:
            missing = self.r.copy()
            del missing[key]
            for invalid in (missing, dict(self.r, **{key: False}),
                            dict(self.r, **{key: 1.0}), dict(self.r, **{key: 0})):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    spend(Account(7), F(1), invalid)
        with self.assertRaises(ValueError):
            close(Account(7, 8), self.r)

    def test_stationary_and_transported(self):
        stationary = Account(0)
        self.assertEqual(allowance(stationary, self.r, movement=False), 8)
        self.assertEqual(allowance(stationary, self.r), 0)
        with self.assertRaises(ValueError):
            spend(stationary, F(1), self.r)
        self.assertEqual(spend(stationary, F(9), self.r, movement=False), Account(0, -1, F(9)))
        self.assertEqual(allowance(stationary, self.r, transport_cpa=14), 14)
        self.assertEqual(allowance(Account(7), self.r, transport_cpa=4), 4)
        for value in (False, -1, 0, F(9)):
            with self.assertRaises(ValueError):
                allowance(stationary, self.r, transport_cpa=value)

    def test_formation_minimum_uses_allowance_not_remaining(self):
        group = [Account(11, spent=F(8)), Account(9), Account(0)]
        self.assertEqual(formation_allowance(group, self.r), 0)
        self.assertEqual(formation_allowance(iter(group), self.r, movement=False), 8)
        self.assertEqual(formation_allowance(group[:2], self.r), 9)
        with self.assertRaises(ValueError):
            formation_allowance([], self.r)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.r = rules()

    def test_idle_boundary_does_not_erase_positive_cohesion(self):
        for start, expected in ((-6, -2), (-4, 0), (-1, 0), (0, 0), (3, 3)):
            with self.subTest(start=start):
                self.assertEqual(close(Account(7, start), self.r), Account(7, expected))
        self.assertEqual(close(Account(7, -6, F(1, 4)), self.r), Account(7, -6))

    def test_training_persists_and_excludes_idle_only(self):
        trainee = Account(7, -6, training=True)
        self.assertEqual(close(trainee, self.r), trainee)
        busy = replace(trainee, spent=F(1))
        self.assertEqual(close(busy, self.r), trainee)
        self.assertEqual(recover(busy, self.r, vacated=True), replace(busy, cohesion=-4))

    def test_vacating_is_an_event_not_a_stage_reset(self):
        acc = Account(7, 6, F(2))
        self.assertEqual(recover(acc, self.r), acc)
        self.assertEqual(recover(acc, self.r, vacated=True), Account(7, 7, F(2)))
        with self.assertRaises(ValueError):
            recover(acc, self.r, vacated=1)

    def test_collapse_crossing_does_not_clamp(self):
        acc = Account(7, -12, F(7))
        self.assertFalse(incapacitated(acc, self.r))
        self.assertFalse(surrender(acc, self.r, enemy_entered_adjacent=True))
        for cost in (1, 3):
            after = spend(acc, F(cost), self.r)
            self.assertEqual(after.cohesion, -12 - cost)
            self.assertTrue(incapacitated(after, self.r))
            self.assertFalse(surrender(after, self.r, enemy_entered_adjacent=False))
            self.assertTrue(surrender(after, self.r, enemy_entered_adjacent=True))
            for kind in ("MOVE", "ATTACK", "DEFEND"):
                with self.assertRaises(ValueError):
                    validate_activity(after, self.r, kind)
            with self.assertRaises(ValueError):
                spend(after, F(1), self.r)
            self.assertIsNone(validate_activity(after, self.r, "CONSUME"))

    def test_mixed_size_and_nested_ties(self):
        a, b = Account(7, -7), Account(7, 1)
        self.assertEqual(aggregate([(1, a), (3, b)]), 1)
        self.assertEqual(aggregate([(2, a), (2, b)]), -3)
        lower = aggregate([(2, a), (2, b), (2, -2)])
        self.assertEqual(lower, -3)
        self.assertEqual(aggregate([(4, lower), (4, b), (1, a)]), -1)
        self.assertEqual(aggregate([(0, 2), (0, 1), (0, 1)]), 1)
        self.assertEqual(a.cohesion, -7)

    def test_ambiguous_half_and_invalid_groups(self):
        for members in ([(2, 1), (2, 2)], [(2, -2), (2, -1)]):
            with self.assertRaisesRegex(ValueError, "UNRESOLVED_"):
                aggregate(members)
        for members in ([], [(True, 1)], [(-1, 4)], [(1, True)], [(2, 3), (0, None)]):
            with self.assertRaises(ValueError):
                aggregate(members)
