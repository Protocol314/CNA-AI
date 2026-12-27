"""DI. Committed replacement rolls and scheduling data meet the terminal census."""
from copy import deepcopy
import unittest

from land import settlement as m
from land.kernel import digest
from tests_land import test_axis_pool as ax,test_cw_pool as cw
from tests_land.test_absence import order
from tests_land.test_end_roster import setup
from tests_land.test_service import unit
from tests_land.test_victory import unit as piece


def fleet(**patch):
    return ax.drive(ax.scenario(**patch)).checkpoint()


def weekly(**patch):
    v=cw.base(lag=108,months=27,plans={"1":{},"2":{},"3":{"x":{"r":2}}},
              fixed={"r":[15,3,"M",1,111]},extra={"other":[110,1,"east",{"r":30}]},
              truck=[[1,3,[[1,1,1]]*6]],inf=[[3,3,[6]*11]])|patch
    h=cw.start(v)
    while h.candidates("CW"):
        s=h.state
        if s["phase"]=="PLAN":
            cw.send(h,"ORDER",*(["x"] if v["plans"][str(s["gt"])] else []))
        elif s["phase"]=="DIVIDE":
            cw.send(h,"SPLIT","r")
        elif s["phase"]=="ARRIVE":
            cw.send(h,"CONFIRM")
        else:
            cw.send(h,"HOLD")
    return h.checkpoint()


def roster():
    v=setup()
    v.pop("production")
    v["calendar"]=[[12*y+month,w] for y,month,w in ax.dates()]
    return v


def trial(**patch):
    return dict(axis={"ok":fleet()},cw=weekly(),cases={"first":roster()})|patch


def audit(v):
    return m.audit(v,expected=digest(v))


def result(v):
    return audit(v)["results"]["ok"]["first"]


class Counting(unittest.TestCase):
    def test_same_key_both_sides_and_no_free_credit(self):
        v=trial()
        old=deepcopy(v)
        r=audit(v)
        self.assertEqual(v,old)
        self.assertEqual(r["proof"],digest(v))
        self.assertFalse(r["strict"] or r["ranked"])
        a=r["results"]["ok"]["first"]
        self.assertEqual(a["status"],"CONDITIONAL")
        self.assertEqual(a["reasons"],[])
        self.assertEqual(a["common"]["production"],{"AX":38,"CW":13})
        self.assertEqual(a["common"]["total_half"],{"AX":76,"CW":44})
        self.assertEqual(a["common"]["winner"],"AX")
        for arm in ("SENT","LANDED"):
            self.assertEqual(a["reports"][arm]["common"],a["common"])

    def test_loss_can_change_totals_without_changing_winner(self):
        a=result(trial(axis={"ok":fleet(arrivals={"a":[0,1]})}))
        self.assertEqual(a["status"],"UNRESOLVED")
        self.assertIn("UNRESOLVED_DG_USAGE",a["reasons"])
        self.assertIsNone(a["common"])
        for arm,total in (("SENT",76),("LANDED",78)):
            report=a["reports"][arm]["common"]
            self.assertEqual(report["total_half"]["AX"],total)
            self.assertEqual(report["winner"],"AX")

    def test_loss_of_exempt_truck_does_not_change_points(self):
        x=fleet(plans={"2":{"x":[ax.lot(model="t",due=4)]}},
                shipping={"4":[40,0]},arrivals={"a":[0,1]})
        a=result(trial(axis={"ok":x}))
        self.assertEqual(a["common"]["production"]["AX"],39)
        self.assertFalse(a["reasons"])

    def test_closed_volunteer_and_final_location(self):
        v=trial()
        c=v["cases"]["first"]
        del c["units"]["other"]
        c["orders"]=[order("other",at=[90,3])]
        a=result(v)["common"]
        self.assertEqual(a["withdrawal_half"],8)
        self.assertEqual(a["total_half"],{"AX":76,"CW":34})

    def test_partial_weeks_withdrawal_disagreement(self):
        c=roster()
        c["orders"]=[order("other",at=[4,2],back=[5,2])]
        a=result(trial(cases={"first":c}))
        self.assertIsNone(a["common"])
        self.assertIn("UNRESOLVED_DI_WEEKS",a["reasons"])
        r=a["reports"]["SENT"]["NOTE"]
        self.assertEqual([r[k]["total_half"]["CW"] for k in ("elapsed","whole")],[42,39])

    def test_scheduled_conflict_is_preserved(self):
        c=roster()
        c["orders"]=[order("p",at=[12,1],back=[13,1])]
        a=result(trial(cases={"first":c}))
        self.assertIsNone(a["common"])
        self.assertEqual(set(a["reasons"]),{"BR_OVERLAP","UNRESOLVED_BR_COOLDOWN"})

    def test_nonpositive_denominator_has_no_common_result(self):
        c=roster()
        c["units"]["other"]["site"]="h"
        x=weekly(fixed={"r":[2,2,"M",1,111]})
        a=result(trial(cw=x,cases={"first":c}))
        self.assertIn("UNRESOLVED_DI_RATIO",a["reasons"])
        self.assertIsNone(a["common"])
        self.assertEqual(a["reports"]["SENT"]["SCHEDULE"]["elapsed"]["basis"],"D17")

    def test_closed_group_and_held_counter_in_batch(self):
        c=roster()
        c["book"]["units"]["u"]=unit("u",hold=True)
        v=trial(cases={"first":roster(),"second":c},axis={"ok":fleet(),"missing":None})
        out=audit(v)["results"]
        self.assertIsNotNone(out["ok"]["first"]["common"])
        self.assertIsNone(out["ok"]["second"]["common"])
        self.assertIn("UNRESOLVED_DI_ROSTER",out["ok"]["second"]["reasons"])
        self.assertIsNone(out["missing"]["first"]["common"])
        self.assertIsNone(out["missing"]["second"]["common"])
        out["ok"]["first"]["common"].clear()
        self.assertTrue(out["ok"]["first"]["reports"]["SENT"]["common"])


class Coverage(unittest.TestCase):
    def test_partial_account_discloses_all_independent_conflicts(self):
        c=roster()
        c["orders"]=[order("other",at=[4,2],back=[5,2])]
        v=trial(cw=None,axis={"ok":fleet(arrivals={"a":[0,1]})},cases={"first":c})
        a=result(v)
        self.assertIsNone(a["common"])
        self.assertEqual(set(a["reasons"]),{"UNRESOLVED_DI_CW_MISSING",
                                            "UNRESOLVED_DG_USAGE","UNRESOLVED_DI_WEEKS"})
        self.assertFalse(a["reports"])
        # If a common cap is reached, unequal lengths need not change the score.
        c["orders"]=[order("other",at=[4,2],back=[15,2])]
        self.assertNotIn("UNRESOLVED_DI_WEEKS",result(v)["reasons"])

    def test_uncertain_locations_and_unknown_stores_are_local_to_case(self):
        lost=roster()
        lost["units"]["other"]["ready"]=None
        both=roster()
        both["units"]["other"]["site"]="f"
        both["units"]["x"]["site"]="e"
        v=trial(cases={"lost":lost,"both":both,"ok":roster()},
                axis={"pass":fleet(),"bad":None})
        out=audit(v)["results"]
        for key in ("pass","bad"):
            for name,reason in (("lost","SUPPLIES"),("both","LOCATION")):
                r=out[key][name]
                self.assertIn("UNRESOLVED_BB_"+reason,r["reasons"])
                self.assertIsNone(r["common"])
                if key=="bad":
                    self.assertIn("UNRESOLVED_DI_AX_MISSING",r["reasons"])
        self.assertTrue(out["pass"]["ok"]["common"])
        self.assertIsNone(out["bad"]["ok"]["common"])

    def test_census_rejects_invalid_occupancy_latch(self):
        from land import end_roster
        c=roster()
        r=end_roster.census(c,expected=digest(c))
        self.assertIsNone(r["common"])
        self.assertEqual(r["NOTE"],{"checked":True})
        for invalid in (True,None,0,1,"yes"):
            c["held"]=invalid
            with self.assertRaises(ValueError):
                end_roster.census(c,expected=digest(c))

    def test_unfinished_books_never_hide_bad_census(self):
        for field in ("book","proof","orders","changes","units"):
            c=roster()
            c[field]=None
            with self.assertRaises(ValueError):
                result(trial(cw=None,cases={"first":c}))
        for key in ("ghost","missing","supply"):
            c=roster()
            if key=="ghost":
                c["units"]["unauthorized"]=piece("a","CW")
            elif key=="missing":
                del c["units"]["q"]
            else:
                c["units"]["other"]["ready"]=[1,1,1,False]
            with self.assertRaises(ValueError):
                result(trial(axis={"ok":None},cases={"first":c}))

    def test_incomplete_and_conflicting_records_are_both_reported(self):
        c=roster()
        c["orders"]=[order("p",at=[12,1],back=[13,1])]
        a=result(trial(cw=None,cases={"first":c}))
        self.assertEqual(set(a["reasons"]),{"UNRESOLVED_DI_CW_MISSING","BR_OVERLAP",
                                            "UNRESOLVED_BR_COOLDOWN"})
        self.assertFalse(a["reports"])

    def test_simultaneous_dispute_keeps_other_trials(self):
        c=roster()
        c["units"]["q"]["site"]="d"
        c["held"]=True
        c["units"].update({k:piece(site,kind="support") for k,site in zip("xyz","abc")})
        a=audit(trial(cases={"first":roster(),"second":c}))["results"]["ok"]
        self.assertTrue(a["first"]["common"])
        self.assertEqual(a["second"]["reasons"],["UNRESOLVED_BB_SIMULTANEOUS"])
        self.assertIsNone(a["second"]["common"])
        del c["units"]["q"]
        with self.assertRaisesRegex(ValueError,"CN_ROSTER"):
            result(trial(cases={"first":c}))

    def test_automatic_has_priority_even_without_balances(self):
        c=roster()
        del c["units"]["x"]
        v=trial(cw=None,axis={"ok":None},cases={"first":c})
        a=result(v)
        self.assertEqual(a["status"],"AUTOMATIC")
        self.assertEqual(a["common"]["winner"],"CW")
        self.assertIsNone(a["common"]["tally"])
        self.assertEqual(a["reasons"],[])
        del c["units"]["q"]
        with self.assertRaisesRegex(ValueError,"CN_ROSTER"):
            result(v)

    def test_automatic_may_be_held_by_roster(self):
        c=roster()
        del c["units"]["x"]
        c["book"]["units"]["z"]=unit("z",hold=True)
        a=result(trial(cw=None,cases={"first":c}))
        self.assertIn("UNRESOLVED_DI_ROSTER",a["reasons"])
        self.assertIsNone(a["common"])

    def test_sparse_production_schedule_does_not_certify_full_score(self):
        a=result(trial(cw=weekly(plans={"1":{},"3":{}})))
        self.assertEqual(a["reasons"],["UNRESOLVED_DI_CW_COVERAGE"])
        self.assertIsNone(a["common"])
        self.assertFalse(a["reports"])

    def test_partial_and_stopped_sessions(self):
        axhead=ax.start(ax.scenario()).checkpoint()
        cwhead=cw.start(cw.base()).checkpoint()
        blocked=weekly(basis="COMMON")
        for k,v,code in (("AX",axhead,"DI_AX_INCOMPLETE"),("CW",cwhead,"DI_CW_INCOMPLETE"),
                         ("CW",blocked,"DH_TABLE"),("AX",fleet(shipping={}),"DG_SPACE"),
                         ("AX",None,"DI_AX_MISSING"),("CW",None,"DI_CW_MISSING")):
            x=trial(axis={"ok":v}) if k=="AX" else trial(cw=v)
            a=result(x)
            self.assertEqual(a["reasons"],["UNRESOLVED_"+code])
            self.assertIsNone(a["common"])

    def test_all_instant_labels_must_agree(self):
        dates=ax.dates()
        for d in dates:
            d[0]+=1
        v=trial()
        c=v["cases"]["first"]
        for row in c["calendar"]:
            row[0]+=1
        for x in (trial(cw=weekly(dates=dates)),trial(axis={"ok":fleet(dates=dates)}),v):
            with self.assertRaisesRegex(ValueError,"DI_CALENDAR"):
                audit(x)

    def test_no_missing_subjects_or_extra_credit(self):
        for change in ("add","lose","ready"):
            v=trial()
            u=v["cases"]["first"]["units"]
            if change=="add":
                u["fake"]=piece("b","CW")
            elif change=="lose":
                del u["q"]
            else:
                u["other"]["ready"]=[1,1,1,False]
            with self.assertRaises(ValueError):
                audit(v)

    def test_source_proof_covers_all_branches(self):
        v=trial()
        a=digest(v)
        v["cases"]["first"]["units"]["x"]["site"]="d"
        with self.assertRaisesRegex(ValueError,"DI_PIN"):
            m.audit(v,expected=a)
        for k in ("axis","cw"):
            x=trial()
            cp=x["cw"] if k=="cw" else x["axis"]["ok"]
            cp["record"]["events"][0]["after"]=digest("no")
            with self.assertRaisesRegex(ValueError,"REPLAY_DIVERGENCE"):
                audit(x)

    def test_forged_participants_and_crossed_certificates(self):
        v=trial()
        for patch in (dict(cw=v["axis"]["ok"]),dict(axis={"ok":v["cw"]}),dict(axis={}),
                      dict(cases={}),dict(axis={"":None}),dict(cw={}),dict(strict=True),
                      dict(axis={"ok":{"points":100}}),dict(cases={"first":setup()})):
            with self.assertRaises(ValueError):
                audit(v|patch)
