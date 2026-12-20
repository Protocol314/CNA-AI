"""Synthetic patrol graphs and inventories."""
from copy import deepcopy
from itertools import product
import unittest

from land.scouting import plans


def unit(at, kind="recon", side="AX", steps=4, cohesion=0):
    return dict(at=at, kind=kind, side=side, steps=steps, cohesion=cohesion)


class ScoutingTest(unittest.TestCase):
    def setUp(self):
        self.units = {"a": unit("A"), "b": unit("A", "motor"),
                      "c": unit("C", "light"), "t": unit("T", "hq", "CW")}
        self.cells = {h: dict(storm=False, bombed=False, zoc=[], fuel=24, ammo=36)
                      for h in "ACXTY"}
        self.edges = [["A", "X", ["recon", "motor"]], ["T", "X", ["recon", "motor"]],
                      ["C", "T", ["light"]]]
        self.rules = dict(source_limit=4, target_limit=5, cutoff=-6, range=2, ammo=7, fuel=4)

    def menu(self, **settings):
        return plans(self.units, self.edges, self.cells, "AX", self.rules | settings)

    def test_enumerate_cartesian_oracle(self):
        self.cells["A"]["ammo"] = 21
        self.cells["C"]["fuel"] = 8
        original = deepcopy((self.units, self.edges, self.cells))
        actual = self.menu(target_limit=4)
        expected = [["T", {k:n for k,n in zip("abc", counts) if n}]
                    for counts in product(range(5), repeat=3)
                    if 0 < sum(counts) <= 4 and sum(counts[:2]) <= 3 and counts[2] <= 2]
        self.assertCountEqual(actual, expected)
        self.assertEqual(original, (self.units, self.edges, self.cells))
        self.edges.reverse()
        self.units = dict(reversed(list(self.units.items())))
        self.assertEqual(actual, self.menu(target_limit=4))

    def test_shared_source_limit_and_individual_steps(self):
        self.units["a"]["steps"] = 1
        self.units["c"]["cohesion"] = self.rules["cutoff"]
        self.assertCountEqual(self.menu(source_limit=2),
                              [["T", d] for d in ({"a":1}, {"a":1,"b":1}, {"b":1}, {"b":2})])
        for kind in ("hq", "aa", "engineer", "line", "truck", "dummy"):
            self.units["a"]["kind"] = self.units["b"]["kind"] = kind
            self.assertFalse(self.menu())

    def test_intermediate_vs_endpoints(self):
        self.cells["C"]["storm"] = True
        self.cells["X"].update(storm=True, bombed=True, zoc=["AX"])
        self.assertTrue(self.menu())
        self.assertFalse(self.menu(range=1))
        self.cells["X"]["zoc"] = ["CW"]
        self.assertFalse(self.menu())
        self.cells["X"]["zoc"] = []
        self.units["blocking"] = unit("X", "truck", "CW")
        self.assertFalse(self.menu())
        self.cells["X"]["bombed"] = False
        self.assertFalse(self.menu())
        self.cells["X"]["storm"] = False
        self.assertEqual({h for h,_ in self.menu()}, {"X"})

    def test_stage_and_weather(self):
        self.assertFalse(self.menu(anti=True))
        self.assertFalse(self.menu(close=True))
        self.cells["T"]["bombed"] = True
        self.assertFalse(self.menu())
        self.cells["T"].update(bombed=False, storm=True)
        self.assertFalse(self.menu())

    def test_opposite_side_and_multiple_occupants(self):
        self.units["t"]["kind"] = "light"
        self.units["other"] = unit("C", "dummy")
        self.assertEqual(plans(self.units, self.edges, self.cells, "CW", self.rules),
                         [["C", {"t":n}] for n in range(1, 5)])
        self.units["other"]["side"] = "CW"
        with self.assertRaises(ValueError):
            self.menu()

    def test_alternate_routes_must_work_for_entire_group(self):
        self.edges[1][2] = ["motor"]
        self.edges += [["A","Y",["recon"]], ["T","Y",["recon"]]]
        self.units.pop("c")
        self.assertEqual(len(self.menu()), 8)
        self.edges[1][2].append("recon")
        self.assertEqual(len(self.menu()), 14)

    def test_bad_graph_flags_and_limits(self):
        for bad in (["A","Z",[]], ["X","A",["motor"]], ["A","A",["light"]],
                    ["X","Y",["light","light"]], ["X","Y",["?"]]):
            with self.assertRaises(ValueError):
                plans(self.units, self.edges + [bad], self.cells, "AX", self.rules)
        for bad in (dict(range=True), dict(cutoff=False), dict(anti=1), dict(ammo=-1)):
            with self.assertRaises(ValueError):
                self.menu(**bad)
        self.cells["T"]["zoc"] = ["AX", "AX"]
        with self.assertRaises(ValueError):
            self.menu()

    def test_too_many_choices_never_returns_partial_set(self):
        self.units.update({str(i):unit("A") for i in range(25)})
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            self.menu()
