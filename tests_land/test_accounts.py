"""AJ synthetic company accounts, command hierarchy and reserve ceilings."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
import unittest

from land import accounts as a


RULES = dict(bonus_limit=7, collapse=-18, idle_gain=3, vacate_gain=2, static_cpa=4)


def unit(parent=None, **changes):
    return dict(side="CW", parent=parent, size=1, cpa=9, transport=None, cohesion=0,
                spent="0", training=False) | changes


def formation():
    return dict(top=unit(size=8, cpa=0), wing=unit("top", size=4),
                high=unit("wing", size=2, cohesion=2, spent="5/2"),
                low=unit("wing", size=2, cohesion=-4, transport=7),
                small=unit("wing", size=1, cohesion=-9, cpa=6, spent="1/3"),
                peer=unit("top", size=4, cohesion=3), other=unit(side="AX"))


class Accounts(unittest.TestCase):
    def test_separate_ids_can_share_an_input_template(self):
        s = dict.fromkeys(("a", "b"), unit())
        paid = a.charge(s, "a", RULES, "MOVE", "3")
        self.assertEqual((paid["a"]["spent"], paid["b"]["spent"]), ("3", "0"))
        self.assertIsNot(paid["a"], paid["b"])

    def test_nested_summary_without_rewriting_accounts(self):
        s = formation()
        self.assertEqual(a.leaves(s, "top"), ["high", "low", "peer", "small"])
        self.assertEqual(a.leaves(s, "other"), ["other"])
        self.assertEqual(a.summary(s, "wing", RULES), dict(cpa=6, cohesion=-1, spent="5/2"))
        self.assertEqual(a.summary(s, "top", RULES), dict(cpa=6, cohesion=1, spent="5/2"))
        self.assertEqual(s, formation())

    def test_per_leaf_payment_and_penalty_are_atomic(self):
        s = formation()
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            a.charge(s, "top", RULES, "ATTACK", "7")
        self.assertEqual(s, formation())
        paid = a.charge(s, "top", RULES, "DEFEND", "1/2", penalty=2)
        self.assertEqual(paid["high"], s["high"] | dict(spent="3", cohesion=0))
        self.assertEqual(paid["small"], s["small"] | dict(spent="5/6", cohesion=-11))
        for k in ("top", "wing", "other"):
            self.assertEqual(paid[k], s[k])
            self.assertIsNot(paid[k], s[k])
        self.assertEqual(s, formation())

    def test_charge_uses_effective_individual_allowances(self):
        s = dict(hq=unit(cpa=0), x=unit("hq", size=2, cpa=0, transport=6),
                 y=unit("hq", cpa=14, transport=5, spent="3"))
        t = a.charge(s, "hq", RULES, "MOVE", "6", penalty=1)
        self.assertEqual((t["x"]["cohesion"], t["y"]["cohesion"]), (-1, -5))
        t = a.charge(t, "hq", RULES, "ATTACK", "1")
        self.assertEqual((t["x"]["cohesion"], t["y"]["cohesion"]), (-2, -6))

    def test_released_reserve_odd_cpa_and_cumulative_costs(self):
        for rate, spent, extra, stage in product(range(1, 10), range(5), range(5), (1, 2)):
            s = {"v": unit(cpa=rate, spent=str(spent))}
            if spent + extra <= rate // stage:
                t = a.charge(s, "v", RULES, "ATTACK", str(extra), reserve=stage)
                self.assertEqual(Fraction(t["v"]["spent"]), spent + extra)
            else:
                with self.assertRaises(ValueError):
                    a.charge(s, "v", RULES, "ATTACK", str(extra), reserve=stage)

    def test_nonparticipating_and_training_recovery(self):
        s = dict(root=unit(cohesion=-7), idle=unit("root", cohesion=-7),
                 training=unit("root", training=True, cohesion=-5),
                 used=unit("root", spent="1/5", cohesion=-6))
        t = a.close(s, RULES)
        self.assertEqual([t[k]["cohesion"] for k in s], [-7, -4, -5, -6])
        self.assertEqual(t["used"]["spent"], "0")
        self.assertEqual(s["used"]["spent"], "1/5")

    def test_tie_and_collapse(self):
        s = dict(top=unit(), x=unit("top"), y=unit("top", cohesion=-1))
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            a.summary(s, "top", RULES)
        s = dict(x=unit(cohesion=RULES["collapse"]+1))
        t = a.charge(s, "x", RULES, "ATTACK", "0", penalty=3)
        self.assertEqual(t["x"]["cohesion"], RULES["collapse"]-2)
        for activity in ("MOVE", "ATTACK", "DEFEND"):
            with self.assertRaises(ValueError):
                a.charge(t, "x", RULES, activity, "0")

    def test_malformed_inputs(self):
        for bad in (dict(transport=False), dict(cpa=0), dict(parent="v"),
                    dict(training=1), dict(spent="2/2"), dict(size=-1), dict(side="UNK")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                a.validate(dict(v=unit(**bad)), RULES)
        for s in [dict(v=unit("u"), u=unit("v")), dict(v=unit("u")),
                  dict(v=unit("u"), u=unit(side="AX"))]:
            with self.assertRaises(ValueError):
                a.leaves(s, "v")
        s = dict(v=unit())
        original = deepcopy(s)
        for value in ("-1", "1/0", ".1", "01", "1/1", True, 1):
            with self.assertRaises(ValueError):
                a.charge(s, "v", RULES, "MOVE", value)
        for args in (dict(reserve=True), dict(reserve=4), dict(penalty=-1), dict(penalty=False)):
            with self.assertRaises(ValueError):
                a.charge(s, "v", RULES, "ATTACK", "1", **args)
        self.assertEqual(s, original)
