"""Invented counter strengths, ordinary axial neighbors and no result tables."""
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
import sys
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE), str(BASE.parent / "p2-b")]
try:
    import board
    from allocation import Trait, assign, barrage, positions, probe
    from points import Account
finally:
    del sys.path[:2]


def unit(key, side, at):
    return board.Unit(key, side, at, Account(27))


def hold(key, n):
    return key, "", "WITHHOLD", n


class AllocationTests(unittest.TestCase):
    def setUp(self):
        self.tiles = (board.Tile("a", 0, 0), board.Tile("b", 1, 0), board.Tile("c", 0, 1),
                      board.Tile("d", -1, 0), board.Tile("e", 1, -1), board.Tile("far", 5, 0))
        self.grid = board.Board(self.tiles, ())
        self.seg = board.Segment((unit("u", "AX", "a"), unit("v", "CW", "b"),
                                  unit("w", "CW", "c"), unit("x", "CW", "d")))
        self.traits = Trait("u", 8, anti=2), Trait("v", 7, anti=4), Trait("w", 4), Trait("x", 3)
        self.guns = board.Segment(self.seg.units + (unit("g", "AX", "a"),
                                                   unit("h", "AX", "e"), unit("j", "CW", "b")))
        self.cards = self.traits + (Trait("g", 6, "gun", 7, 2), Trait("h", 4, "gun", 3),
                                    Trait("j", 2, "gun", 2))
        self.stance = (("g", "FRONT"), ("h", "FRONT"), ("j", "BACK"))

    def shot(self, orders, *, cards=None, stance=None, seg=None, side="AX"):
        return barrage(self.grid, seg or self.guns, cards or self.cards, side,
                       self.stance if stance is None else stance, orders)

    def attack(self, *orders, **status):
        return assign(self.grid, self.seg, self.traits, "AX", "AX", (), orders, **status)

    def test_only_unique_engine_traits_for_the_live_roster(self):
        with self.assertRaises(FrozenInstanceError):
            self.traits[0].toe = 42
        for changes in (dict(toe=True), dict(toe=0), dict(kind="unknown"), dict(anti=-1),
                        dict(assault=1.0), dict(defense=False), dict(ammo=0), dict(italian=1),
                        dict(barrage=1), dict(key="")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.traits[0], **changes)
        for cards in (self.traits[:1], self.traits + self.traits, list(self.traits),
                      self.traits + (Trait("ghost", 1),)):
            with self.assertRaises(ValueError):
                positions(self.grid, self.seg, cards, "AX", ())

    def test_positions_cover_adjacent_guns_once_per_side(self):
        def choose(side, rows):
            return positions(self.grid, self.guns, self.cards, side, rows)

        self.assertEqual(choose("AX", self.stance[1::-1]), self.stance[:2])
        self.assertEqual(choose("CW", self.stance[2:]), self.stance[2:])
        for rows in (self.stance[:1], self.stance, (self.stance[0],) * 2, (("g", "front"),),
                     (("u", "BACK"),), (["g", "BACK"],), list(self.stance[:2])):
            with self.assertRaises(ValueError):
                choose("AX", rows)
        far = self.guns.update(replace(self.guns.unit("h"), at="far"))
        self.assertEqual(positions(self.grid, far, self.cards, "AX", self.stance[:1]),
                         self.stance[:1])
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            positions(self.grid, self.seg, (Trait("u", 8, "armor"), *self.traits[1:]), "AX", ())

    def test_individual_targets_and_simultaneous_opposing_choices(self):
        rows = (("g", "v", 3), ("g", "j", 2), ("h", "v", 4))
        self.assertEqual(self.shot(rows[::-1]), tuple(sorted(rows)))
        self.assertEqual(self.shot((), side="CW"), ())
        self.assertEqual(self.shot((("j", "g", 2),), side="CW"), (("j", "g", 2),))
        for bad in ((("g", "b", 1),), (("g", "u", 1),), (("u", "v", 1),), (("h", "w", 2),),
                    (("j", "u", 1),), (("g", "v", 1),) * 2, (("g", "v", 6), ("g", "w", 1)),
                    (("g", "v", True),), (("g", "v", 0),), (("h", "v", 1.5),)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.shot(bad)
        dry = (*self.cards[:4], replace(self.cards[4], ammo=False), *self.cards[5:])
        with self.assertRaises(ValueError):
            self.shot(rows, cards=dry)
        with self.assertRaises(ValueError):
            self.shot(rows, stance=self.stance[1:])

    def test_back_cannot_split_or_combine_and_italian_limit_checks_both_origins(self):
        back = (("g", "BACK"), *self.stance[1:])
        together = (("g", "v", 2), ("h", "v", 1))
        self.assertEqual(self.shot(together[:1], stance=back), together[:1])
        for rows in (together, (("g", "v", 2), ("g", "w", 2))):
            with self.assertRaises(ValueError):
                self.shot(rows, stance=back)
        same = self.guns.update(replace(self.guns.unit("h"), at="a"))
        for key in ("g", "h"):
            cards = tuple(replace(t, italian=t.key == key) for t in self.cards)
            with self.assertRaises(ValueError):
                self.shot(together, cards=cards)
            self.assertEqual(self.shot(together, cards=cards, seg=same), together)

    def test_one_ledger_per_counter_exact_positive_integers_no_double_use(self):
        rows = (("u", "b", "CLOSE", 3), ("u", "b", "ANTI", 2), hold("u", 3))
        self.assertEqual(self.attack(*rows), tuple(sorted(rows)))
        for bad in ((), rows[:2], (*rows[:2], hold("u", 4)), (hold("u", 4),) * 2,
                    (("u", "b", "CLOSE", 4),) * 2, (("v", "b", "ANTI", 8),),
                    (("u", "", "CLOSE", 8),), (("u", "a", "CLOSE", 8),),
                    (("u", "far", "ANTI", 8),), (("u", "b", "WITHHOLD", 8),),
                    (("u", "b", "PROBE", 8),), (hold("u", True), hold("u", 7)),
                    (hold("u", 8.0),), (hold("u", -3), ("u", "c", "ANTI", 11))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.attack(*bad)

    def test_opposing_side_uses_own_hex_before_reveal(self):
        rows = (("v", "b", "ANTI", 2), ("v", "b", "CLOSE", 5), hold("w", 4), hold("x", 3))

        def defend(data):
            return assign(self.grid, self.seg, self.traits, "CW", "AX", (), data)

        self.assertEqual(defend(rows), tuple(sorted(rows)))
        for bad in ((("v", "a", "ANTI", 2), *rows[1:]),
                    (rows[0], ("v", "a", "CLOSE", 5), *rows[2:]),
                    (*rows[:2], ("w", "c", "ANTI", 4), rows[3])):
            with self.assertRaises(ValueError):
                defend(bad)
        reply = (("u", "a", "CLOSE", 8),)
        self.assertEqual(assign(self.grid, self.seg, self.traits, "AX", "CW", (), reply), reply)

    def test_restrictions_apply_to_single_counter_even_in_shared_hex(self):
        seg = self.seg.update(replace(self.seg.unit("w"), at="b"))

        def defend(cards, rows, **status):
            return assign(self.grid, seg, cards, "CW", "AX", (), rows, **status)

        valid = (hold("v", 7), ("w", "b", "CLOSE", 4), hold("x", 3))
        for state in (dict(pinned=("v",)), dict(spent=("v",))):
            self.assertEqual(defend(self.traits, valid, **state), valid)
            for role in ("ANTI", "CLOSE"):
                with self.assertRaises(ValueError):
                    defend(self.traits, (("v", "b", role, 7), *valid[1:]), **state)
        for state in (dict(pinned=("v",), spent=("v",)), dict(pinned=("ghost",)),
                      dict(spent=("u",)), dict(pinned=("v", "v"))):
            with self.assertRaises(ValueError):
                defend(self.traits, valid, **state)
        self.traits = (replace(self.traits[0], ammo=False), *self.traits[1:])
        with self.assertRaises(ValueError):
            self.attack(("u", "b", "CLOSE", 8))

    def test_front_may_allocate_again_after_barrage_but_back_may_not(self):
        shot = (("g", "v", 6),)
        self.assertEqual(self.shot(shot), shot)
        rows = (hold("u", 8), ("g", "b", "CLOSE", 4), ("g", "b", "ANTI", 2), hold("h", 4))
        self.assertEqual(assign(self.grid, self.guns, self.cards, "AX", "AX", self.stance, rows),
                         tuple(sorted(rows)))
        with self.assertRaises(ValueError):
            assign(self.grid, self.guns, self.cards, "AX", "AX",
                   (("g", "BACK"), *self.stance[1:]), rows)

    def test_close_targets_must_also_be_neighbors_of_each_other(self):
        rows = (("u", "b", "CLOSE", 3), ("u", "c", "CLOSE", 5))
        self.assertEqual(self.attack(*rows), rows)
        with self.assertRaises(ValueError):
            self.attack(rows[0], ("u", "d", "CLOSE", 5))
        self.grid = board.Board(self.tiles, (board.Link("a", "b", obstacle="ridge"),))
        for mode in ("ANTI", "CLOSE"):
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                self.attack(("u", "b", mode, 8))

    def test_probe_uses_all_close_shares_per_participating_counter(self):
        for n, expected in ((1, "PROBE"), (2, "ASSAULT"), (3, "ASSAULT")):
            rows = self.attack(("u", "b", "CLOSE", n), ("u", "c", "CLOSE", 2),
                               ("u", "c", "ANTI", 2), hold("u", 4 - n))
            self.assertEqual(probe(self.traits, rows), (("b", expected), ("c", expected)))
        self.assertEqual(probe(self.traits, self.attack(hold("u", 8))), ())

    def test_all_partitions_at_even_and_odd_strength(self):
        for n in (8, 9):
            self.traits = (replace(self.traits[0], toe=n), *self.traits[1:])
            accepted = 0
            for anti in range(n + 1):
                for close in range(n + 1 - anti):
                    split = (("u", "b", "ANTI", anti), ("u", "b", "CLOSE", close),
                             hold("u", n - close - anti))
                    rows = self.attack(*(r for r in split if r[-1]))
                    self.assertEqual(sum(r[-1] for r in rows), n)
                    mode = "ASSAULT" if close >= (n + 1) // 2 else "PROBE"
                    self.assertEqual(probe(self.traits, rows), (("b", mode),) if close else ())
                    accepted += 1
            self.assertEqual(accepted, (n + 1) * (n + 2) // 2)

    def test_joint_close_counts_only_participants(self):
        for n, mode in ((3, "PROBE"), (4, "ASSAULT")):
            rows = (("u", "b", "CLOSE", n), hold("u", 8 - n), ("g", "b", "CLOSE", 3),
                    hold("g", 3), hold("h", 4))
            shares = assign(self.grid, self.guns, self.cards, "AX", "AX", self.stance, rows)
            self.assertEqual(probe(self.cards, shares), (("b", mode),))

    def test_sealed_stance_survives_retreat_without_reopening(self):
        moved = self.guns.update(replace(self.guns.unit("v"), at="far"))
        moved = moved.update(replace(moved.unit("j"), at="far"))
        rows = (hold("u", 8), hold("g", 6), hold("h", 4))
        self.assertEqual(assign(self.grid, moved, self.cards, "AX", "AX", self.stance,
                                rows, spent=("v", "j")), tuple(sorted(rows)))
        with self.assertRaises(ValueError):
            assign(self.grid, moved, self.cards, "AX", "AX", self.stance, rows)

    def test_counter_state_and_malformed_commands_fail_closed(self):
        for changes in (dict(combat=False), dict(attached=True), dict(reserve="I"),
                        dict(building=True), dict(parent="g"), dict(fighting=True),
                        dict(assigned=True), dict(stack=0)):
            s = self.seg.update(replace(self.seg.unit("u"), **changes))
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                positions(self.grid, s, self.traits, "AX", ())
        for orders in ([hold("u", 8)], (["u", "", "WITHHOLD", 8],), ("bad",), (("u",),),
                       (([], "", "WITHHOLD", 8),), (("u", {}, "CLOSE", 8),)):
            with self.assertRaises(ValueError):
                assign(self.grid, self.seg, self.traits, "AX", "AX", (), orders)
