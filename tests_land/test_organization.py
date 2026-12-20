import unittest
from land import organization as o, hierarchy
from land.kernel import Session, replay
from tests_land.test_encounter import send


def roster(window="ORG"):
    def u(level, kind, home=None, held=None):
        return dict(side="CW", level=level, kind=kind, at="x", assigned=home, attached=held,
                    cpa=9, spent="0", cohesion=0, training=False)
    units = dict(d=u("division", "inf"), b=u("brigade", "inf", "d", "d"),
                 n=u("battalion", "line", "b"), m=u("battalion", "line"),
                 x=u("brigade", "inf"), c=u("company", "field"))
    def cap(slots, extra, total):
        return dict(slots=slots, extra=extra, total=total)
    caps = dict(d=cap({"inf":2}, {"inf":1, "field":1, "line":1}, 2),
                b=cap({"line":1}, {"line":1, "field":1}, 1),
                x=cap({"line":2}, {"line":1}, 1), n=cap({}, {"field":1}, 1),
                m=cap({}, {"field":1}, 1), c=cap({}, {}, 0))
    rules = dict(bonus_limit=5, collapse=-14, idle_gain=3, vacate_gain=1, static_cpa=4,
                 attach=[2, 3], detach=2)
    return o.opening(units, caps, rules, actor="CW", clock=[4, 2, 1], window=window)


class Organization(unittest.TestCase):
    def test_independent_paths_and_term(self):
        s = roster()
        h = Session(o, s)
        send(h, "CW", "ATTACH", "n", "x")
        self.assertEqual(h.state["units"]["n"]["spent"], "3")
        send(h, "CW", "DETACH", "n")
        self.assertEqual(h.state["units"]["n"]["assigned"], "b")
        self.assertEqual(h.state["units"]["n"]["spent"], "5")
        self.assertEqual(h.state["units"]["x"]["spent"], "5")
        early = hierarchy.snapshot(s["units"], h.state["events"], [4, 2, 1, 1])
        self.assertEqual((early["n"]["assigned"], early["n"]["attached"]), ("b", "x"))
        self.assertEqual(replay(o, s, 0, h.record()).state, h.state)

    def test_assignment_requires_attachment_and_open_slot(self):
        h = Session(o, roster())
        self.assertNotIn(["ASSIGN", ["m", "x"]], h.candidates("CW"))
        send(h, "CW", "ATTACH", "m", "b")
        self.assertNotIn(["ASSIGN", ["m", "b"]], h.candidates("CW"))
        send(h, "CW", "DETACH", "m")
        send(h, "CW", "ATTACH", "m", "x")
        send(h, "CW", "ASSIGN", "m", "x")
        self.assertEqual(h.state["units"]["m"]["assigned"], "x")
        self.assertNotIn(["ASSIGN", ["m", "b"]], h.candidates("CW"))

    def test_move_detach_locks_one_and_rejects_foreign_attachment(self):
        s = roster("MOVE")
        s["units"]["n"]["attached"] = "x"
        h = Session(o, s)
        self.assertNotIn(["ATTACH", ["m", "x"]], h.candidates("CW"))
        send(h, "CW", "SEPARATE", "n", "n")
        self.assertEqual(h.state["stopped"], ["n"])
        self.assertNotIn(["ATTACH", ["n", "b"]], h.candidates("CW"))

    def test_co_located_assignment_cost_and_cohesion(self):
        s = roster("OTHER")
        s["units"]["n"]["spent"] = "9"
        h = Session(o, s)
        send(h, "CW", "ATTACH", "n", "b")
        self.assertEqual(h.state["units"]["n"]["cohesion"], -2)
        self.assertEqual(h.state["units"]["b"]["spent"], "2")
        self.assertNotIn(["ASSIGN", ["n", "b"]], h.candidates("CW"))

    def test_ancestor_attachment_capacity(self):
        s = roster()
        s["caps"]["d"]["total"] = 0
        h = Session(o, s)
        self.assertNotIn(["ATTACH", ["m", "b"]], h.candidates("CW"))
        send(h, "CW", "ATTACH", "n", "b")
        self.assertNotIn(["ATTACH", ["c", "n"]], h.candidates("CW"))

    def test_occupies_slot_even_when_elsewhere(self):
        s = roster()
        s["units"]["n"]["at"] = "z"
        h = Session(o, s)
        self.assertNotIn(["ATTACH", ["n", "b"]], h.candidates("CW"))
        send(h, "CW", "ATTACH", "m", "b")
        self.assertNotIn(["ASSIGN", ["m", "b"]], h.candidates("CW"))

    def test_dissolution_preserves_independent_attachment(self):
        units = roster()["units"]
        units["n"]["attached"] = "x"
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            o.dissolve(units, ["b"], [4, 2, 1, 1], confirmed=False)
        outcome = o.dissolve(units, ["b"], [4, 2, 1, 1], confirmed=True)
        self.assertIsNone(outcome["units"]["n"]["assigned"])
        self.assertEqual(outcome["units"]["n"]["attached"], "x")
        self.assertNotIn("b", outcome["units"])
        self.assertEqual(outcome["retired"]["b"], units["b"])

    def test_authorized_swap_validates_both_slots_at_once(self):
        s = roster()
        s["units"]["m"]["assigned"] = "x"
        s["exchanges"] = [["n", "m"]]
        h = Session(o, s)
        send(h, "CW", "EXCHANGE", "n", "m")
        after = hierarchy.snapshot(s["units"], h.state["events"], [4, 2, 1, 1])
        self.assertEqual((after["n"]["assigned"], after["m"]["assigned"]), ("x", "b"))

    def test_reject_ambiguous_or_duplicate_permissions(self):
        s = roster()
        s["substitutes"] = ["mx"]
        with self.assertRaises(ValueError):
            Session(o, s)
        s = roster()
        s["exchanges"] = [["n", "m"], ["m", "n"]]
        with self.assertRaises(ValueError):
            Session(o, s)
        s["exchanges"].pop()
        for row in s["units"].values():
            row["side"] = "AX"
        with self.assertRaises(ValueError):
            Session(o, s)
        s = roster()
        s["units"]["c"]["kind"] = "line"
        with self.assertRaisesRegex(ValueError, "AMBIGUOUS_SLOT"):
            Session(o, s)
