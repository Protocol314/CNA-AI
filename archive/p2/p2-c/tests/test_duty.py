"""Movement-end contracts on an invented axial board with synthetic limits."""
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
import sys
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE), str(BASE.parent / "p2-b")]
try:
    import board
    import duty
    from points import Account
finally:
    del sys.path[:2]


def policy():
    return dict(terrain={"clear": [3, 4, 5, 70], "salt": [4, 5, 6, 70]},
                crossing={"ridge": [1, 1, 1]}, salt_allowed=["recon"],
                zoc_stack=3, zoc_strength=12, company_max=8, route_stack=17,
                repeat_radius=4, bonus_limit=9, collapse=-17, idle_gain=2,
                vacate_gain=6, static_cpa=13)


def unit(key, side, at, **flags):
    return board.Unit(key, side, at, Account(27), **flags)


class DutyTests(unittest.TestCase):
    def setUp(self):
        self.rules = policy()
        self.tiles = (board.Tile("a", 0, 0), board.Tile("b", 1, 0),
                      board.Tile("c", 0, 1), board.Tile("d", -1, 0),
                      board.Tile("far", 5, 0))
        self.map = board.Board(self.tiles, ())
        self.a = unit("u", "AX", "a")
        self.b = unit("v", "CW", "b", stack=4, defense=12)

    def assess(self, *units, side="AX", **options):
        s = board.Segment(tuple(units or (self.a, self.b)))
        s = board.finish(self.map, s, side, self.rules)
        return duty.assess(self.map, s, side, self.rules, **options)

    def test_group_by_enemy_hex_and_preserve_origins(self):
        two = replace(self.b, stack=2, defense=6)
        other = replace(two, key="w")
        a2 = replace(self.a, key="u2", at="c")
        source = (self.a, a2, two, other)
        duties = self.assess(*source, eligible=("u", "u2"))
        self.assertEqual(duties, self.assess(*reversed(source), eligible=("u2", "u")))
        row, = duties
        self.assertEqual((row.side, row.target), ("AX", "b"))
        self.assertEqual(row.projectors, ("v", "w"))
        self.assertEqual(row.required, ("u", "u2"))
        self.assertEqual(row.affected, row.required)
        self.assertFalse(row.waived or row.blocked or row.forced)
        with self.assertRaises(FrozenInstanceError):
            row.target = "d"
        result, = duty.declare(duties, "AX", (("b", "ASSAULT"),))
        self.assertEqual((result.target, result.kind, result.units),
                         ("b", "ASSAULT", ("u", "u2")))
        with self.assertRaises(FrozenInstanceError):
            result.kind = "WAIVED"

    def test_weak_or_impassable_projection_does_not_trigger(self):
        for v in (replace(self.b, stack=3), replace(self.b, defense=11),
                  replace(self.b, account=Account(27, -17))):
            self.assertEqual(self.assess(self.a, v), ())
        self.map = board.Board(self.tiles, (board.Link("a", "b", obstacle="sea"),))
        self.assertEqual(self.assess(), ())
        self.assertEqual(duty.declare((), "CW", ()), ())

    def test_only_the_phasing_request_is_checked(self):
        self.assertEqual(self.assess(side="CW"), ())
        strong = replace(self.a, stack=5, defense=13)
        row, = self.assess(strong, self.b, side="CW", eligible=("v",))
        self.assertEqual((row.side, row.target, row.required), ("CW", "a", ("v",)))

    def test_waiver_is_engine_derived_and_local(self):
        gun = replace(self.a, key="g")
        s = self.assess(self.a, gun, self.b, pinned=("u",), guns=("g",))
        row, = s
        self.assertFalse(row.required or row.blocked)
        self.assertEqual(row.waived, ("g", "u"))
        declaration, = duty.declare(s, "AX", ())
        self.assertEqual(declaration.kind, "WAIVED")
        with self.assertRaises(ValueError):
            duty.declare(s, "AX", (("b", "ASSAULT"),))
        ordinary = replace(self.a, key="w")
        mixed, = self.assess(self.a, ordinary, gun, self.b, pinned=("u",),
                             guns=("g",), eligible=("w",))
        self.assertEqual(mixed.required, ("w",))
        self.assertEqual(mixed.waived, ("g", "u"))
        with self.assertRaises(ValueError):
            duty.declare((mixed,), "AX", ())

    def test_no_unverified_actions_or_silent_waivers(self):
        duties = self.assess(eligible=("u",))
        for orders in ((), (("a", "ASSAULT"),), (("b", "WAIVED"),),
                       (("b", "PROBE"),), (("b", "HOLD_OFF"),),
                       (("b", "ASSAULT"),) * 2, (("b",),), (("b", True),),
                       [["b", "ASSAULT"]], (("b", "ASSAULT", "u"),)):
            with self.subTest(orders=orders), self.assertRaises(ValueError):
                duty.declare(duties, "AX", orders)
        with self.assertRaises(ValueError):
            duty.declare(duties, "CW", (("b", "ASSAULT"),))
        with self.assertRaises(ValueError):
            duty.declare(duties * 2, "AX", (("b", "ASSAULT"),))

    def test_block_incomplete_eligibility_and_multi_target(self):
        unverified, = self.assess()
        self.assertTrue(unverified.blocked)
        other = replace(self.b, key="w", at="d")
        rows = self.assess(self.a, self.b, other, eligible=("u",))
        self.assertEqual(tuple(r.target for r in rows), ("b", "d"))
        self.assertTrue(all(r.blocked for r in rows))
        for duties in ((unverified,), rows):
            with self.subTest(duties=duties), self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                duty.declare(duties, "AX", tuple((r.target, "ASSAULT") for r in duties))

    def test_prior_declaration_is_not_lost_if_no_zone(self):
        weak = replace(self.b, stack=1)
        seg = board.Segment((self.a, weak), obligations=("v",))
        pair = (("u", "v"),)
        row, = duty.assess(self.map, seg, "AX", self.rules, forced=pair, eligible=("u",))
        self.assertEqual(row.forced, pair)
        self.assertEqual(row.required, ("u",))
        self.assertFalse(row.projectors or row.blocked)
        with self.assertRaises(ValueError):
            duty.declare((row,), "AX", ())
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            duty.assess(self.map, seg, "AX", self.rules, eligible=("u",))
        conflict, = duty.assess(self.map, seg, "AX", self.rules, forced=pair, pinned=("u",))
        self.assertTrue(conflict.blocked)

    def test_movement_barrier_and_bad_flags(self):
        seg = board.Segment((self.a, self.b))
        for changed in (replace(seg, pending=("v",)), replace(seg, current="u"),
                        replace(seg, moved=("u",)), replace(seg, stopped=("u",))):
            with self.assertRaises(ValueError):
                duty.assess(self.map, changed, "AX", self.rules)
        for bad in (dict(guns=("missing",)), dict(pinned=("v",)), dict(guns=("u", "u")),
                    dict(eligible=["u"]), dict(forced=(("u", "v"),) * 2),
                    dict(forced=(("u", "missing"),)), dict(forced=(("v", "u"),)),
                    dict(forced=(("u",),)), dict(side="JOINT")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.assess(**bad)

    def test_stale_announcement_never_licenses_a_new_target(self):
        weak = replace(self.b, at="far")
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            duty.assess(self.map, board.Segment((self.a, weak), obligations=("v",)),
                        "AX", self.rules, forced=(("u", "v"),), eligible=("u",))

    def test_projection_and_commitment_to_same_hex_need_one_order(self):
        pair = (("u", "v"),)
        before = board.Segment((self.a, self.b), obligations=("v",))
        duties = duty.assess(self.map, before, "AX", self.rules, forced=pair, eligible=("u",))
        row, = duties
        self.assertEqual((row.projectors, row.forced), (("v",), pair))
        self.assertEqual(row.required, ("u",))
        self.assertFalse(row.blocked)
        self.assertEqual(len(duty.declare(duties, "AX", (("b", "ASSAULT"),))), 1)
        self.assertEqual(before.obligations, ("v",))
        lost = replace(before, units=(self.a,), surrendered=("v",))
        with self.assertRaisesRegex(ValueError, "UNRESOLVED_PRIOR_DECLARATION"):
            duty.assess(self.map, lost, "AX", self.rules, forced=pair)

    def test_disjoint_targets_require_every_order(self):
        self.map = board.Board((*self.tiles, board.Tile("edge", 6, 0)), ())
        units = (self.a, self.b, replace(self.a, key="o", at="far"),
                 replace(self.b, key="e", at="edge"))
        rows = self.assess(*units, eligible=("o", "u"))
        orders = (("b", "ASSAULT"), ("edge", "ASSAULT"))
        for one in orders:
            with self.assertRaises(ValueError):
                duty.declare(rows, "AX", (one,))
        self.assertEqual([r.units for r in duty.declare(rows, "AX", orders)], [("u",), ("o",)])
        rows = self.assess(*units, eligible=("o",), guns=("u",))
        result = duty.declare(rows, "AX", orders[1:])
        self.assertEqual([r.kind for r in result], ["WAIVED", "ASSAULT"])

    def test_inconsistent_exemptions_and_unprotected_noncombatants(self):
        with self.assertRaisesRegex(ValueError, "UNRESOLVED_PIN_STATUS"):
            self.assess(pinned=("u",), guns=("u",))
        support = replace(self.a, combat=False)
        row, = self.assess(support, self.b)
        self.assertIn("UNRESOLVED_CAPTURE", row.blocked)
        with self.assertRaisesRegex(ValueError, "UNRESOLVED_CAPTURE"):
            duty.declare((row,), "AX", ())

    def test_guard_against_unsupported_forced_crossing(self):
        self.map = board.Board(self.tiles, (board.Link("a", "b", obstacle="sea"),))
        row, = self.assess(forced=(("u", "v"),), eligible=("u",))
        self.assertFalse(row.projectors)
        self.assertIn("UNRESOLVED_TERRAIN", row.blocked)

    def test_unsupported_states_do_not_issue_permission(self):
        for changed in (replace(self.a, attached=True), replace(self.a, reserve="I"),
                        replace(self.a, fighting=True), replace(self.a, account=Account(27, -17))):
            with self.subTest(key=changed):
                row, = self.assess(changed, self.b, eligible=("u",))
                self.assertTrue(row.blocked)
        self.map = board.Board(self.tiles, (board.Link("a", "b", obstacle="ridge"),))
        row, = self.assess(eligible=("u",))
        self.assertTrue(row.blocked)
