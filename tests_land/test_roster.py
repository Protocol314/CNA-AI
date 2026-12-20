"""Synthetic short setup examples, with deliberately invented map labels."""
from copy import deepcopy
import unittest

from land import roster


def chart():
    def unit(rank, parent=None, side="CW", **extra):
        return dict(side=side, level=rank, assigned=parent, **extra)
    return dict(
        H=unit("division"), A=unit("brigade", "H", limit=1),
        B=unit("brigade", "H"), X=unit("battalion", "A"),
        Y=unit("battalion", "A"), Z=unit("company", "Y"),
        W=unit("company"), P=unit("company", side="AX"))


def entry(uid, *sites, **extra):
    return dict(id=uid, sites=list(sites), **extra)


def setup(*entries):
    return roster.expand(chart(), list(entries), approved=True)


class TestRoster(unittest.TestCase):
    def test_approval_and_ambiguity(self):
        for approval in (False, 1, "true"):
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                roster.expand(chart(), [entry("H", "a")], approved=approval)
        for key in ("block", "unconfirmed"):
            with self.assertRaises(ValueError):
                setup(entry("H", "a", **{key: True}))

    def test_nesting_and_split(self):
        entries = [entry("H", "b", "a"), dict(id="A", detached=["X"]),
                   entry("X", "c"), dict(id="Y", less=["Z"], assigned=["W"])]
        before = deepcopy(entries)
        result = setup(*entries)
        self.assertEqual(result, setup(*reversed(entries)))
        self.assertEqual(entries, before)
        self.assertEqual(list(result), ["A", "B", "H", "W", "X", "Y"])
        self.assertEqual(result["W"]["sites"], ["a", "b"])
        self.assertEqual(result["X"]["sites"], ["c"])
        self.assertEqual(result["X"]["assigned"], "A")
        self.assertEqual(result["X"]["parent"], "")
        self.assertIsNone(result["X"]["attached"])
        self.assertEqual(result["W"]["parent"], "Y")

    def test_attachment_does_not_reassign(self):
        r = setup(entry("A", "a", detached=["Y"]), entry("B", "b", attached=["Y"]))
        self.assertEqual((r["Y"]["assigned"], r["Y"]["attached"]), ("A", "B"))
        self.assertEqual(r["Z"]["sites"], ["b"])
        self.assertTrue(r["A"]["over"])

    def test_replacement_and_reassignment(self):
        r = setup(entry("A", "a", consists=["W"]), entry("B", "b", assigned=["Y"]))
        self.assertNotIn("X", r)
        self.assertEqual(r["Y"]["assigned"], "B")
        self.assertEqual(r["W"]["parent"], "A")
        self.assertEqual(r["Z"]["sites"], ["b"])
        self.assertFalse(r["A"]["over"])

    def test_overstrength(self):
        a = setup(entry("A", "a"))
        b = setup(entry("A", "a", less=["Y"], assigned=["W"]))
        c = setup(entry("A", "a", less=["Y"]))
        roster.guard(a, a)
        roster.guard(a, c)
        with self.assertRaises(ValueError):
            roster.guard(a, b)
        with self.assertRaises(ValueError):
            roster.guard(c, a)

    def test_detached_addition_and_parent_away(self):
        r = setup(entry("B", "v", assigned=["Y"], detached=["Y"]), entry("Y", "s"))
        self.assertEqual(r["Y"]["assigned"], "B")
        self.assertIsNone(r["Y"]["attached"])
        self.assertEqual(r["Z"]["sites"], ["s"])
        self.assertEqual(r["B"]["assigned"], "H")
        self.assertEqual(r["B"]["parent"], "")
        r["Z"]["sites"].append("other")
        self.assertEqual(r["Y"]["sites"], ["s"])

    def test_separate_roots_and_foreign_edges(self):
        r = setup(entry("A", "a"), entry("P", "b"))
        self.assertEqual(r["P"]["side"], "AX")
        self.assertEqual(r["A"]["side"], "CW")
        for rows in ([entry("B", "a", attached=["X"]), entry("A", "a")],
                     [entry("B", "a", assigned=["X"]), entry("A", "a")],
                     [entry("A", "a", assigned=["P"])],
                     [entry("A", "a", attached=["Y"])],
                     [entry("A", "a", consists=["A"])],
                     [entry("A", "a", detached=["W"]), entry("W", "w")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                setup(*rows)

    def test_guard_does_not_trust_updated_flags_or_charts(self):
        a = setup(entry("A", "a"))
        b = setup(entry("A", "a", attached=["W"]))
        for field, value in (("over", False), ("limit", True), ("attached", "X"),
                             ("parent", "H"), ("sites", [" "])):
            altered = deepcopy(a)
            altered["A"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                roster.guard(a, altered)
        with self.assertRaises(ValueError):
            roster.guard({}, b)
        with self.assertRaises(ValueError):
            roster.guard(None, b)
        with self.assertRaises(ValueError):
            roster.guard(setup(entry("B", "a")), setup(entry("B", "a", attached=["W"])))
        with self.assertRaisesRegex(ValueError, "UNRESOLVED_AZ_LIMIT"):
            roster.guard(a, setup(entry("A", "a"), entry("B", "a", attached=["W"])))

    def test_duplicate_or_missing(self):
        for rows in ([entry("A", "a"), entry("A", "b")],
                     [entry("A", "a"), entry("X", "a")],
                     [entry("A", "a", detached=["Y"])],
                     [entry("A", "a", less=["W"])],
                     [entry("A", "a", less=["X", "X"])],
                     [entry("A", "a", attached=["P"])],
                     [entry("A", "a", attached=["missing"])],
                     [entry("A", "a", consists=["W"], less=["X"])],
                     [entry("A", "a", attached=["W"]), entry("B", "a", attached=["W"])],
                     [entry("A", "a", assigned=["W"]), entry("B", "a", assigned=["W"])],
                     [entry("A", "a", assigned=["H"])],
                     [entry("A", "a", "a")], [entry("A")],
                     [entry("A", "a"), dict(id="B", less=[])]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                setup(*rows)

    def test_bad_chart(self):
        for patch in (dict(assigned="X"), dict(assigned="no"), dict(limit=True)):
            data = chart()
            data["A"].update(patch)
            with self.assertRaises(ValueError):
                roster.expand(data, [entry("A", "a")], approved=True)

    def test_may_preserve_but_not_introduce_inactive_superior(self):
        initial = setup(entry("A", "a"))
        roster.guard(initial, deepcopy(initial))
        other = deepcopy(initial)
        other["A"]["assigned"] = "missing"
        with self.assertRaises(ValueError):
            roster.guard(initial, other)
