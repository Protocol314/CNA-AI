import unittest
from land import column as c
from land.kernel import Session, replay
from tests_land.test_terrain import catalog


def unit(at, side="AX", **opts):
    return dict(at=at, side=side, motor=True, kind="line", stack=2, defense=4, size="battalion",
                parent="", combat=True, on_route=False, cp=30, spent="0", bp="0",
                cohesion=0, engaged=False) | opts


def road(a, b, link="road", edge=""):
    return [a, b, edge, link, "normal"]


def start(extra=None, movers=None, edges=None, **changes):
    rules = catalog() | dict(zoc_stack=1, zoc_strength=4, collapse=-9, break_contact=3,
                             disengage=5, route_stack=4, company_max=2)
    options = dict(side="AX", units={"u": unit("a")} | (extra or {}),
                   cells={k: "clear" for k in "abcde"}, movers=movers or ["u"],
                   edges=edges or [road("a", "b"), road("b", "c")], rules=rules, reach=3)
    return Session(c, c.opening(**(options | changes)))


def path(*dest):
    return [["%s" % x, "road"] if type(x) is str else x for x in dest]


class Column(unittest.TestCase):
    def test_directed_zone_stops_after_entry_and_excludes_noncrossable(self):
        enemy = {"v": unit("d", "CW")}
        for obstacle in ("", "major", "sea", "cliff_up"):
            h = start(enemy, edges=[road("a", "b"), road("b", "c"), road("d", "b", "", obstacle)])
            self.assertIn(["MARCH", [path("b")]], h.candidates("AX"))
            self.assertEqual(["MARCH", [path("b", "c")]] in h.candidates("AX"), bool(obstacle))

    def test_overlap_and_cover(self):
        foes = {"v": unit("d", "CW"), "w": unit("e", "CW")}
        roads = [road("a", "b"), road("d", "a"), road("e", "a")]
        for escort, cost in [(False, "17/5"), (True, "2/5")]:
            h = start(foes | ({"f": unit("a")} if escort else {}), edges=roads)
            h.submit("go", 0, "AX", "MARCH", [path("b")])
            self.assertEqual(h.state["units"]["u"]["spent"], cost)

    def test_direct_zoc_gap_needs_vacancy(self):
        foes = {"e": unit("d", "CW")}
        links = [road("a", "b"), road("d", "a"), road("d", "b")]
        self.assertEqual(start(foes, edges=links).candidates("AX"), [["HOLD", []]])
        self.assertIn(["MARCH", [path("b")]], start(
            foes, edges=links, vacated=["b"]).candidates("AX"))
        self.assertNotIn(["MARCH", [path("b")]], start(
            foes, edges=links, reaction=True, vacated=["b"]).candidates("AX"))

    def test_capacity_in_transit_not_at_stop(self):
        h = start({"block": unit("b", stack=10)})
        self.assertNotIn(["MARCH", [path("b")]], h.candidates("AX"))
        self.assertIn(["MARCH", [path("b", "c")]], h.candidates("AX"))
        h.submit("go", 0, "AX", "MARCH", [path("b", "c")])
        self.assertEqual(h.state["units"]["u"]["bp"], "8/5")

    def test_road_overload_can_only_go_around(self):
        h = start({"block": unit("b", stack=3, on_route=True)})
        self.assertNotIn(["MARCH", [path("b", "c")]], h.candidates("AX"))
        self.assertIn(["MARCH", [path(["b", ""])]], h.candidates("AX"))

    def test_formation_cannot_split_and_subunit_must_pay(self):
        child = {"v": unit("a", parent="u", motor=False, cp=4)}
        with self.assertRaises(ValueError):
            start(child, movers=["v"])
        h = start(child, edges=[road("a", "b"), road("b", "c"), road("c", "d")])
        initial = h.state
        self.assertNotIn(["MARCH", [path("b", "c", "d")]], h.candidates("AX"))
        h.submit("ok", 0, "AX", "MARCH", [path("b", "c")])
        self.assertEqual(h.state["units"]["v"]["at"], "c")
        self.assertEqual(h.state["units"]["v"]["spent"], "4")
        self.assertEqual(replay(c, initial, 0, h.record()).state, h.state)

    def test_enemy_possession_never_transit(self):
        h = start({"enemy": unit("b", "CW", combat=False)})
        self.assertEqual(h.candidates("AX"), [["HOLD", []]])

    def test_hq_and_attached_combat_coverage(self):
        h = start({"hq": unit("d", "CW", kind="hq", combat=False),
                   "line": unit("d", "CW", parent="hq")},
                  edges=[road("a", "b"), road("b", "c"), road("d", "b")])
        self.assertEqual(c.zones(h.state, "AX", "b"), ["d"])
        self.assertNotIn(["MARCH", [path("b", "c")]], h.candidates("AX"))

    def test_attached_motor_cannot_bypass_road(self):
        h = start({"u": unit("a", motor=False, stack=5), "v": unit("a", parent="u")})
        self.assertNotIn(["MARCH", [path("b")]], h.candidates("AX"))

    def test_eligibility_not_waived_by_reaction(self):
        for opts in [dict(motor=False), dict(engaged=True), dict(zero_cpa=True)]:
            self.assertEqual(start({"u": unit("a", **opts)}, reaction=True).candidates("AX"),
                             [["HOLD", []]])
        with self.assertRaises(ValueError):
            start({"u": unit("a", engaged="false")})

    def test_activation_cannot_be_reopened_by_restore(self):
        h = start()
        h.submit("go", 0, "AX", "MARCH", [path("b")])
        with self.assertRaises(ValueError):
            c.next_column(h.state | {"activated": []}, ["u"])
        bad = h.state
        bad["units"]["u"]["spent"] = "0"
        with self.assertRaises(ValueError):
            Session(c, bad)

    def test_interleaved_friendly_passage(self):
        h = start({"second": unit("b")}, edges=[road("a", "b"), road("b", "a")])
        h.submit("a", 0, "AX", "MARCH", [path("b")])
        h2 = Session(c, c.next_column(h.state, ["second"]))
        h2.submit("b", 0, "AX", "MARCH", [path("a")])
        self.assertEqual([h2.state["units"][k]["at"] for k in ("u", "second")], ["b", "a"])
        with self.assertRaises(ValueError):
            c.next_column(h2.state, ["u"])
