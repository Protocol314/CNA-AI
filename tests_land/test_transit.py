import unittest

from land import transit as t
from land.kernel import Session, replay
from tests_land.test_wear import table


def truck(line, **changes):
    return dict(line=line, at="w", cpa=12, spent=0, fuel=4, ready=2,
                capacity=3, model="medium", nation="CW", bp="0", checked=-1) | changes


def freight(kind, space=5, **changes):
    return dict(kind=kind, at="w", space=space, on="", spent=0) | changes


def train():
    return dict(line=["w", "x", "y", "e"], closed=[], hostile=[], zones=[], cut=[],
                capacity=3, riders={"rail": dict(start="w", at="w", spent=0, stack=1, kind="UNIT")},
                limits={k: 6 for k in "wxye"})


def start(**overrides):
    defaults = dict(side="CW", fleet={"assigned": truck(1, target="unit"),
                "a": truck(2), "b": truck(3)}, goods={"unit": freight("UNIT"),
                "food": freight("CARGO", 2), "men": freight("REPL", 6)},
                network=[["w", "x", 3, 1], ["x", "y", 2, 1], ["y", "e", 2, 2]],
                tariffs={"ORG": 1, "MOVE": 2}, blocked=[], chart=table(), railroad=train())
    return Session(t, t.opening(**(defaults | overrides)), 2)


def go(h, *items, side="CW"):
    for item in items:
        if isinstance(item, str):
            item = (item, [])
        h.submit(f"ag{h.version}", h.version, side, *item)


class Transit(unittest.TestCase):
    def test_complete_chain(self):
        h = start()
        initial = h.state
        go(h, ("LOAD", ["assigned", "unit"]), "END_ORG", ("DRIVE", [["assigned"], ["x"]]),
           ("UNLOAD", ["unit"]), "END_G", ("LOAD", ["a", "food"]), ("LOAD", ["b", "men"]),
           ("DRIVE", [["a", "b"], ["x", "y"]]), ("UNLOAD", ["men"]),
           ("DRIVE", [["a"], ["e"]]), "END_H", ("RAIL", ["rail", "y"]), "END_RAIL")
        s = h.state
        self.assertEqual(s["phase"], "DONE")
        self.assertEqual(s["goods"]["unit"]["at"], "x")
        self.assertEqual(s["goods"]["food"]["at"], "e")
        self.assertEqual(s["goods"]["men"]["at"], "y")
        self.assertEqual(s["rail"]["riders"]["rail"]["at"], "y")
        self.assertEqual(s["fleet"]["a"]["spent"], 9)
        self.assertEqual(replay(t, initial, 2, h.record()).state, s)

    def test_unassigned_cannot_take_a_unit_or_move_in_g(self):
        h = start()
        go(h, "END_ORG")
        self.denied(h, "DRIVE", [["a"], ["x"]])
        go(h, "END_G")
        self.denied(h, "LOAD", ["b", "unit"])
        self.denied(h, "DRIVE", [["assigned"], ["x"]])
        self.denied(h, "DRIVE", [["b", "a"], ["x"]])

    def denied(self, h, op, args):
        before = h.record()
        with self.assertRaises(ValueError):
            go(h, (op, args))
        self.assertEqual(before, h.record())

    def test_no_overload_or_double_use(self):
        h = start()
        go(h, ("LOAD", ["a", "men"]))
        self.denied(h, "LOAD", ["a", "food"])
        self.denied(h, "LOAD", ["b", "men"])
        self.denied(h, "DRIVE", [["a"], ["x"]])
        self.denied(h, "RAIL", ["rail", "e"])

    def test_convoy_closes_on_budget_and_fuel(self):
        h = start(fleet={"a": truck(2, cpa=5), "b": truck(3, fuel=0)})
        go(h, "END_ORG", "END_G")
        self.denied(h, "DRIVE", [["b"], ["x"]])
        self.denied(h, "DRIVE", [["a"], ["y"]])
        go(h, ("DRIVE", [["a"], ["x", "y"]]))
        self.denied(h, "DRIVE", [["a"], ["e"]])

    def test_completed_group_is_not_rolled_twice(self):
        h = start()
        go(h, "END_ORG", "END_G", ("DRIVE", [["a"], ["x"]]))
        self.denied(h, "DRIVE", [["b"], ["x"]])
        go(h, ("DRIVE", [["b"], ["x", "y"]]))
        self.assertEqual(h.state["fleet"]["b"]["bp"], "2")

    def test_rail_reservations_cannot_share_a_truck_manifest(self):
        bad = train()
        bad["riders"]["unit"] = bad["riders"].pop("rail")
        with self.assertRaises(ValueError):
            start(railroad=bad)

    def test_stop_loss_and_stranded_freight(self):
        chart = table()
        chart["bar"]["truck"] = 0
        for pct, cells in chart["rows"]:
            cells[-1] = [11, 22] if pct == 80 else None
        h = start(network=[["w", "x", 2, 19]], fleet={"a": truck(2, ready=5),
                  "relief": truck(2, at="x", ready=3)}, chart=chart)
        go(h, "END_ORG", "END_G", ("LOAD", ["a", "men"]), ("DRIVE", [["a"], ["x"]]))
        self.assertEqual(h.state["phase"], "LOSS")
        go(h, h.candidates("CW")[0])
        self.assertEqual(h.state["fleet"]["a"]["ready"] + h.state["broken"]["a"], 5)
        self.assertTrue(h.state["goods"]["men"]["stranded"])
        go(h, ("LOAD", ["relief", "men"]))
        self.assertFalse(h.state["goods"]["men"].get("stranded"))

    def test_resume_checks_identity_and_charges(self):
        h = start()
        go(h, "END_ORG", "END_G", ("LOAD", ["a", "food"]), ("DRIVE", [["a"], ["x"]]))
        for key, value in (("fuel", 8), ("spent", 0), ("at", "w")):
            s = h.state
            s["fleet"]["a"][key] = value
            with self.assertRaises(ValueError):
                Session(t, s)
        s = h.state
        s["rail"]["riders"]["unit"] = s["rail"]["riders"].pop("rail")
        s["rail"]["origins"]["unit"] = s["rail"]["origins"].pop("rail")
        with self.assertRaises(ValueError):
            Session(t, s)
        with self.assertRaises(ValueError):
            Session(t, h.state | {"side": "AX"})

    def test_zero_rail_load_requires_special_rules(self):
        empty = train()
        empty["riders"]["rail"]["stack"] = 0
        with self.assertRaises(ValueError):
            start(railroad=empty)

    def test_shared_input_objects_are_separate_vehicles(self):
        x = truck(2)
        h = start(fleet={"a": x, "b": x})
        go(h, "END_ORG", "END_G", ("DRIVE", [["a"], ["x"]]))
        self.assertEqual(h.state["fleet"]["b"]["at"], "w")

    def test_axis_has_no_rail_window_and_cannot_enter_blocked_site(self):
        h = start(side="AX", railroad=None, blocked=["x"])
        go(h, "END_ORG", "END_G", side="AX")
        self.assertFalse(h.candidates("CW"))
        self.assertNotIn(["DRIVE", [["a"], ["x"]]], h.candidates("AX"))
        go(h, "END_H", side="AX")
        self.assertEqual(h.state["phase"], "DONE")
