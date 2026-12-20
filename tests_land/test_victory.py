"""Fabricated time, costs, awards and capabilities for development."""
from copy import deepcopy
import unittest

from land import victory as v
from land.kernel import digest


def config():
    rules = dict(ax=7, cw=4, first=3, need=[2,2,4,9], sites=[[11,9],[7,12]],
                 percent=60, half=[3,8,5], months=2, ratios=[[5,4],[7,3]])
    graph = dict(sites=list("abcdefgh"), bases=["g"], dumps=["h"],
                 supply=[["g","h"]], truck=[[k,"h",3] for k in "abcde"], complete=True)
    return dict(rules=rules, scale=1, goals=[["a","b"],["c"]], points=[["d"],["e","f"]], network=graph)


def unit(site, side="AX", kind="combat", toe=2, ready=None):
    return dict(site=site, side=side, kind=kind, toe=toe,
                ready=[2,2,4,9] if ready is None else ready)


def stock(ax=4, cw=4):
    return dict(replacements={"x":["AX","armor",ax+1,1],"c":["CW","gun",cw+2,2]},
                withdrawals=[], calendar=[], complete=True)


def history(key="p", at=None, back=None, **changes):
    return dict(id=key, side="CW", start=at or [1,1], back=back, site="a",
                kind="infantry", size="battalion", strength=6, maximum=10,
                combat=True, scheduled=False) | changes


def judge(c, pieces, at=None, held=False, end=False, log=None):
    return v.check(c,pieces,at or [1,1],held=held,turn_end=end,ledger=log)


class Automatic(unittest.TestCase):
    def test_held_across_changes_requires_all_hexes_and_whole_turn(self):
        c = config()
        p = {k:unit(k) for k in "abc"}
        held = v.occupies(c,p)
        self.assertTrue(held)
        self.assertIsNone(judge(c,p,held=held))
        result = judge(c,p,[1,3],held,True)
        self.assertEqual((result["reason"],result["winner"]), ("AUTOMATIC","AX"))
        for site in p:
            missing = {k:u for k,u in p.items() if k != site}
            self.assertFalse(v.occupies(c,missing))
            self.assertIsNone(judge(c,p,[1,3],held and v.occupies(c,missing),True))
        self.assertFalse(v.occupies(c,p | {"a":unit("a",kind="air")}))
        with self.assertRaises(ValueError):
            judge(c,{},[1,3],True,True)

    def test_reachable_everywhere_exact_scaled_cost_and_complete_supply(self):
        c = config()
        p = {k:unit(k) for k in "abc"}
        c["scale"] = 2
        c["network"]["truck"][0][2] = 14
        self.assertEqual(judge(c,p,[1,3],True,True)["winner"], "AX")
        c["network"]["truck"][0][2] += 1
        self.assertIsNone(judge(c,p,[1,3],True,True))
        c["network"]["truck"][0][2] -= 1
        c["network"]["supply"] = []
        self.assertIsNone(judge(c,p,[1,3],True,True))
        c["network"]["complete"] = False
        with self.assertRaises(ValueError):
            judge(c,p,[1,3],True,True)

    def test_commonwealth_opens_on_first_stage_and_ignores_other_units(self):
        c = config()
        p = {k:unit(k,kind=kind) for k,kind in zip("abc",("air","coastal","support"))}
        p["d"] = unit("d","CW")
        self.assertIsNone(judge(c,p,[2,3],False,True))
        for date in ([3,1],[3,2],[111,3]):
            self.assertEqual(judge(c,p,date)["winner"], "CW")
        p["e"] = unit("e")
        c["network"]["truck"][-1][2] = 4
        self.assertIsNone(judge(c,p,[3,1]))
        c["network"]["truck"][-1][2] += 1
        self.assertEqual(judge(c,p,[3,1])["winner"], "CW")

    def test_no_default_tiebreak_or_invalid_clock(self):
        c = config()
        p = {k:unit(k) for k in "abc"}
        for edge in c["network"]["truck"]:
            edge[-1] = 5
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_BB_SIMULTANEOUS"):
            judge(c,p,[4,3],True,True)
        for date, end in (([True,1],False),([1,1],True),([111,4],True),([112,1],False)):
            with self.assertRaises(ValueError):
                judge(c,p,date,False,end)

    def test_early_over_normal_and_deadline_only(self):
        c = config()
        self.assertEqual(judge(c,{},[111,3],False,True)["reason"],"AUTOMATIC")
        p = {"x":unit("a")}
        self.assertIsNone(judge(c,p,[111,3]))
        self.assertIsNone(judge(c,p,[110,3],end=True))
        with self.assertRaises(ValueError):
            judge(c,p,[111,3],end=True)
        self.assertEqual(judge(c,p,[111,3],end=True,log=stock())["level"],"DRAW")


class Tally(unittest.TestCase):
    def score(self, pieces, log=None):
        return judge(config(),{"anchor":unit("a")} | pieces,[111,3],False,True,
                     stock() if log is None else log)

    def test_each_threshold_and_no_stacking_of_victory_points(self):
        p = {"x":unit("d"), "y":unit("d"),"z":unit("e","CW"), "q":unit("f","CW")}
        result = self.score(p)
        self.assertEqual(result["tally"]["location"], {"AX":11,"CW":12})
        self.assertEqual(result["tally"]["total_half"], {"AX":30,"CW":32})
        for i in range(4):
            u = unit("d")
            u["ready"][i] -= 1
            self.assertEqual(self.score({"x":u})["tally"]["location"]["AX"], 0)
        for u in (unit("d",toe=1),unit("d",kind="air"),unit("d",kind="support")):
            self.assertEqual(self.score({"x":u})["tally"]["location"]["AX"], 0)
        with self.assertRaises(ValueError):
            self.score({"x":unit("e"), "y":unit("f","CW")})
        with self.assertRaises(ValueError):
            self.score({"x":unit("e"), "y":unit("e","CW")})

    def test_unknown_readiness_and_incomplete_ledger_are_blocked(self):
        with self.assertRaises(ValueError):
            self.score({"x":unit("d") | {"ready":None}})
        for patch in (dict(complete=False),dict(withdrawals={}),dict(approved=True),
                      dict(replacements={"r":["AX","truck",1,2]})):
            with self.assertRaises(ValueError):
                self.score({},stock() | patch)

    def test_production_exclusions(self):
        book = stock()
        for side in ("AX","CW"):
            for kind in ("air","truck","infantry"):
                book["replacements"][side+kind] = [side,kind,11,2]
        self.assertEqual(self.score({},book)["tally"]["production"], {"AX":13,"CW":4})
        book["replacements"]["bad"] = ["CW","typo",123,0]
        with self.assertRaises(ValueError):
            self.score({},book)

    def test_award_clamp_return_and_absence(self):
        for at,back,expected in (([111,1],None,3),([111,2],None,0),
                ([2,1],[2,3],-5),([2,2],[4,2],1),([2,2],None,8)):
            rows = [history(at=at,back=back),history("track",scheduled=True)]
            log = stock(14,14) | {"withdrawals":rows}
            self.assertEqual(self.score({},log)["tally"]["withdrawal_half"],expected)

    def test_leave_requires_eligible_voluntary_start(self):
        for patch in (dict(size="company"),dict(site="d"),dict(kind="aa"),dict(strength=5),
                      dict(side="AX"),dict(maximum=5),dict(combat=False),
                      dict(start=[1,2],back=[1,1]),dict(start=[True,2])):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.score({},stock() | {"withdrawals":[history(**patch)]})

    def test_reject_unlinked_conversions_and_invented_categories(self):
        first = history(back=[4,2])
        for row in (history(at=[12,2],kind="armor"),history("x",scheduled=True,kind="typo"),
                    history("y",scheduled=True,size="bad"),history(at=[12,2],combat=False,scheduled=True)):
            with self.assertRaises(ValueError):
                self.score({},stock() | {"withdrawals":[first,row],
                                      "calendar":[[i//4,i%4+1] for i in range(111)]})
        for u in (unit("g","CW","air"),unit("g","AX"),unit("g","CW","support")):
            with self.assertRaises(ValueError):
                self.score({"p":u},stock() | {"withdrawals":[first]})

    def test_return_cooldown_uses_calendar_and_unit_cap(self):
        first = history(back=[4,2])
        book = stock() | {"withdrawals":[first,history(at=[12,2])]}
        with self.assertRaises(ValueError):
            self.score({},book)
        book["calendar"] = [[i//4,i%4+1] for i in range(111)]
        self.assertEqual(self.score({},book)["tally"]["withdrawal_half"], 3)
        for at in ([12,1],[11,2],[4,1]):
            book["withdrawals"][-1]["start"] = at
            with self.assertRaises(ValueError):
                self.score({},book)

    def test_exact_score_tiers_high_precision_and_missing_ratio(self):
        for ax,cw,level in ((11,11,"DRAW"),(5,4,"MARGINAL"),(4,6,"DECISIVE"),
                           (7,3,"DECISIVE"),(3,8,"SMASHING"),(10**24+1,10**24,"MARGINAL")):
            result = self.score({},stock(ax,cw))
            self.assertEqual(result["level"],level)
            self.assertEqual(result["winner"], None if ax==cw else "AX" if ax>cw else "CW")
        for a,b in ((0,0),(0,3),(3,0)):
            with self.assertRaisesRegex(ValueError,"UNRESOLVED_BB_RATIO"):
                self.score({},stock(a,b))

    def test_schema_and_purity(self):
        c, p, book = config(), {"x":unit("a")}, stock()
        key = digest([c,p,book])
        result = judge(c,p,[111,3],False,True,book)
        self.assertFalse(result["strict"])
        result["at"][0] = 0
        self.assertEqual(key,digest([c,p,book]))
        for patch in (dict(scale=True),dict(goals=[["a"],["a"]]),dict(points=[["a"],["b"]]),
                      dict(rules=c["rules"] | {"ratios":[[2,2],[4,2]]}),dict(extra=True)):
            with self.assertRaises(ValueError):
                judge(deepcopy(c) | patch,p)
