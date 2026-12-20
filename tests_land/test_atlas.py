"""Synthetic axial regions, directional features and opening stacks."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
import unittest

from land import atlas
from land.kernel import digest


def cell(number, q, r, **changes):
    return dict(number=number, sheet="S", q=q, r=r, land="clear", limit=9) | changes


def reading():
    return dict(cells={"a":cell("007", 0, 0), "b":cell("018", 1, 0, land="rough"),
                       "c":cell("021", 0, 1)},
                edges=[["a","b","up","track"], ["b","a","down","track"]])


def unit(**changes):
    return dict(at="a", side="AX", motor=True, on_route=False, kind="line",
                combat=True, parent="", stack=5, size="brigade") | changes


def rules():
    return dict(terrain={"clear":[4,6,8,9], "rough":[5,7,9,9]},
                crossing={"up":[6,8,4], "down":[3,4,2], "ridge":[5,7,4],
                          "cliff_up":[8,None,None], "cliff_down":[6,9,8]},
                road=[3,4,6], dev_d10=True, track_factor="1/4", sand_factor=5)


class AtlasTest(unittest.TestCase):
    def test_two_readings_and_no_implicit_edges(self):
        a, b = reading(), reading()
        b["edges"].reverse()
        region = atlas.build(a, b)
        self.assertEqual(region, atlas.build(b, a))
        a["cells"]["a"]["limit"] = 0
        self.assertEqual(region["cells"]["a"]["limit"], 9)
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            atlas.quote(region, rules(), "AX", "line", True, "a", "c")
        with self.assertRaises(ValueError):
            atlas.build(a, b)
        region["cells"]["a"]["limit"] = 999
        with self.assertRaises(ValueError):
            atlas.placement(region, {"s":unit()}, 8, 7)

    def test_directional_prices_and_weather(self):
        region = atlas.build(reading(), reading())
        args = region, rules(), "AX", "line", True
        self.assertEqual(atlas.quote(*args, "a", "b"), (15, 13))
        self.assertEqual(atlas.quote(*args, "b", "a"), (10, 10))
        self.assertEqual(atlas.quote(*args, "a", "b", "track", "sand"),
                         (Fraction(75,4), Fraction(13,4)))
        with self.assertRaises(ValueError):
            atlas.quote(*args, "a", "b", "road")

    def test_all_axial_directions_only(self):
        for q, r in product(range(-2, 3), repeat=2):
            source = reading()
            del source["cells"]["c"]
            source["cells"]["b"].update(q=q, r=r)
            if (q, r) in {(1,0), (0,1), (-1,1), (-1,0), (0,-1), (1,-1)}:
                atlas.build(source, deepcopy(source))
            else:
                with self.subTest(q=q, r=r), self.assertRaises(ValueError):
                    atlas.build(source, deepcopy(source))

    def test_no_half_alias_or_unresolved_link(self):
        for bad in [dict(sheet="T"),dict(half=True),dict(number="NONE"),dict(number="007"),
                    dict(q=True),dict(land="unknown"),dict(boundary="OPEN"),dict(approved=False)]:
            source = reading()
            source["cells"]["b"].update(bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                atlas.build(source, deepcopy(source))
        for edges in [reading()["edges"][:1], reading()["edges"] * 2,
                      [["a","b","up",""],["b","a","up",""]],
                      [["a","b","ridge","road"],["b","a","ridge","rail"]],
                      [["a","b","lake","rail"],["b","a","lake","rail"]]]:
            source = reading() | dict(edges=edges)
            with self.assertRaises(ValueError):
                atlas.build(source, deepcopy(source))

    def test_corrections_require_old_reading_and_single_physical_edge(self):
        left, right = reading(), reading()
        change = ["a","b","up","track","ridge","road"]
        reverse = ["b","a","down","track","ridge","road"]
        region = atlas.build(left, right, [change])
        self.assertEqual(region, atlas.build(left, right, [reverse]))
        self.assertEqual(atlas.quote(region, rules(), "CW", "line", True, "b", "a", "road"),
                         (4,6))
        self.assertEqual(left, reading())
        for corrections in [[change,reverse], [change,change], [["a","c","","","ridge",""]],
                            [["a","b","down","track","ridge","road"]]]:
            with self.assertRaises(ValueError):
                atlas.build(left, right, corrections)

    def test_recognizable_position_labels_cannot_be_aliases(self):
        source = dict(cells={"A1212":cell("1212", 0, 0, sheet="A")}, edges=[])
        atlas.build(source, deepcopy(source))
        for fields in (dict(sheet="B"),dict(number="1201")):
            altered = deepcopy(source)
            altered["cells"]["A1212"].update(fields)
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                atlas.build(altered, deepcopy(altered))

    def test_resealed_bad_correction_cannot_override_direction(self):
        patch = ["a","b","up","track","cliff_down","track"]
        region = atlas.build(reading(), reading(), [patch])
        with self.assertRaisesRegex(ValueError, "ILLEGAL_ESCARPMENT"):
            atlas.quote(region, rules(), "AX", "line", True, "b", "a", "track")
        for bad in ([patch,patch], [["a","b","up","track","ridge","road"]]):
            forged = region | dict(corrections=bad)
            forged["seal"] = digest({k:v for k,v in forged.items() if k != "seal"})
            with self.assertRaises(ValueError):
                atlas.placement(forged, {}, 4, 9)

    def test_opening_stacks_and_route_limits(self):
        region = atlas.build(reading(), reading())
        units = {"u":unit(), "attached":unit(parent="u")}
        self.assertEqual(atlas.placement(region, units, 4, 7),
                         {"a":dict(stack=5, road=0, companies=0)})
        for extra in [unit(), unit(side="CW"), unit(at="missing"), unit(at="c", on_route=True),
                      unit(on_route=True)]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                atlas.placement(region, units | {"extra":extra}, 4, 7)
        source = reading()
        source["cells"]["b"]["west"] = True
        region = atlas.build(source, deepcopy(source))
        with self.assertRaises(ValueError):
            atlas.quote(region, rules(), "CW", "line", True, "a", "b")
        with self.assertRaises(ValueError):
            atlas.placement(region, {"u":unit(at="b", side="CW")}, 7, 7)

class Islands(unittest.TestCase):
    def test_separate_sheets_may_coexist_without_crossing(self):
        sample = reading()
        sample["cells"]["c"].update(sheet="T",number="007",q=0,r=0)
        with self.assertRaises(ValueError):
            atlas.build(sample,deepcopy(sample))
        board = atlas.build(sample,deepcopy(sample),isolated=True)
        cells,edges = atlas._checked(board)
        self.assertEqual(len(cells),3)
        self.assertEqual(len(edges),2)
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_AW_EDGE"):
            atlas.quote(board,{},"AX","line",False,"c","a")
        sample["edges"] += [["c","b","",""],["b","c","",""]]
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_AW_SEAM"):
            atlas.build(sample,deepcopy(sample),isolated=True)
