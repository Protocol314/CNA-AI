"""AL. Synthetic allocation ledgers on a small fan of adjacent fronts."""
from copy import deepcopy
from itertools import product
import unittest

from land.fronts import partition


def unit(side, origin, **changes):
    return dict(side=side, origin=origin, steps=4, close=3, anti=0, armor=0,
                role="line", gun=0, pinned=False, arrived=False) | changes


def force():
    return {"a": unit("AX", "left", anti=5, armor=2, role="armor"),
            "b": unit("AX", "right"),
            "u": unit("CW", "near", anti=1),
            "v": unit("CW", "far"), "g": unit("CW", "near", pinned=True),
            "h": unit("CW", "near", arrived=True, armor=1, role="armor")}


EDGES = [["left", "near"], ["near", "right"], ["left", "far"], ["near", "far"]]
SHARES = [["a", "near", 1, 1], ["a", "far", 0, 1], ["b", "near", 0, 3],
          ["u", "near", 1, 2]]


class Fronts(unittest.TestCase):
    def test_fan_and_all_defensive_accounts(self):
        units, links, shares = force(), deepcopy(EDGES), deepcopy(SHARES)
        result = partition(units, "AX", links, shares)
        self.assertEqual(result, {
            "far": {"a": [0, 1, 0], "v": [0, 0, 4]},
            "near": {"a": [1, 1, 0], "b": [0, 3, 0], "u": [1, 2, 1],
                     "g": [0, 0, 4], "h": [0, 0, 4]}})
        self.assertEqual(list(result), ["far", "near"])
        self.assertEqual(result, partition(units, "AX", [p[::-1] for p in links], shares[::-1]))
        result["near"]["a"][0] = 0
        self.assertEqual((units, links, shares), (force(), EDGES, SHARES))

    def test_same_rules_for_other_active_side(self):
        units = force()
        for v in units.values():
            v["side"] = "CW" if v["side"] == "AX" else "AX"
        self.assertEqual(partition(units, "CW", EDGES, SHARES), partition(force(), "AX", EDGES, SHARES))

    def test_fan_and_reach_are_independent_checks(self):
        for edges in (EDGES[:-1], EDGES[1:], EDGES + [["near", "left"]], [["near", "near"]]):
            with self.assertRaises(ValueError):
                partition(force(), "AX", edges, SHARES)
        # No CLOSE fan links are needed for two distinct attackers.
        result = partition(force(), "AX", EDGES[:-1],
                           [["a", "far", 0, 1], ["b", "near", 0, 1]])
        self.assertEqual(set(result), {"near", "far"})
        # An ANTI-only share must be adjacent to its own origin. It does not
        # count as a second close assault by the same counter.
        result = partition(force(), "AX", EDGES[:-1],
                           [["a", "far", 0, 1], ["b", "near", 0, 1], ["a", "near", 2, 0]])
        self.assertEqual(result["near"]["a"], [2, 0, 0])

    def test_missing_close_and_unattacked_defender(self):
        for shares in ([], [["a", "near", 1, 0]], [["u", "near", 0, 2]],
                       [["a", "far", 0, 1], ["u", "near", 0, 2]],
                       [["a", "near", 0, 1], ["a", "far", 1, 0]]):
            with self.assertRaises(ValueError):
                partition(force(), "AX", EDGES, shares)

    def test_reject_illegal_shares_and_roles(self):
        ready = force() | {"cover": unit("AX", "right")}
        for row, error in [
            (["v", "near", 0, 2], "AL_DEFENSE_HEX"), (["b", "far", 0, 1], "AL_ATTACK_EDGE"),
            (["h", "near", 0, 1], "AL_UNAVAILABLE"), (["g", "near", 0, 1], "AL_UNAVAILABLE"),
            (["a", "left", 0, 1], "AL_SHARE"), (["a", "void", 0, 1], "AL_SHARE"),
            (["b", "near", 1, 0], "AL_RATING"), (["a", "near", 0, 0], "AL_SHARE"),
            (["a", "near", False, 1], "AL_SHARE"), (["a", "near", 0, -1], "AL_SHARE"),
            (["a", "near", 3, 1], "AL_STEPS"), (["unknown", "near", 0, 1], "AL_SHARE"),
        ]:
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, error):
                partition(ready, "AX", EDGES, [["a", "far", 0, 1], row, ["cover", "near", 0, 1]])
        with self.assertRaises(ValueError):
            partition(force(), "AX", EDGES, SHARES + [SHARES[0]])
        for change in (dict(pinned=True), dict(origin="near"), dict(steps=True),
                       dict(anti=0), dict(close=0), dict(role="rear"), dict(side="other")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                units = force()
                units["a"].update(change)
                partition(units, "AX", EDGES, SHARES)

    def test_exhaustive_split_budget(self):
        for aa, ac, ba, bc in product(range(5), repeat=4):
            shares = [["a", "near", aa, ac], ["a", "far", ba, bc]]
            if ac and bc and aa + ac + ba + bc <= 4:
                result = partition(force(), "AX", EDGES, shares)
                self.assertEqual(result["near"]["a"], [aa, ac, 0])
                self.assertEqual(result["far"]["a"], [ba, bc, 0])
            else:
                with self.assertRaises(ValueError):
                    partition(force(), "AX", EDGES, shares)
