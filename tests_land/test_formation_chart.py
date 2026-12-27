"""DS. Seat assignment without spending an opening vacancy twice."""
from copy import deepcopy
from itertools import product, permutations
import unittest

from land import formation_chart as f
from land.kernel import digest


def army(k,level,kind,up=None,live=None,hq=False,profiles=None):
    return dict(physical="piece"+k,level=level,kind=kind,assigned=up,at="site",attached=live,
                side="CW",hq=hq,profiles=profiles or [])


def make():
    u=dict(a=army("a","brigade","group",hq=True,profiles=["one"]),
           b=army("b","battalion","gun","a","a"),
           c=army("c","battalion","horse","a"),
           d=army("d","battalion","horse",None,"a"))
    row=dict(side="CW",level="brigade",windows=[[1,4],[11,15]],
             choices=[[{"battalion":["gun","horse"]},{"battalion":["gun"]},
                       {"company":["engineer"]}]])
    return dict(units=u,rules={"one":row},at=[1,1],proof=digest("prior"))


def report(v):
    return f.inspect(v,expected=digest(v))


def entry(v):
    return report(v)["heads"]["a"]


def option(v):
    return entry(v)["cases"][0]


class FormationChart(unittest.TestCase):
    def test_greedy_walk_fails_but_complete_match_exists(self):
        r=entry(make())
        self.assertEqual(r["members"],["b","c"])
        self.assertEqual(r["away"],["c"])
        self.assertEqual(r["status"],"MATCH")
        self.assertEqual(r["maxima"],[2])
        self.assertEqual(r["cases"][0]["use"],{"b":1,"c":0})
        self.assertEqual(r["cases"][0]["can_spare"],[2])

    def test_possible_spare_is_not_a_grant(self):
        v=make()
        v["units"]["c"]["assigned"]=None
        self.assertEqual(option(v)["can_spare"],[0,1,2])
        self.assertFalse(report(v)["activated"])
        self.assertEqual(report(v)["strict"],"UNRESOLVED")

    def test_company_and_battalion_are_not_interchangeable(self):
        v=make()
        v["units"]["d"].update(assigned="a",kind="engineer")
        self.assertEqual(entry(v)["status"],"MISMATCH")
        v["units"]["d"]["level"]="company"
        self.assertEqual(option(v)["can_spare"],[])
        self.assertEqual(entry(v)["maxima"],[2])

    def test_nested_nominal_and_actual_host(self):
        v=make()
        v["rules"]["top"]=dict(side="CW",level="division",windows=[[1,111]],
                                choices=[[{"brigade":["group"]},{"battalion":["horse"]}]])
        u=v["units"]
        u["e"]=army("e","division","arm",hq=True,profiles=["top"])
        u["a"].update(attached="e",assigned="e")
        u["c"].update(attached="e")
        u["d"]["assigned"]="e"
        r=report(v)["heads"]
        self.assertEqual(r["e"]["maxima"],[1])
        self.assertEqual(r["e"]["members"],["a","d"])
        self.assertEqual(r["a"]["members"],["b","c"])

    def test_distant_assignments_still_block(self):
        v=make()
        v["units"]["c"]["at"]="elsewhere"
        v["units"]["d"]["assigned"]="a"
        self.assertEqual(entry(v)["status"],"MISMATCH")

    def test_alternatives_must_not_be_pooled(self):
        v=make()
        v["rules"]["one"]["choices"]=[[{"battalion":[m]}] for m in ("horse","gun")]
        self.assertEqual(entry(v)["status"],"MISMATCH")
        self.assertEqual(entry(v)["maxima"],[])

    def test_two_possible_complements_can_change_denominator(self):
        v=make()
        row=v["rules"]["one"]
        row["choices"].append(row["choices"][0]+[{"battalion":["gun"]}])
        self.assertEqual(entry(v)["maxima"],[2,3])

    def test_ambiguous_role_is_carried_only_when_possible(self):
        v=make()
        v["units"]["c"]["kind"]=None
        self.assertEqual(entry(v)["status"],"UNREAD")
        self.assertEqual(entry(v)["unread"],["c"])
        v["units"]["d"]["assigned"]="a"
        self.assertEqual(entry(v)["status"],"MISMATCH")

    def test_empty_opening_has_no_ghost_assignments(self):
        v=make()
        for u in v["units"].values():
            u["assigned"]=None
        self.assertEqual(option(v)["use"],{})
        self.assertEqual(entry(v)["maxima"],[2])

    def test_ordinary_exception_no_default(self):
        v=make()
        v["units"]["a"]["profiles"]=[]
        self.assertEqual(entry(v)["status"],"EXCEPTION")
        self.assertEqual(entry(v)["maxima"],[])

    def test_clock_and_gap(self):
        v=make()
        for n in (1,4,5,10,11,15,16,111):
            for os in (1,2,3):
                v["at"]=[n,os]
                state="MATCH" if n<=4 or 11<=n<=15 else "NO_PERIOD"
                self.assertEqual(entry(v)["status"],state)
        for bad in ([],[True,1],[1,0],[1,4],[0,2],[112,1]):
            v["at"]=bad
            with self.assertRaises(ValueError):
                report(v)

    def test_apply_specific_period_when_profiles_change(self):
        v=make()
        v["rules"]["two"]=dict(side="CW",level="brigade",windows=[[5,10]],
                               choices=[[{"company":["horse"]},{"battalion":["gun"]}]])
        v["units"]["a"]["profiles"].append("two")
        self.assertEqual(option(v)["rule"],"one")
        v["at"]=[10,3]
        self.assertEqual(entry(v)["status"],"MISMATCH")

    def test_bad_periods_even_in_unused_profiles(self):
        for bad in ([],[[1,3],[3,4]],[[11,20],[1,2]],[[0,4]],[[1,112]],[[True,1]],[[2,1]]):
            v=make()
            v["rules"]["bad"]=dict(v["rules"]["one"],windows=bad)
            with self.assertRaises(ValueError):
                report(v)

    def test_unusable_slots(self):
        for slot in ({},{"brigade":["group"]},{"battalion":[]},{"battalion":["x","x"]},
                     {"x":["horse"]},{"battalion":"horse"},{"company":[None]}):
            v=make()
            v["rules"]["one"]["choices"][0].append(slot)
            with self.assertRaises(ValueError):
                report(v)

    def test_bad_head_or_rule(self):
        for delta in (dict(physical="piecec"),dict(profiles=["other"]),dict(hq=False),
                      dict(profiles=["one","one"]),dict(profiles=None),dict(assigned="c")):
            v=make()
            v["units"]["a"].update(delta)
            with self.assertRaises(ValueError):
                report(v)
        for delta in (dict(side="AX"),dict(level="division"),dict(choices=[]),dict(choices=[[]])):
            v=make()
            v["rules"]["one"].update(delta)
            with self.assertRaises(ValueError):
                report(v)

    def test_unknown_parent_or_wrong_side(self):
        for k,p in (("assigned","d"),("assigned","x"),("side","AX"),("at","elsewhere"),
                    ("profiles",["one"]),("kind","")):
            v=make()
            v["units"]["b"][k]=p
            with self.assertRaises(ValueError):
                report(v)

    def test_unassigned_non_head_not_a_host(self):
        v=make()
        v["units"]["a"].update(hq=False,profiles=[])
        with self.assertRaises(ValueError):
            report(v)

    def test_chart_and_clock_pinned(self):
        for key in ("proof","at","rules","units"):
            v=make()
            pin=digest(v)
            v[key]=None
            with self.assertRaises(ValueError):
                f.inspect(v,expected=pin)

    def test_zero_is_not_a_combat_divisor(self):
        v=make()
        v["units"]["c"]["assigned"]=None
        v["units"]["b"]["level"]="company"
        v["rules"]["one"]["choices"]=[[{"company":["gun"]}]]
        self.assertEqual(entry(v)["maxima"],[0])
        self.assertEqual(entry(v)["status"],"MATCH")

    def test_mixed_slot_occupied_by_company_has_no_spare(self):
        v=make()
        v["units"]["c"]["level"]="company"
        v["rules"]["one"]["choices"]=[[{"company":["horse"],"battalion":["gun"]},
                                      {"battalion":["gun"]}]]
        self.assertEqual(entry(v)["maxima"],[2])
        self.assertEqual(option(v)["can_spare"],[])

    def test_permutation_and_output_isolation(self):
        v=make()
        r=report(v)
        x=deepcopy(v)
        x["units"]=dict(reversed(x["units"].items()))
        self.assertEqual(report(x),r)
        r["heads"]["a"]["cases"][0]["use"].clear()
        self.assertEqual(report(x),report(v))
        self.assertNotEqual(report(v),r)

    def test_independent_all_injective_allocations(self):
        v=make()
        v["units"]["d"]["assigned"]="a"
        for kinds in product(("gun","horse"),repeat=3):
            for key,kind in zip("bcd",kinds,strict=True):
                v["units"][key]["kind"]=kind
            for slots in product((["horse"],["gun"],["horse","gun"]),repeat=4):
                v["rules"]["one"]["choices"]=[[{"battalion":x} for x in slots]]
                legal=[p for p in permutations(range(4),3)
                       if all(kinds[i] in slots[j] for i,j in enumerate(p))]
                r=option(v)
                self.assertEqual(r["use"] is not None,bool(legal))
                if legal:
                    self.assertIn(tuple(r["use"][k] for k in "bcd"),legal)
                    self.assertEqual(r["can_spare"],sorted({i for i in range(4)
                                                           if any(i not in x for x in legal)}))
