"""AZ. Fictitious clocks, short scenario labels and unit evidence."""
from copy import deepcopy
import unittest

from land import scenarios as sc
from land.kernel import digest


def period(**patch):
    defaults = dict(case="alpha", start=[9,2], ends=[[11,1]], calendar=[[9,2],[11,1]],
                    holder="CW", through=[9,3])
    return sc.window(**(defaults | patch))


def entry(code="u", side="AX", physical="f", **extra):
    return dict(id=code, side=side, physical=physical, at=[8,2],
                hold=[], activated=False) | extra


class ScenarioTests(unittest.TestCase):
    def test_inclusive_partial_turns_and_initiative(self):
        w = period()
        self.assertEqual(w["length"], 6)
        self.assertEqual([sc.at(w, i)["date"] for i in range(w["length"])],
                         [[9,2],[9,3],[10,1],[10,2],[10,3],[11,1]])
        self.assertEqual([sc.at(w, i)["initiative"] for i in range(6)],
                         ["CW", "CW", "NORMAL", "NORMAL", "NORMAL", "NORMAL"])
        self.assertFalse(sc.at(w, 4)["final"])
        self.assertTrue(sc.at(w, 5)["final"])
        for invalid in (-1, 6, False):
            with self.assertRaises(ValueError):
                sc.at(w, invalid)

    def test_historical_and_optional_roll_are_separate_profiles(self):
        a = period(holder="AX?", through=[9,2])
        b = period(holder="AX?", through=[9,2], roll=True)
        self.assertEqual(sc.at(a, 0)["initiative"], "AX")
        self.assertEqual(sc.at(b, 0)["initiative"], "ROLL")
        self.assertNotEqual(a["seal"], b["seal"])
        with self.assertRaises(ValueError):
            period(roll=True)
        with self.assertRaises(ValueError):
            period(holder="CW?")

    def test_explicit_repeated_initiative_is_not_a_forced_holder(self):
        w = period(holder="CW?", through=[9,2], later="ROLL")
        self.assertEqual(sc.at(w, 0)["initiative"], "CW")
        self.assertTrue(all(sc.at(w, k)["initiative"] == "ROLL" for k in range(1, 6)))
        with self.assertRaises(ValueError):
            period(later="CW")

    def test_no_automatic_end_selection(self):
        for ends in ([[10,3]], [[11,1],[10,3]]):
            with self.assertRaisesRegex(ValueError, "UNRESOLVED_AZ_END"):
                period(ends=ends)
            w = period(ends=ends, select="CALENDAR")
            self.assertEqual(w["length"], 6)
            self.assertTrue(w["conflict"])
            self.assertFalse(w["strict"])
        self.assertEqual(period(ends=[[10,3]], select="TEXT")["length"], 5)
        with self.assertRaises(ValueError):
            period(ends=[[10,3],[11,1]], select="TEXT")
        with self.assertRaises(ValueError):
            period(select="CALENDAR")

    def test_invalid_or_forged_phase_limits(self):
        for bad in (dict(case="64.2"), dict(case="60.22", mode="CAMPAIGN"),
                    dict(calendar=[[8,2],[11,1]]), dict(through=[12,1]), dict(ends=[]),
                    dict(through=[9,1]), dict(ends=[[10,1],[10,1]]), dict(roll=1),
                    dict(start=[False,2]), dict(ends=[[112,2]]), dict(ends=[[9,1]])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                period(**bad)
        w = period()
        w["length"] += 1
        w["seal"] = digest({k:v for k,v in w.items() if k != "seal"})
        with self.assertRaises(ValueError):
            sc.at(w, 0)

    def test_short_modes_have_distinct_data_boundaries(self):
        values = [period(mode=k) for k in sc.MODES]
        self.assertEqual(len({w["seal"] for w in values}), 4)
        for w in values:
            self.assertEqual(w["profile"], "DEV-SHORT")
            self.assertFalse(w["strict"])
            self.assertFalse(w["ranked"])

    def test_start_identity_does_not_prove_activation(self):
        roster = [entry(), entry("v","CW","g", at=[10,1]),
                  entry("w","CW","h", hold=["TIME"])]
        old = deepcopy(roster)
        result = sc.check_ids(period(), roster)
        self.assertEqual(result, {"u":"CANDIDATE", "v":"FUTURE", "w":"HOLD"})
        self.assertEqual(roster, old)
        for bad in (entry(activated=True), entry(at=[0,1]), entry(hold=False),
                    entry(side="other"), entry(id="v", physical="g", hold=[True])):
            with self.assertRaises(ValueError):
                sc.check_ids(period(), [bad])

    def test_duplicate_face_or_name_cannot_be_allocated_twice(self):
        for pair in (entry("u","CW","g"), entry("v","CW","f")):
            with self.assertRaises(ValueError):
                sc.check_ids(period(), [entry(),pair])

    def test_only_short_sections_or_named_synthetic_examples(self):
        for case in ("064.1", "[64.1]", "§64", "64", "64.2", "65.05", "6.1", "CNA FULL"):
            with self.subTest(case=case), self.assertRaises(ValueError):
                period(case=case)
        with self.assertRaises(ValueError):
            period(start=[1,1], ends=[[111,3]], calendar=[[1,1],[111,3]])
