from copy import deepcopy
import unittest

from land import end_roster
from land.kernel import digest
from tests_land.test_absence import order, sample
from tests_land.test_service import ok, row, unit
from tests_land.test_victory import unit as force


def setup():
    s = sample()
    members = {k:unit(k) for k in ("other","h","p","q")}
    members["p"]["parent"] = "h"
    book = dict(proof=digest("case"),units=members,
                events=[row("duty",15,"h",checks=ok("h","p")),
                        row("exit",17,"q",checks=ok("q")),
                        row("call",25,"q",prior=["exit"])])
    return dict(book=book,changes=[dict(event="duty",leader="h",at=[12,1])],proof=s["proof"],
                calendar=s["calendar"],config=s["config"],held=False,
                orders=[],production=s["production"],
                units={"other":force("d","CW"),"q":force("b","CW"),"x":force("a")})


def close(v):
    return end_roster.compare(v,expected=digest(v))


class EndRosterTests(unittest.TestCase):
    def test_terminal_match(self):
        r = close(setup())
        self.assertEqual(r["common"]["winner"],"CW")
        self.assertEqual(r["common"]["total_half"],{"AX":8,"CW":26})
        self.assertEqual(r["present"],["other","q"])
        self.assertEqual(r["remaining"],["h","p"])
        self.assertEqual(r["common"]["withdrawal_half"],0)
        self.assertFalse(r["approved"])

    def test_score_excludes_unreturned_volunteer(self):
        v = setup()
        del v["units"]["other"]
        v["orders"] = [order("other",at=[90,3])]
        r = close(v)
        self.assertEqual(r["common"]["withdrawal_half"],8)
        self.assertEqual(r["common"]["location"]["CW"],0)

    def test_partial_week_retains_both_projections(self):
        v = setup()
        v["orders"] = [order("other",at=[4,2],back=[5,2])]
        r = close(v)
        self.assertIsNone(r["common"])
        for name in ("SCHEDULE","NOTE"):
            self.assertEqual(r[name]["elapsed"]["withdrawal_half"],-2)
            self.assertEqual(r[name]["whole"]["withdrawal_half"],-5)

    def test_mandatory_cooldown_depends_on_note(self):
        v = setup()
        v["orders"] = [order("p",at=[1,1],back=[6,1])]
        r = close(v)
        self.assertEqual(r["NOTE"],{"blocked":"UNRESOLVED_BR_COOLDOWN"})
        self.assertIn("elapsed",r["SCHEDULE"])
        self.assertIsNone(r["common"])

    def test_mandatory_overlap_depends_on_note(self):
        v = setup()
        v["orders"] = [order("p",at=[12,1],back=[13,1])]
        r = close(v)
        self.assertEqual(r["NOTE"]["blocked"],"BR_OVERLAP")
        self.assertEqual(r["SCHEDULE"]["blocked"],"UNRESOLVED_BR_COOLDOWN")
        self.assertIsNone(r["common"])

    def test_note_splits_a_group_with_one_other_member(self):
        v = setup()
        v["book"]["units"]["rest"] = unit("rest")
        v["book"]["events"][0] = row("duty",15,exclude=["other","q"],
                                      checks=ok("h","p","rest"))
        r = close(v)
        self.assertEqual(r["remaining"],["h","p","rest"])
        self.assertEqual(r["common"]["withdrawal_half"],0)

    def test_failed_duty_may_not_be_retimed_as_a_success(self):
        v = setup()
        v["book"]["events"][0]["checks"]["p"] = [False,3,4]
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_CN_STATE"):
            close(v)

    def test_held_is_never_live(self):
        v = setup()
        v["book"]["units"]["z"] = unit("z",hold=True)
        r = close(v)
        self.assertEqual(r["excluded"],["z"])
        self.assertIsNone(r["common"])
        v["units"]["z"] = force("b","CW")
        with self.assertRaisesRegex(ValueError,"CN_ROSTER"):
            close(v)

    def test_no_ghosts_or_missing_survivors(self):
        for key in ("other","q","p","h","unlisted"):
            v = setup()
            if key in v["units"]:
                del v["units"][key]
            else:
                v["units"][key] = force("b","CW")
            with self.subTest(k=key), self.assertRaisesRegex(ValueError,"CN_ROSTER"):
                close(v)

    def test_side_and_role_cannot_launder_identity(self):
        for key,u in (("p",force("a")),("q",force("b","CW","air"))):
            v = setup()
            v["units"][key] = u
            with self.assertRaisesRegex(ValueError,"CN_ROSTER"):
                close(v)

    def test_missing_calendar_or_unsigned_coverage(self):
        v = setup()
        v["calendar"].clear()
        with self.assertRaisesRegex(ValueError,"CN_CALENDAR"):
            close(v)
        with self.assertRaisesRegex(ValueError,"CN_INPUT"):
            close(setup()|{"complete":True})

    def test_missing_production_does_not_create_score(self):
        v = setup()
        v["production"].pop("c")
        with self.assertRaisesRegex(ValueError,"BR_MISSING_PRODUCTION"):
            close(v)

    def test_automatic_first_without_normal_book(self):
        v = setup()
        del v["units"]["x"]
        v["production"] = None
        r = close(v)
        self.assertEqual(r["common"]["reason"],"AUTOMATIC")
        self.assertIsNone(r["common"]["tally"])
        self.assertEqual(r["common"]["winner"],"CW")

    def test_unreturned_volunteer_cannot_occupy(self):
        v = setup()
        v["orders"] = [order("other",at=[16,1])]
        with self.assertRaisesRegex(ValueError,"CN_ROSTER"):
            close(v)

    def test_removal_due_to_failed_check(self):
        v = setup()
        v["book"]["events"][1]["checks"]["q"][1] = 2
        with self.assertRaisesRegex(ValueError,"CN_ROSTER"):
            close(v)
        del v["units"]["q"]
        self.assertEqual(close(v)["lost"],["q"])

    def test_nonpositive_denominator_no_common(self):
        v = setup()
        v["production"]["x"][2] = 1
        r = close(v)
        self.assertEqual(r["SCHEDULE"]["whole"]["basis"],"D17")
        self.assertIsNone(r["common"])

    def test_output_isolation_and_bound_source(self):
        v = setup()
        saved = deepcopy(v)
        r = close(v)
        r["common"]["location"]["CW"] = -1
        self.assertEqual(r["SCHEDULE"]["whole"]["location"]["CW"],9)
        self.assertEqual(saved,v)
        v["calendar"][0][1] = 2
        with self.assertRaisesRegex(ValueError,"CN_MANIFEST"):
            end_roster.compare(v,expected=digest(saved))
