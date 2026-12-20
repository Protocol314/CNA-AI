"""AG rail booking on an invented west-to-east corridor."""
from copy import deepcopy
import unittest

from land import rail
from land.kernel import Session, replay


def rider(at, n=1, kind="UNIT", **changes):
    return dict(at=at, start=at, spent=0, stack=n, kind=kind) | changes


def start(**changes):
    line = list("abcdef")
    params = dict(line=line, closed=[], hostile=[], zones=[], cut=[], capacity=4,
                  limits=dict.fromkeys(line, 15),
                  riders={"a": rider("a", 3), "b": rider("b", 2),
                          "c": rider("c", 4, "CARGO"), "f": rider("f", 4)})
    return rail.opening(**(params | changes))


def book(h, unit, destination):
    h.submit(f"trip{h.version}", h.version, "CW", "RAIL", [unit, destination])


class Rail(unittest.TestCase):
    def test_relay_reuses_capacity_not_riders(self):
        opened = start()
        h = Session(rail, opened)
        book(h, "a", "c")
        self.assertNotIn(["RAIL", ["b", "d"]], h.candidates("CW"))
        self.assertNotIn(["RAIL", ["a", "f"]], h.candidates("CW"))
        self.assertNotIn(["RAIL", ["a", "a"]], h.candidates("CW"))
        book(h, "c", "f")
        book(h, "f", "a")
        self.assertEqual(h.state["loads"], {"E": [3, 3, 4, 4, 4], "W": [4]*5})
        self.assertEqual(h.state["riders"]["c"]["at"], "f")
        self.assertEqual(h.state["riders"]["f"]["spent"], 0)
        h.submit("final", h.version, "CW", "END_RAIL", [])
        self.assertTrue(h.state["done"])
        self.assertEqual(h.candidates("CW"), [])
        self.assertEqual(h.record()["cursor"], 0)
        self.assertEqual(replay(rail, opened, 0, h.record()).state, h.state)
        self.assertEqual(opened["trips"], [])

    def test_closed_hostile_zone_break_the_whole_through_run(self):
        for name in ("closed", "hostile", "zones"):
            with self.subTest(name=name):
                h = Session(rail, start(**{name: ["c"]},
                                       riders={"a": rider("a"), "c": rider("c"),
                                               "d": rider("d"), "f": rider("f")}))
                for uid, dest in [("a", "c"), ("a", "f"), ("c", "b"), ("d", "b")]:
                    with self.assertRaises(ValueError):
                        book(h, uid, dest)
                book(h, "a", "b")
                with self.assertRaises(ValueError):
                    book(h, "d", "f")
                book(h, "f", "d")
                self.assertEqual(h.version, 2)

    def test_cut_uses_easternmost_combat_position(self):
        h = Session(rail, start(cut=["c", "a"]))
        self.assertEqual(h.candidates("CW"),
                         [["RAIL", ["f", "d"]], ["RAIL", ["f", "e"]], ["END_RAIL", []]])

    def test_start_expenditure_size_and_terminal_limits(self):
        h = Session(rail, start(
            riders={"big": rider("b", 5), "wrong": rider("c", start="d"),
                    "tired": rider("a", spent=1), "small": rider("b", 2)},
            limits=dict.fromkeys("abcdef", 12) | {"d": 1, "a": 2}))
        self.assertEqual(h.candidates("CW"),
                         [["RAIL", ["small", "c"]], ["RAIL", ["small", "e"]],
                          ["RAIL", ["small", "f"]], ["END_RAIL", []]])
        self.assertEqual(h.candidates("AX"), [])
        self.assertNotIn("riders", h.observe("AX"))
        before = h.record()
        with self.assertRaises(ValueError):
            h.submit("x", 0, "AX", "END_RAIL", [])
        self.assertEqual(before, h.record())

    def test_same_direction_can_be_reserved_in_reverse_submission_order(self):
        h = Session(rail, start())
        book(h, "c", "e")
        book(h, "a", "b")
        self.assertEqual(h.state["loads"]["E"], [3, 0, 4, 4, 0])
        self.assertNotIn(["RAIL", ["b", "d"]], h.candidates("CW"))
        book(h, "b", "c")
        self.assertEqual(h.state["loads"]["E"], [3, 2, 4, 4, 0])

    def test_bad_initial_inputs_and_tampered_ledger(self):
        for changes in ({"capacity": True}, {"cut": ["z"]}, {"closed": ["f", "f"]},
                        {"riders": {"x": rider("a", side="AX")}},
                        {"riders": {"x": rider("a", True)}}, {"limits": {"a": 1}},
                        {"line": list("aabcde")}, {"riders": {"x": rider("a", spent=False)}}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                start(**changes)
        h = Session(rail, start())
        book(h, "a", "d")
        for key in ("loads", "trips", "riders"):
            changed = deepcopy(h.state)
            if key == "loads":
                changed[key]["E"][1] -= 1
            elif key == "trips":
                changed[key] *= 2
            else:
                changed[key]["a"]["at"] = "a"
            with self.assertRaises(ValueError):
                rail.validate(changed)
