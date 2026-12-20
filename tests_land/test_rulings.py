"""AY. The restricted chart bands are replaced by invented two-sided dice."""
from copy import deepcopy
import unittest

from land import rulings as r


class RulingsTest(unittest.TestCase):
    def setUp(self):
        self.old = {"-2": [[21, 0], [22, None]], "-1": [[11, None], [22, 2]],
                    "0": [[22, -2]], "1": [[12, 2], [22, 1]]}
        self.a = {"1": [[11, 2], [12, 2], [21, 1], [22, 1]],
                  "2": [[11, 2], [12, 2], [21, 2], [22, 0]]}
        self.b = deepcopy(self.a)
        self.rules = dict(faces=2, high_row=2, low_row=-3, min_morale=-1, max_morale=1,
                          surrender_row=-2, forced_row=-2, ratio=5, fallback=-6)
        self.command = dict(faces=2, absent_sum=2, absent_initiative=4,
                            morale_bonus=1, cpa_bonus=8)
        self.link = dict(id="x", status="SUPPORTED", strict="UNRESOLVED", match="EXACT",
                         applied_private=False, project_effect=False)
        self.confirmed = dict(id="x", status="SUPPORTED", strict="UNRESOLVED", applied=False)

    def join(self):
        return r.join(self.old, self.a, self.b, self.rules)

    def test_join_compacts_new_rows_preserving_old_outcomes(self):
        before = deepcopy(self.old)
        table = self.join()
        self.assertEqual(table["2"], [[21, 2], [22, 0]])
        table["0"].clear()
        self.assertEqual(self.old, before)
        self.assertEqual(r.scan(self.join(), self.rules), {
            "checked":24, "explicit":5, "gaps":[[-1, 11]], "numeric":18})

    def test_missing_duplicate_and_wrong_order_are_never_interpolated(self):
        original = deepcopy(self.a)
        for bad in ([], original["1"][:-1], original["1"][::-1],
                    [[11, 2]] * 4, [[11, False], [12, 2], [21, 2], [22, 2]]):
            self.a["2"] = self.b["2"] = bad
            with self.assertRaises(ValueError):
                self.join()

    def test_double_entry_and_previous_overlap_must_agree(self):
        self.b["2"][3][1] = 1
        with self.assertRaisesRegex(ValueError, "AY_READINGS"):
            self.join()
        self.b = deepcopy(self.a)
        self.old["1"][0][1] = 1
        with self.assertRaisesRegex(ValueError, "AY_OVERLAP"):
            self.join()

    def test_no_bad_labels_or_missing_row(self):
        for key in ("01", "+2", "3", "0", "-3"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                r.join(self.old, self.a | {key:self.a["1"]}, self.b, self.rules)
        del self.old["-1"]
        with self.assertRaises(ValueError):
            self.join()

    def judge(self, level=9, **more):
        args = dict(camp="AX", base=1, cohesion=level, dice=[1, 1], rules=self.rules)
        return r.adjust(self.join(), **(args | more))

    def test_command_only_after_ordinary_cap_and_explicit_preview(self):
        self.assertEqual(self.judge()["rating"], 1)
        report = dict(available=True, stacked=True, dice=[1, 2], rules=self.command)
        with self.assertRaisesRegex(ValueError, "UNRESOLVED_AY_COMMAND"):
            self.judge(command=report)
        result = self.judge(command=report, preview=True)
        self.assertEqual((result["rating"], result["shift"], result["bonus"]), (2, 2, 1))
        self.assertTrue(result["preview"])
        for change in (dict(dice=[1, 1]), dict(stacked=False), dict(available=False, dice=[])):
            self.assertEqual(self.judge(command=report | change, preview=True)["rating"], 1)
        with self.assertRaises(ValueError):
            self.judge(command=report, preview=True, camp="CW")

    def test_gap_stays_blocked_and_surrender_has_no_command_bonus(self):
        with self.assertRaisesRegex(ValueError, "UNRESOLVED_MORALE_GAP"):
            self.judge(-1)
        report = dict(available=True, stacked=True, dice=[1, 2], rules=self.command)
        out = self.judge(-9, command=report, preview=True)
        self.assertTrue(out["surrender"])
        self.assertEqual((out["rating"], out["bonus"]), (0, 0))
        with self.assertRaises(ValueError):
            self.judge(command=report | dict(stacked=True, other=0), preview=True)

    def test_link_status_locks_and_distinguishes_scope(self):
        a, b = self.link, self.confirmed
        self.assertEqual(r.links([a], [b], ["x"])["private"], 0)
        self.assertEqual(r.links([a | dict(status="APPLIED_PRIVATE", applied_private=True)],
                                 [b | dict(status="APPLIED_PRIVATE", applied=True)], ["x"])["private"], 1)
        for bad in (dict(status="SPLIT"), dict(applied_private=True), dict(project_effect=True),
                    dict(strict="READY"), dict(id="y"), dict(match="GUESSED"), dict(applied_private=0)):
            with self.assertRaises(ValueError):
                r.links([a | bad], [b], ["x"])

    def test_bad_surrender_range_never_changes_a_gap_into_surrender(self):
        for value in (0, -1, False):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.judge(-1, base=0, rules=self.rules | dict(surrender_row=value))

    def test_injected_approvals_rejected_even_on_link(self):
        for key in ("approved", "strict_approved", "propagate", "applied"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                r.links([self.link | {key:True}], [self.confirmed], ["x"])
        with self.assertRaises(ValueError):
            r.links([self.link], [self.confirmed | dict(approved=True)], ["x"])

    def test_inventory_omission_and_duplicate_rejected(self):
        a, b = self.link, self.confirmed
        for args in (([a, a], [b], ["x"]), ([a], [b, b], ["x"]), ([], [b], ["x"]),
                     ([a], [b], ["x", "x"]), ([a], [b], ["x", "y"])):
            with self.assertRaises(ValueError):
                r.links(*args)

    def test_unmatched_locator_cannot_authorize_a_revision(self):
        a = self.link | dict(status="APPLIED_PRIVATE", applied_private=True)
        b = self.confirmed | dict(status="APPLIED_PRIVATE", applied=True)
        for how in ("MISSING", "EXTERNAL", "SUBLABEL"):
            with self.assertRaises(ValueError):
                r.links([a | dict(match=how)], [b], ["x"])

    def test_holes_do_not_start_surrender_ranges_with_wrong_threshold(self):
        for label in (-1, -2):
            old = self.join()
            old[str(label)] = [[11, None], [12, -2], [22, None]]
            with self.assertRaises(ValueError):
                r.adjust(old, camp="CW", base=0, cohesion=label, dice=[1, 1],
                         rules=self.rules | dict(surrender_row=label))
