"""Exact movement-cost tests with invented inputs."""

import sys
import unittest
from fractions import Fraction as F
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from terrain import quote
finally:
    sys.path.pop(0)


def cell(land="plain", *, rain=False, mine="", west=False):
    return SimpleNamespace(land=land, rain=rain, mine=mine, west=west)


class TerrainQuotes(unittest.TestCase):
    def setUp(self):
        self.unit = SimpleNamespace(motor=True, side="AX", kind="line",
                                    account=SimpleNamespace(cpa=17))
        self.origin = cell()
        self.dest = cell()
        self.rules = dict(
            terrain={k: [5, 7, 11, 13] for k in ("plain", "salt", "desert", "city")},
            crossing={"ridge": [3, 9, 5], "wadi": [4, 5, 7],
                      "cliff_down": [9, 11, 7], "cliff_up": [7, None, None],
                      "major": [11, None, None], "minor": [7, 9, 5]},
            road=[3, "2/3", "5/3"], track_factor="1/3", dev_d10=True,
            desert_excluded=["motorcycle"], salt_allowed=["recon"],
            rain_wadi=5,
        )
        self.rules["terrain"]["swamp"] = [None, None, None, 13]

    def cost(self, obstacle="", way="", *, connection=None):
        edge = SimpleNamespace(obstacle=obstacle, way=way if connection is None else connection)
        result = quote(self.unit, self.origin, self.dest, edge, way, self.rules)
        self.assertIs(type(result), tuple)
        for x in result:
            self.assertIs(type(x), F)
        return result

    def test_base_and_additive_edge(self):
        self.assertEqual(self.cost(), (7, 11))
        self.assertEqual(self.cost("ridge"), (16, 16))
        self.unit.motor = False
        self.assertEqual(self.cost("ridge"), (8, 0))
        self.assertEqual(self.cost("major"), (16, 0))

    def test_use_of_connected_route_is_optional(self):
        self.assertEqual(self.cost("ridge", connection="road"), (16, 16))
        self.assertEqual(self.cost("ridge", "road"), (F(2, 3), F(5, 3)))
        for actual in ("", "track", "rail"):
            with self.assertRaisesRegex(ValueError, "^ILLEGAL_"):
                self.cost("ridge", "road", connection=actual)

    def test_dev_track_only_and_no_rounding(self):
        self.assertEqual(self.cost("wadi", "track"), (4, 6))
        self.assertEqual(self.cost("minor", "track"), (F(16, 3), F(16, 3)))
        self.unit.motor = False
        self.assertEqual(self.cost("ridge", "track"), (F(8, 3), 0))
        for value in (False, 1, "true", None):
            self.rules["dev_d10"] = value
            with self.assertRaisesRegex(ValueError, "^UNRESOLVED_"):
                self.cost("", "track")
        del self.rules["dev_d10"]
        with self.assertRaisesRegex(ValueError, "^UNRESOLVED_"):
            self.cost("", "track")

    def test_directed_cliff(self):
        self.assertEqual(self.cost("cliff_down", "track"), (F(7, 3) + 11, F(11, 3) + 7))
        for way in ("", "road", "rail", "track"):
            with self.assertRaisesRegex(ValueError, "^ILLEGAL_"):
                self.cost("cliff_up", way)
            if way != "track":
                with self.assertRaisesRegex(ValueError, "^ILLEGAL_"):
                    self.cost("cliff_down", way)
        self.unit.motor = False
        self.assertEqual(self.cost("cliff_up", "track"), (4, 0))

    def test_wadi_and_rain(self):
        self.assertEqual(self.cost("wadi", "road"), (F(2, 3), F(5, 3)))
        self.dest.rain = True
        with self.assertRaisesRegex(ValueError, "^UNRESOLVED_"):
            self.cost("wadi", "road")
        self.origin.rain = True
        self.assertEqual(self.cost("wadi", "road"), (F(17, 3), F(5, 3)))
        with self.assertRaisesRegex(ValueError, "^UNRESOLVED_"):
            self.cost("wadi", "rail")
        for way in ("", "track"):
            with self.assertRaisesRegex(ValueError, "^ILLEGAL_"):
                self.cost("wadi", way)

    def test_rail_is_not_free_transport(self):
        self.assertEqual(self.cost("major", "rail"), (7, 11))
        for way in ("", "track"):
            with self.assertRaisesRegex(ValueError, "^ILLEGAL_"):
                self.cost("major", way)
        self.assertEqual(self.cost("major", "road"), (F(2, 3), F(5, 3)))
        self.dest.land = "swamp"
        self.assertEqual(self.cost("", "road"), (F(2, 3), F(5, 3)))
        with self.assertRaisesRegex(ValueError, "^UNRESOLVED_"):
            self.cost("", "rail")
        with self.assertRaisesRegex(ValueError, "^ILLEGAL_"):
            self.cost("", "track")

    def test_salt_both_directions_and_desert_entry(self):
        for self.origin, self.dest in ((cell("salt"), cell()), (cell(), cell("salt"))):
            self.unit.kind = "line"
            with self.assertRaisesRegex(ValueError, "^ILLEGAL_"):
                self.cost()
            self.assertEqual(self.cost("", "track"), (F(7, 3), F(11, 3)))
            with self.assertRaisesRegex(ValueError, "^UNRESOLVED_"):
                self.cost("", "road")
            self.unit.kind = "recon"
            self.assertEqual(self.cost(), (7, 11))
        self.unit.kind = "motorcycle"
        self.dest = cell("desert")
        for way in ("", "road", "track"):
            with self.assertRaisesRegex(ValueError, "^ILLEGAL_"):
                self.cost("", way)

    def test_borders_and_water(self):
        self.unit.side = "CW"
        self.dest.west = True
        with self.assertRaisesRegex(ValueError, "^ILLEGAL_"):
            self.cost()
        self.unit.side = "AX"
        self.assertEqual(self.cost(), (7, 11))
        for obstacle in ("sea", "lake"):
            with self.assertRaisesRegex(ValueError, "^ILLEGAL_"):
                self.cost(obstacle, "road")

    def test_unknown_or_incomplete_data_never_becomes_free(self):
        for mine in ("AX", "CW"):
            self.dest.mine = mine
            with self.assertRaisesRegex(ValueError, "^UNRESOLVED_"):
                self.cost("", "road")
        self.dest = cell()
        self.unit.kind = "convoy"
        with self.assertRaisesRegex(ValueError, "^UNRESOLVED_"):
            self.cost()
        self.unit.kind = "line"
        for obstacle in ("unknown", "cliff"):
            with self.assertRaisesRegex(ValueError, "^UNRESOLVED_"):
                self.cost(obstacle, "road")
        for malformed in (True, -1, 0.25, None, "3/0"):
            self.rules["terrain"]["plain"][1] = malformed
            with self.assertRaisesRegex(ValueError, "^UNRESOLVED_"):
                self.cost()
