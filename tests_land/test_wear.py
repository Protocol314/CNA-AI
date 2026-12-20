"""AF stop checks with an invented three-column, two-face wear chart."""
from copy import deepcopy
from itertools import product
import unittest

from land.wear import apportion, stop


def table():
    return dict(faces=2, lower=[0, 8, 15], bar={"truck": -1, "recon": 0},
                bar_range=[-3, 4], hot=1, single_ignore=12,
                alternate=dict(percent=40, ratio="2/5"), sand_share="2/3", sand_shift=1,
                rows=[[0, [[11, 22], [11, 11], None]],
                      [12, [None, [12, 12], [11, 11]]],
                      [40, [None, [21, 22], [12, 21]]],
                      [80, [None, None, [22, 22]]]])


def stock(**overrides):
    return dict(unit="carrier", nation="V", model="heavy", kind="truck", ready=5,
                bar=-1, bp="0", checked=-1) | overrides


def leg(**overrides):
    return dict(cp=3, bp=8, road=False, weather="normal") | overrides


def no_dice(faces):
    raise AssertionError("no draw expected")


class Wear(unittest.TestCase):
    def test_ties_and_empty_buckets(self):
        self.assertEqual(apportion({"b": 1, "a": 1, "c": 0}, 1),
                         [{"a": 1, "b": 0, "c": 0}, {"a": 0, "b": 1, "c": 0}])
        self.assertEqual(apportion({"one": 6, "two": 3}, 3), [{"one": 2, "two": 1}])
        self.assertEqual(apportion({"one": 0}, 0), [{"one": 0}])
        self.assertEqual(apportion({}, 0), [{}])

    def test_integer_distribution_matches_minimum_squared_error(self):
        for sizes in product(range(4), repeat=3):
            total = sum(sizes)
            counts = dict(zip("abc", sizes))
            for n in range(total + 1):
                choices = [p for p in product(*(range(v + 1) for v in sizes)) if sum(p) == n]
                scores = {p: sum((m*total - n*v)**2 for v, m in zip(sizes, p))
                          for p in choices}
                expected = {p for p in choices if scores[p] == min(scores.values())}
                actual = {tuple(d.values()) for d in apportion(counts, n)}
                self.assertEqual(actual, expected)

    def test_invalid_count_and_combinatorial_limit(self):
        for counts, n in [({"x": True}, 1), ({"x": 1}, True), ({"x": 2}, 3),
                          ({"a": -1}, 0), ({"": 1}, 0), ({}, 1), ([], 0)]:
            with self.assertRaises(ValueError):
                apportion(counts, n)
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            apportion({str(i): 1 for i in range(24)}, 12)

    def test_stop_is_pure_and_column_recheck_uses_unshifted_bp(self):
        s = {"x": stock()}
        original = deepcopy(s)
        after, checks = stop(s, [leg()], table(), no_dice)
        self.assertEqual(s, original)
        self.assertEqual((checks, after["x"]["checked"]), ([], 1))
        after, checks = stop(after, [leg(bp="1/2", weather="hot")], table(), no_dice)
        self.assertEqual((checks, after["x"]["bp"]), ([], "17/2"))
        after, checks = stop(after, [leg(bp=6)], table(), lambda _: 2)
        self.assertEqual((checks[0]["column"], checks[0]["choices"]), (1, [{"x": 2}]))
        self.assertEqual(after["x"]["ready"], 5)

    def test_weather_and_ordered_dice(self):
        s = {"x": stock(ready=1)}
        for legs in ([leg(weather="hot")],
                     [leg(weather="rain", road=True, track=15)],
                     [leg(weather="sand", cp=4), leg(cp=2, bp=0)]):
            dice = iter([1, 2])
            out, checks = stop(s, legs, table(), lambda _: next(dice))
            self.assertEqual(checks[0]["choices"], [{"x": 0}])
            self.assertEqual((checks[0]["percent"], checks[0]["dice"]), (12, [1, 2]))
        self.assertEqual(stop(s, [leg(weather="sand", cp=1), leg(cp=3, bp=0)],
                              table(), no_dice)[1], [])
        self.assertEqual(stop(s, [leg(weather="hot", bp=3)], table(), no_dice)[1], [])

    def test_mixed_types_and_independent_units(self):
        fleet = {"v": stock(model="light", ready=3), "w": stock(ready=3, nation="W"),
                 "x": stock(kind="tank", bar=1, model="T", unit="t"),
                 "y": stock(kind="sp", bar=1, model="S", unit="s"),
                 "z": stock(kind="tank", bar=0, model="Z", unit="z")}
        out, checks = stop(fleet, [leg(weather="hot")], table(), lambda _: 2)
        self.assertEqual(len(checks), 3)
        groups = {tuple(c["choices"][0]): c for c in checks}
        self.assertEqual(groups["v", "w"]["choices"], [{"v": 2, "w": 1}, {"v": 1, "w": 2}])
        self.assertEqual(groups["x", "y"]["choices"], [{"x": 4, "y": 4}])
        self.assertEqual(out["w"]["nation"], "W")

    def test_intersection_of_model_and_unit_proportions(self):
        fleet = {u + m: stock(unit=u, model=m, ready=1) for u in "ab" for m in "LM"}
        _, checks = stop(fleet, [leg(weather="hot")], table(), lambda _: 2)
        self.assertEqual(len(checks[0]["choices"]), 2)
        for option in checks[0]["choices"]:
            self.assertEqual(option["aL"] + option["aM"], 1)
            self.assertEqual(option["aL"] + option["bL"], 1)

    def test_bad_inputs_and_ambiguous_rounding(self):
        for bad in (stock(ready=True), stock(kind="invalid"), stock(bar=-3), stock(bp=-2),
                    stock(checked=2), stock(checked=True)):
            with self.assertRaises(ValueError):
                stop({"x": bad}, [leg()], table(), no_dice)
        for bad in (leg(cp=True), leg(weather="rain", road=True), leg(bp=0.25)):
            with self.assertRaises(ValueError):
                stop({"x": stock()}, [bad], table(), no_dice)
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            stop({"x": stock()}, [leg(weather="hot")],
                 table() | {"alternate": dict(percent=40, ratio="3/5")}, lambda _: 2)
