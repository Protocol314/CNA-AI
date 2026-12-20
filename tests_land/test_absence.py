import unittest

from land import absence
from land.kernel import digest
from tests_land.test_victory import config, history, stock, unit


def sample():
    v = dict(proof=digest("sample"),config=config(),complete=True,
             roster={"p":dict(first=[1,1],physical=["piece"])},mandatory=[],
             calendar=[[n//4,n%4+1] for n in range(111)],orders=[],units={},
             production=stock()["replacements"])
    return v


def score(v,policy="COMMON"):
    return absence.project(v,expected=digest(v),policy=policy)


def order(*args,**kwargs):
    v = history(*args,**kwargs)
    del v["scheduled"]
    return v


def due(start,back,lost=False):
    return dict(id="p",event="q",start=start,back=back,lost=lost)


class AbsenceTests(unittest.TestCase):
    def test_no_credit_or_return_fee_for_mandatory(self):
        v = sample()
        v["mandatory"] = [due([1,1],[6,3])]
        r = score(v)
        self.assertEqual(r["common"]["level"],"DRAW")
        self.assertEqual(r["elapsed"]["total_half"],{"AX":8,"CW":8})

    def test_mid_week_counterexamples(self):
        v = sample()
        v["orders"] = [order(back=[2,2],at=[1,2])]
        r = score(v)
        self.assertEqual(r["elapsed"]["withdrawal_half"],-2)
        self.assertEqual(r["whole"]["withdrawal_half"],-5)
        self.assertIsNone(r["common"])
        self.assertEqual(score(v,"ELAPSED")["selected"],r["elapsed"])
        self.assertEqual(score(v,"WHOLE")["selected"],r["whole"])

    def test_cooldown_at_same_month_week_stage(self):
        v = sample()
        v["orders"] = [order(back=[2,2]),order(at=[10,1])]
        with self.assertRaisesRegex(ValueError,"COOLDOWN"):
            score(v)
        v["orders"][1]["start"] = [10,2]
        self.assertEqual(score(v)["elapsed"]["withdrawal_half"],3)

    def test_repeat_cap_not_restored_by_return(self):
        v = sample()
        v["orders"] = [order(back=[5,1]),order(at=[13,1],back=[17,1])]
        r = score(v)
        self.assertEqual(r["common"]["withdrawal_half"],-2)
        self.assertEqual(r["earned"],{"p":[8,8]})
        self.assertEqual(r["returns"],2)

    def test_inclusive_final_week_without_return(self):
        for os in (1,2,3):
            v = sample()
            v["orders"] = [order(at=[111,os])]
            self.assertEqual(score(v)["common"]["withdrawal_half"],3 if os == 1 else 0)

    def test_unknown_origin_and_unverified_role(self):
        for patch in (dict(id="z"),dict(size="company"),dict(kind="aa"),dict(combat=False),
                      dict(site="d"),dict(strength=5),dict(scheduled=True),dict(side="AX")):
            v = sample()
            v["orders"] = [order() | patch]
            with self.assertRaises(ValueError):
                score(v)

    def test_never_present_before_arrival(self):
        v = sample()
        v["roster"]["p"]["first"] = [2,2]
        v["orders"] = [order(at=[2,1])]
        with self.assertRaises(ValueError):
            score(v)

    def test_cannot_be_in_two_absences(self):
        for start,back in (([2,1],[2,3]),([1,1],[4,3]),([2,3],None),([3,1],None)):
            v = sample()
            v["mandatory"] = [due([2,1],[3,1])]
            v["orders"] = [order(at=start,back=back)]
            with self.assertRaises(ValueError):
                score(v)

    def test_no_reappearance_after_failed_mandatory(self):
        v = sample()
        v["mandatory"] = [due([2,1],None,True)]
        v["orders"] = [order(at=[5,1])]
        with self.assertRaises(ValueError):
            score(v)
        v["orders"] = []
        v["units"]["p"] = unit("e","CW")
        with self.assertRaises(ValueError):
            score(v)

    def test_voluntary_cooldown_with_mandatory_conflict(self):
        v = sample()
        v["orders"] = [order(at=[1,1],back=[3,1])]
        v["mandatory"] = [due([6,1],[7,1])]
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_BR"):
            score(v)

    def test_early_scheduled_does_not_consume_cooldown(self):
        v = sample()
        v["mandatory"] = [due([1,1],[3,1])]
        v["orders"] = [order(at=[3,2])]
        self.assertEqual(score(v)["common"]["withdrawal_half"],8)

    def test_reject_duplicate_reused_id_and_changed_calendar(self):
        v = sample()
        v["roster"]["z"] = dict(first=[1,1],physical=["piece"])
        with self.assertRaises(ValueError):
            score(v)
        v = sample()
        v["calendar"][4] = [0,5]
        with self.assertRaises(ValueError):
            score(v)

    def test_nonpositive_is_project_only(self):
        v = sample()
        for a,b,winner,level in ((4,0,"AX","SMASHING"),(0,4,"CW","SMASHING"),(0,0,None,"DRAW")):
            v["production"] = stock(a,b)["replacements"]
            r = score(v)
            self.assertIsNone(r["selected"])
            self.assertEqual(r["whole"]["basis"],"D17")
            self.assertEqual((r["whole"]["winner"],r["whole"]["level"]),(winner,level))
            self.assertFalse(r["approved"])

    def test_negative_and_missing_are_different(self):
        v = sample()
        v["production"] = stock(1,0)["replacements"]
        v["orders"] = [order(back=[1,2])]
        r = score(v,"WHOLE")
        self.assertEqual(r["selected"]["total_half"]["CW"],-5)
        self.assertEqual(r["selected"]["winner"],"AX")
        v["production"]["c"][2] = None
        with self.assertRaises(ValueError):
            score(v)

    def test_no_promotion_or_false_manifest(self):
        v = sample()
        with self.assertRaises(ValueError):
            score(v,"STRICT")
        with self.assertRaises(ValueError):
            absence.project(v,expected=digest(None),policy="COMMON")


    def test_incomplete_or_absent_production_is_not_zero(self):
        v = sample()
        del v["production"]["x"]
        with self.assertRaises(ValueError):
            score(v)
        v["production"] = {}
        with self.assertRaises(ValueError):
            score(v)
        v = sample() | {"complete":False}
        with self.assertRaises(ValueError):
            score(v)


    def test_scheduled_only_from_completed_replay(self):
        from tests_land.test_service import game,run
        g = game()
        run(g,2)
        bundle = g.checkpoint()
        with self.assertRaises(ValueError):
            absence.scheduled(bundle,expected=digest(bundle))
        run(g,4)
        bundle = g.checkpoint()
        roster,history_rows = absence.scheduled(bundle,expected=digest(bundle))
        self.assertNotIn("d",roster)
        self.assertEqual([entry["back"] for entry in history_rows if entry["id"] == "hq"],
                         [[4,1],[6,1]])
        self.assertEqual(sum(entry["back"] is None for entry in history_rows),1)
        with self.assertRaises(ValueError):
            absence.scheduled(bundle,expected=digest(None))

    def test_nonpositive_both_and_exact_ratio(self):
        c = config()
        self.assertEqual(absence.grade(c,{"AX":-1,"CW":-2})["level"],"DRAW")
        for a,b in ((5,4),(4,5)):
            self.assertEqual(absence.grade(c,{"AX":a,"CW":b})["level"],"MARGINAL")
        with self.assertRaises(ValueError):
            absence.grade(c,{"AX":True,"CW":0})


    def test_direct_grade_requires_validated_ratios(self):
        for ratios in ([[0,0],[0,0]],[[2,1],[3,2]],[[1,1],[2,1]]):
            c = config()
            c["rules"]["ratios"] = ratios
            with self.assertRaises(ValueError):
                absence.grade(c,{"AX":1,"CW":2})
