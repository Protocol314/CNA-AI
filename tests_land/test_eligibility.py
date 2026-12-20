"""Invented parent IDs, assignment exceptions, symbols and boundary dates."""
from copy import deepcopy
import unittest

from land.eligibility import capacity, morale_source, qualify


def unit(level, side="CW", **changes):
    return dict(level=level, side=side, at="x", assigned=None, attached=None,
                kind=level, hq=False, shell=False) | changes


def limits(n):
    own = dict(slots={"battalion":2}, extra={"battalion":n}, total=n)
    empty = dict(slots={}, extra={}, total=0)
    return {"p":own, "a":empty, "b":empty, "c":empty}


class EligibilityTest(unittest.TestCase):
    def setUp(self):
        self.roster = {"p":unit("brigade", hq=True),
                       "a":unit("battalion", assigned="p", at="y"),
                       "b":unit("battalion", assigned="p", attached="p"),
                       "c":unit("battalion", attached="p")}
        self.ex = [dict(id="source-"+k, rule="D07", kind="ASSIGNMENT", at=[1,1],
                        subject=k, parent="p", until=None, applied=False, hold="H03")
                   for k in "ab"]
        self.div = {"d":unit("division", "AX"), "s":unit("brigade", "AX", assigned="d"),
                    "h":unit("brigade", "AX", attached="d", hq=True)}
        self.symbols = {"v":"toy", "q":"toy"}

    def project(self, stamp, **kw):
        return capacity(self.roster, limits(3), limits(1), stamp, [[7,2],[7,3]], self.ex, **kw)

    def test_transition_never_substitutes_one_relationship_for_another(self):
        old = deepcopy(self.roster)
        for date, period in [([7,1], "BEFORE"), ([8,1,1], "AFTER")]:
            row = self.project(date)
            self.assertEqual(row["period"], period)
            self.assertEqual(row["counts"]["p"], dict(assigned={"battalion":2}, extra=["c"]))
            self.assertFalse(row["approved"])
        for date in [[7,2],[7,3]]:
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                self.project(date)
            for mode in ("BEFORE","AFTER"):
                self.assertEqual(self.project(date,assumption=mode)["period"],mode)
        self.assertEqual(self.roster, old)

    def test_closed_exception_pair_and_no_inferred_expiry(self):
        self.ex[0]["until"] = [8,1]
        with self.assertRaises(ValueError):
            self.project([8,1])
        self.ex[0]["until"] = None
        self.roster["a"]["assigned"] = None
        with self.assertRaises(ValueError):
            self.project([8,1])
        self.ex.append(dict(self.ex[0], subject="c"))
        with self.assertRaises(ValueError):
            self.project([7,1])

    def test_qualification_depends_on_attachment(self):
        row = qualify(self.div, "d")
        self.assertEqual(row["assigned"], ["s"])
        self.assertEqual(row["attached"], ["h"])
        self.assertEqual(row["brigades"], ["h"])
        self.assertFalse(row["approved"])
        self.div["h"]["shell"] = True
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            qualify(self.div, "d")

    def test_exact_special_pair_without_generalization(self):
        self.div["v"] = unit("brigade","AX",special="toy",attached="d")
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            qualify(self.div, "d", exception=self.symbols)
        opts = dict(exception=self.symbols, assumption="D20")
        self.assertEqual(qualify(self.div, "d", **opts)["brigades"], ["h","v"])
        for patch in [dict(special="TOY"), dict(shell=True),dict(hq=None)]:
            altered = self.div | {"v":self.div["v"] | patch}
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                qualify(altered, "d", **opts)
        self.div["z"] = self.div["v"].copy()
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            qualify(self.div, "d", **opts)

    def test_morale_uses_the_current_force(self):
        self.assertEqual(morale_source(self.roster, "b"), "p")
        self.roster["q"] = unit("brigade")
        self.roster["b"]["attached"] = "q"
        self.assertEqual(morale_source(self.roster, "b"), "q")
        self.roster["b"]["attached"] = None
        self.roster["b"]["independent"] = True
        self.assertEqual(morale_source(self.roster, "b"), "b")

    def test_brigade_and_battalion_follow_current_division(self):
        u = self.div | {"bn":unit("battalion", "AX", assigned="h")}
        self.assertEqual(morale_source(u, "s"), "d")
        self.assertEqual(morale_source(u, "bn"), "d")
        u["s"]["independent"] = True
        self.assertEqual(morale_source(u, "s"), "s")
        u["h"]["independent"] = True
        with self.assertRaises(ValueError):
            morale_source(u, "bn")

    def test_eliminated_or_absent_not_attached(self):
        for change in [dict(steps=0), dict(withdrawn=True), dict(alive=False), dict(lost=True),
                       dict(attached_unknown=True)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                qualify(self.div | {"h":self.div["h"] | change}, "d")
