"""Synthetic assignment and attachment histories with simultaneous updates."""
from copy import deepcopy
from itertools import permutations
import unittest

from land.hierarchy import descendants, snapshot, validate


def unit(level, at="p", assigned=None, attached=None, side="AX"):
    return dict(level=level, side=side, at=at, assigned=assigned, attached=attached,
                notes=["audit"])


def event(key, relation, before, after, time=None):
    return dict(time=[7, 2, 4, 8] if time is None else time, unit=key, relation=relation,
                before=before, after=after)


class HierarchyTests(unittest.TestCase):
    def setUp(self):
        self.units = {"d": unit("division"), "q": unit("division", "q"),
                      "h": unit("brigade", assigned="q", attached="d"),
                      "b": unit("battalion", assigned="h", attached="h"),
                      "c": unit("company", assigned="d", attached="b"),
                      "x": unit("division", "x", side="CW"),
                      "y": unit("company", "x", assigned="x", attached="x", side="CW")}
        self.events = [event("c", "attached", "b", "h"),
                       event("h", "assigned", "q", "d"),
                       event("c", "assigned", "d", "h")]
        self.at = [7, 2, 4, 8]

    def test_distinct_relations_and_transitive_members(self):
        validate(self.units)
        self.assertEqual(descendants(self.units, "d"), ["b", "c", "h"])
        self.assertEqual(descendants(self.units, "d", "assigned"), ["c"])
        self.assertEqual(descendants(self.units, "q", "assigned"), ["b", "h"])
        self.assertEqual(descendants(self.units, "x"), ["y"])
        self.assertEqual(descendants(self.units, "y"), [])
        for uid, field in [("z", "assigned"), ("x", "side"), ("h", None)]:
            with self.assertRaises(ValueError):
                descendants(self.units, uid, field)

    def test_rank_identity_location_and_side(self):
        for key, patch in [("h", {"attached":"q"}), ("d", {"assigned":"d"}),
                           ("d", {"assigned":"q"}), ("b", {"attached":"c"}),
                           ("b", {"assigned":"x"}), ("b", {"side":"zz"}),
                           ("b", {"attached":"missing"}), ("b", {"assigned":[]}),
                           ("c", {"level":"platoon"}), ("c", {"at":" "})]:
            with self.subTest(key=key, patch=patch), self.assertRaises(ValueError):
                validate(self.units | {key: self.units[key] | patch})
        for field in self.units["c"].keys() - {"notes"}:
            broken = deepcopy(self.units)
            del broken["c"][field]
            with self.assertRaises(ValueError):
                validate(broken)

    def test_same_time_is_atomic_and_order_independent(self):
        before = snapshot(self.units, self.events, [7, 2, 4, 7])
        self.assertEqual(before, self.units)
        after = deepcopy(self.units)
        after["c"].update(assigned="h", attached="h")
        after["h"]["assigned"] = "d"
        for order in permutations(self.events):
            self.assertEqual(snapshot(self.units, list(order), self.at), after)

    def test_serial_window_and_stage_boundaries(self):
        later = [[7, 2, 4, 9], [7, 2, 5, 1], [7, 3, 1, 1], [8, 1, 1, 1]]
        changes = [("h", None), (None, "d"), ("d", "h"), ("h", "b")]
        history = self.events + [event("c", "attached", a, b, t)
                                 for t, (a, b) in zip(later, changes)]
        original = deepcopy((self.units, history))
        for t, (_, parent) in zip(later, changes):
            projected = snapshot(self.units, history, t)
            self.assertEqual(projected["c"]["attached"], parent)
            projected["b"]["notes"].clear()
        self.assertEqual((self.units, history), original)

    def test_invalid_batches_and_inconsistent_later_rows(self):
        original = deepcopy(self.units)
        missing = self.events[0].copy()
        del missing["before"]
        for row in (missing, self.events[0], event("c", "attached", "h", "b"),
                    event("b", "attached", "d", None), event("z", "assigned", None, "d"),
                    event("b", "assigned", "h", "h"), event("b", "assigned", "h", "x"),
                    event("b", "attached", "h", "q"), event("b", "side", "AX", "CW"),
                    event("b", "assigned", "h", None, [7, 2, 4, 7]),
                    event("c", "assigned", "d", None, [8, 1, 1, 1])):
            with self.subTest(row=row), self.assertRaises(ValueError):
                snapshot(self.units, self.events + [row], self.at)
            self.assertEqual(self.units, original)

    def test_time_shape_and_campaign_bounds(self):
        self.assertEqual(snapshot(self.units, [], [111, 3, 7, 1]), self.units)
        for bad in ([112, 1, 1, 1], [7, 4, 1, 1], [7, 1, True, 2], [7, 1, 1, 0],
                    [7, 1, 1], [7, 1, 1, 1, 1], (7, 1, 1, 1), None):
            with self.assertRaises(ValueError):
                snapshot(self.units, self.events, bad)
            with self.assertRaises(ValueError):
                snapshot(self.units, [self.events[0] | {"time":bad}], self.at)
