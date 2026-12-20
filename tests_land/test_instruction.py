"""Synthetic stage lengths, strengths, locations and student records."""
from copy import deepcopy
import json
import unittest

from land.instruction import advance, validate


def unit(**values):
    return dict(side="CW", at="camp", kind="infantry", level="battalion", steps=8,
                maximum=20, base=2, ceiling=2, progress=0, spent="0") | values


def pool(**values):
    return dict(side="CW", at="camp", kind="infantry", count=9, progress=0,
                trained=False, spent="0") | values


class InstructionTest(unittest.TestCase):
    def setUp(self):
        self.rules = dict(schools={"CW":["camp"], "AX":["port"]},
                          periods=dict(infantry=4, gun=2, tank=8, recon=7),
                          morale_period=4, instructor_ratio=[2, 5])
        self.units = {"t":unit(), "s":unit(base=0, level="brigade", progress=3),
                      "a":unit(side="AX", at="port", kind="tank")}
        self.points = {"i":pool(progress=3), "g":pool(kind="gun"),
                       "p":pool(kind="tank", side="AX", at="port")}

    def step(self, **entries):
        return advance(self.units, self.points, self.rules, entries)

    def test_mixed_batch_preserves_inputs_and_one_period(self):
        old = deepcopy((self.units, self.points, self.rules))
        u, p, log = self.step(s="t", p="a", g="", i="t")
        self.assertEqual((self.units, self.points, self.rules), old)
        self.assertEqual(u["s"], self.units["s"] | dict(base=1, progress=0))
        self.assertEqual(u["t"], self.units["t"])
        self.assertEqual(p["i"], self.points["i"] | dict(trained=True, progress=4))
        self.assertEqual(p["p"], self.points["p"] | dict(progress=1))
        self.assertEqual([r["student"] for r in log], list("gips"))
        self.assertEqual([r["status"] for r in log],
                         ["PROGRESS", "TRAINED", "PROGRESS", "IMPROVED"])
        self.assertEqual(json.loads(json.dumps(log)), log)
        self.assertEqual((u, p, log), self.step(i="t", g="", p="a", s="t"))
        with self.assertRaises(ValueError):
            advance(u, p, self.rules, {"i":"t"})

    def test_ceiling_terminates_morale_only(self):
        self.units["s"]["base"] = 1
        u, p, _ = self.step(s="t")
        self.assertEqual(p, self.points)
        self.assertEqual(u["s"]["base"], 2)
        with self.assertRaises(ValueError):
            advance(u, p, self.rules, {"s":"t"})

    def test_interruption_keeps_prior_progress(self):
        for key in ("s", "i", "t"):
            with self.subTest(key=key):
                self.setUp()
                (self.units | self.points)[key]["spent"] = "5/7"
                u, p, log = self.step(s="t", i="t")
                for row in log:
                    k = row["student"]
                    if key in ("t", k):
                        self.assertEqual(row["status"], "INTERRUPTED")
                        self.assertEqual((u | p)[k], (self.units | self.points)[k])
                    else:
                        self.assertNotEqual(row["status"], "INTERRUPTED")

    def test_teacher_and_school_eligibility(self):
        for change in [dict(steps=7), dict(steps=0), dict(base=1), dict(side="AX"),
                       dict(at="remote"), dict(kind="hq"), dict(level="company"),
                       dict(combat=False), dict(kind="tank")]:
            self.units["t"] = unit(**change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.step(s="t")
        self.units["t"] = unit()
        self.units["s"].update(has_tanks=True)
        with self.assertRaises(ValueError):
            self.step(s="t")
        self.units["t"]["kind"] = "tank"
        self.step(s="t")
        self.rules["schools"]["CW"] = []
        with self.assertRaises(ValueError):
            self.step(s="t")

    def test_no_overlapping_roles_or_unauthorized_waiver(self):
        for entries in [dict(s="s"), dict(t="s", s="t"), dict(s="i"),
                        dict(i=""), dict(s=""), dict(x="t"), dict(p="t")]:
            with self.assertRaises(ValueError):
                self.step(**entries)
        self.units["s"]["steps"] = 0
        validate(self.units, self.points, self.rules)
        with self.assertRaises(ValueError):
            self.step(s="t")
        self.units["s"] = unit(side="AX", at="port", kind="tank", base=0)
        with self.assertRaises(ValueError):
            self.step(s="a")

    def test_malformed_records_and_counters(self):
        for updates in (dict(spent="2/4"), dict(spent="-1"), dict(spent=0), dict(steps=True),
                        dict(progress=4), dict(ceiling=-1), dict(maximum=0)):
            with self.assertRaises(ValueError):
                validate(self.units | {"s":self.units["s"] | updates}, self.points, self.rules)
        for updates in (dict(count=False), dict(trained=True), dict(progress=4), dict(count=0)):
            with self.assertRaises(ValueError):
                validate(self.units, self.points | {"i":pool(**updates)}, self.rules)
        with self.assertRaises(ValueError):
            validate(self.units, self.points | {"s":pool()}, self.rules)
        for change in (dict(instructor_ratio=[2, 0]), dict(instructor_ratio=[True, 1]),
                       dict(periods={}), dict(morale_period=False)):
            with self.assertRaises(ValueError):
                validate(self.units, self.points, self.rules | change)
