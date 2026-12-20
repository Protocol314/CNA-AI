"""Invented objectives, ratings, stores and force designations for BE."""
from copy import deepcopy
import unittest

from land.short_victory import evaluate


def unit(site, side="AX", **extra):
    return dict(site=site, side=side, combat=True, toe=8, ready=[5, 7, 9, 14],
                supply=["line", "point"], brigade=False, exempt=False) | extra


def config(case):
    sites = list("abcdefgh")
    areas = {k: [k] for k in sites}
    c = dict(complete=True, sites=sites)
    if case == "63.91":
        return c | dict(target=["a"], zones=dict(AX=sites[:4], CW=sites[4:]))
    c["areas"] = areas
    if case == "60.22":
        def goal(side, level, keys, need, route="line"):
            return dict(side=side, level=level, areas=list(keys), need=need, route=route)
        c["goals"] = [goal("AX", "TACTICAL", "cd", 2),
                      goal("AX", "DECISIVE", "be", 2),
                      goal("AX", "STRATEGIC", "ag", 1, "point"),
                      goal("CW", "TACTICAL", "de", 2),
                      goal("CW", "DECISIVE", "ef", 2),
                      goal("CW", "STRATEGIC", "h", 1)]
    elif case in ("60.23", "62.2"):
        c["points"] = {k: [(i+1)*7, (i+2)*5] for i,k in enumerate(sites)}
        if case == "62.2":
            c.update(need=[2, 3, 4, 0], cutoffs=[8, 16])
    elif case == "61.2":
        c.update(core=sites[:3], bonus=sites[3:], count=3)
    elif case == "63.92":
        c.update(points={k: (i+1)*7 for i,k in enumerate(sites)},
                 need=[2, 0, 4, 7], cutoffs=[11, 19])
    else:
        raise ValueError("unknown synthetic case")
    return c


class ShortVictory(unittest.TestCase):
    def check(self, case, units, winner, level, cfg=None):
        cfg = config(case) if cfg is None else cfg
        before = deepcopy((cfg, units))
        result = evaluate(case, cfg, units)
        self.assertEqual(before, (cfg, units))
        self.assertEqual((result["winner"], result["level"]), (winner, level))
        self.assertEqual(result["case"], case)
        self.assertFalse(result["strict"])
        self.assertEqual(evaluate(case, cfg, dict(reversed(list(units.items())))), result)
        return result

    def held(self, case, units, cfg=None):
        with self.assertRaisesRegex(ValueError, "^UNRESOLVED_"):
            evaluate(case, config(case) if cfg is None else cfg, units)

    def test_objective_uses_distinct_locations_and_certified_route(self):
        key = "60.22"
        self.check(key, {"one": unit("g")}, "AX", "STRATEGIC")
        self.check(key, {"x": unit("e", "CW"), "y": unit("f", "CW")}, "CW", "DECISIVE")
        self.check(key, {"x": unit("c"), "y": unit("d")}, "AX", "TACTICAL")
        self.held(key, {"one": unit("a", supply=["line"])})
        self.held(key, {"one": unit("a", combat=False)})
        self.held(key, {"one": unit("d"), "two": unit("d")})
        self.held(key, {"one": unit("a"), "two": unit("h", "CW")})
        self.held(key, {"one": unit("a", supply=None)})

    def test_objective_awards_require_the_route_for_that_specific_place(self):
        key = "60.22"
        units = {"one": unit("a", supply=["line"]), "two": unit("d"), "three": unit("c")}
        result = self.check(key, units, "AX", "TACTICAL")
        self.assertIsNone(result["awards"]["a"])
        units["one"]["supply"].append("point")
        self.check(key, units, "AX", "STRATEGIC")
        c = config(key)
        c["goals"][0] = deepcopy(c["goals"][1])
        self.held(key, units, c)
        self.held(key, {"one": unit("a", supply=["point", "point"])})

    def test_local_tracing_and_long_supply_have_different_effects(self):
        key = "60.23"
        units = {"one": unit("a", supply=["line"]), "two": unit("b", "CW")}
        result = self.check(key, units, "CW", "VICTORY")
        self.assertEqual(result["points"], {"AX": 0, "CW": 15})
        units["one"]["supply"] = []
        self.check(key, units, "CW", "STRATEGIC")
        units["one"] = unit("h")
        self.check(key, units, "AX", "VICTORY")
        units["one"]["supply"] = ["point"]
        self.held(key, units)
        units["one"]["supply"] = ["line"]
        units["two"]["supply"] = []
        self.held(key, units)

    def test_core_control_and_ambiguous_cases(self):
        key = "61.2"
        self.check(key, {k: unit(k) for k in "ab"}, "AX", "DECISIVE")
        self.check(key, {k: unit(k) for k in "abcdef"}, "AX", "STRATEGIC")
        self.check(key, {"only": unit("a", "CW")}, "CW", "VICTORY")
        self.check(key, {k: unit(k, "CW") for k in "abcdefgh"}, "CW", "SMASHING")
        self.held(key, {"only": unit("a")})
        self.held(key, {"only": unit("b")})
        self.held(key, {"only": unit("a", combat=False)})
        self.held(key, {k: unit(k, "CW") for k in "abc"})

    def test_ready_thresholds_and_differential_grades(self):
        key = "62.2"
        units = {"one": unit("a", ready=[2, 3, 4, 0])}
        self.check(key, units, "AX", "TACTICAL")
        units["two"] = unit("b", "CW")
        self.check(key, units, "CW", "DECISIVE")
        units["three"] = unit("c", "CW")
        self.check(key, units, "CW", "STRATEGIC")
        for ready in ([1, 3, 4, 5], [2, 2, 4, 5], [2, 3, 3, 5]):
            self.check(key, {"low": unit("a", ready=ready)}, None, "DRAW")
        self.held(key, {"unknown": unit("a", ready=None)})

    def test_both_cells_required_for_compound_location(self):
        key = "62.2"
        c = config(key)
        c["areas"]["a"].extend(c["areas"].pop("b"))
        c["points"].pop("b")
        units = {"one": unit("a")}
        self.check(key, units, None, "DRAW", c)
        units["two"] = unit("b")
        units["three"] = unit("b", ready=[0, 0, 0, 0])
        self.assertEqual(self.check(key, units, "AX", "TACTICAL", c)["points"]["AX"], 7)

    def test_brigade_exception_precedes_any_kind_of_strength(self):
        key = "63.91"
        units = {"one": unit("a", brigade=True, ready=None),
                 "two": unit("f", "CW", combat=False, toe=27, ready=None)}
        self.check(key, units, "AX", "STRATEGIC")
        units["one"]["brigade"] = False
        self.check(key, units, "CW", "TACTICAL")
        units["two"]["exempt"] = True
        self.check(key, units, "AX", "TACTICAL")
        units["two"]["exempt"] = None
        self.held(key, units)
        self.held(key, {"x": unit("a"), "y": unit("h", "CW")})
        self.held(key, {"x": unit("a", brigade=True, toe=0, combat=False)})
        self.held(key, {"x": unit("a", exempt=True)})
        self.check(key, {"x": unit("a", combat=False), "y": unit("b", "CW", toe=17)},
                   "AX", "TACTICAL")

    def test_every_occupying_combat_unit_must_be_ready(self):
        key = "63.92"
        for site, level in zip("abc", ("MARGINAL", "SUBSTANTIVE", "STRATEGIC")):
            self.check(key, {"front": unit(site, ready=[2, 0, 4, 7])}, "AX", level)
        units = {"front": unit("c"), "weak": unit("c", ready=[2, 0, 4, 6])}
        self.check(key, units, "CW", "VICTORY")
        units["weak"].update(combat=False, ready=None)
        self.held(key, units)
        self.check(key, {"support": units["weak"]}, "CW", "VICTORY")
        units["weak"].update(ready=[0, 0, 0, 6])
        self.held(key, units)
        units["weak"].update(ready=[0, 0, 0, 7])
        self.check(key, units, "AX", "STRATEGIC")
        units["weak"].update(combat=True, ready=None)
        self.held(key, units)

    def test_cutoffs_are_inclusive_and_not_fixed_in_the_engine(self):
        key = "63.92"
        for params, level in (([7, 10], "SUBSTANTIVE"), ([4, 7], "STRATEGIC")):
            self.check(key, {"x": unit("a")}, "AX", level, config(key) | {"cutoffs": params})
        key = "62.2"
        for params, level in (([7, 10], "DECISIVE"), ([4, 7], "STRATEGIC")):
            self.check(key, {"x": unit("a")}, "AX", level, config(key) | {"cutoffs": params})
        c = config(key)
        c["points"]["b"][1] = c["points"]["a"][0]
        self.check(key, {"x": unit("a"), "y": unit("b", "CW")}, None, "DRAW", c)

    def test_incomplete_or_invalid_evidence(self):
        for key in ("60.22", "60.23", "61.2", "62.2", "63.91", "63.92"):
            for change in (dict(complete=False), dict(complete=1), dict(sites=["a", "a"]),
                           dict(unverified=True)):
                self.held(key, {"first": unit("a")}, config(key) | change)
            self.held(key, {"first": unit("a"), "second": unit("a", "CW")})
            for change in (dict(combat=1), dict(toe=True), dict(site="elsewhere"),
                           dict(side="other"), dict(ready=[1, False, 3, 4])):
                self.held(key, {"first": unit("a") | change})
        self.held("62.2", {}, config("62.2") | dict(cutoffs=[12, 12]))
        self.held("63.92", {}, config("63.92") | dict(points={"a": 1}))
        self.held("63.91", {}, config("63.91") | dict(zones={"AX": ["a"], "CW": ["a"]}))
        self.held("unsupported", {}, {})
