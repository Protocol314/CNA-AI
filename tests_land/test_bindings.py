from copy import deepcopy
import unittest

from land import bindings as b
from land.kernel import digest


def issue(**change):
    return dict(uid="u", face="f", table="parent", at=[4,1], side="AX", mention="m",
                physical=[1,2,3], printed=[18,17,17,17,False],
                basis="ABBREVIATION_WITHIN_PARENT", scheduled=[4,1], distinct=[]) | change


def group(kind="SET", **change):
    x=dict(id="s", side="CW" if kind in ("SCOPE","CHOICE","RELATION") else "AX",
           kind=kind, at=[4,2], parent="g", mentions=["i","j"],
           refs=["a","b"], event="e", count=None, omit=[], issued=False)
    return x | change


def packet():
    return dict(proof="a"*64,issues=[issue()],groups=[group()],pending=["i","j","m"])


def bind(v):
    return b.bind(v, expected=digest(v))


def unit(n=3,m=4,**d):
    return dict(side="CW",strength=n,full=m,kind="infantry",size="battalion",
                active=True, committed=False, assigned="g") | d


def selection():
    return group("CHOICE",side="CW",refs=[],count=2)


class Bindings(unittest.TestCase):
    def test_no_phantom_arrivals_or_invented_ordinal_links(self):
        plan=bind(packet())
        self.assertEqual(plan["aliases"]["u"]["scope"],"LOCAL")
        self.assertEqual(plan["mentions"],{"i":"s","j":"s","m":"u"})
        self.assertEqual(plan["directives"]["s"]["add"],["a","b"])
        self.assertFalse(plan["activated"])
        self.assertEqual(plan["events"],[])

    def test_no_reuse_or_dropped_pending(self):
        for change in (lambda p:p["issues"].append(issue(uid="v",mention="x")),
                       lambda p:p["pending"].append("x"),
                       lambda p:p["groups"][0].update(mentions=["m","j"]),
                       lambda p:p["groups"][0].update(refs=["a","a"]),
                       lambda p:p["groups"][0].update(issued=True)):
            v=packet()
            change(v)
            with self.assertRaises(ValueError):
                bind(v)
        with self.assertRaises(ValueError):
            b.bind(packet(),expected="0"*64)

    def test_explicit_typo_is_local_to_one_face(self):
        d=issue(basis="MISPRINT_FOOTNOTE",printed=[25,25,52,25,True],mention=None)
        self.assertEqual(b.classify(d)["scope"],"SPELLING")
        for t in ([25,25,52,25,False],[25,25,25,25,True],[25,25,52,52,True]):
            with self.assertRaises(ValueError):
                b.classify(d | dict(printed=t))

    def test_distinguish_same_number_other_arm_or_period(self):
        d=issue(basis="PARENT_LEVEL_AND_TIME",printed=[24,24,17,17,False],
                distinct=[dict(uid="h",at=[4,3],other_arm=True)])
        self.assertEqual(b.classify(d)["scope"],"LOCAL")
        for q in (dict(distinct=[]),dict(scheduled=[5,1]),
                  dict(distinct=[dict(uid="u",at=[4,1],other_arm=False)])):
            with self.assertRaises(ValueError):
                b.classify(d|q)

    def test_parent_date_is_not_an_individual_arrival(self):
        d=issue(basis="CONFLICTING_ORDINAL",printed=[2,2,1,None,False],mention=None)
        x=b.classify(d)
        self.assertEqual(x["scope"],"PARENT_ONLY")
        self.assertIsNone(x["at"])
        with self.assertRaises(ValueError):
            b.classify(d | dict(mention="m"))

    def test_earlier_group_omission_is_not_a_withdrawal(self):
        v=group("EXCLUDE_SET",omit=["t"])
        x=b.directive(v)
        self.assertEqual(x["omit"],["a","b","t"])
        self.assertEqual(x["add"],[])
        with self.assertRaises(ValueError):
            b.directive(v|dict(omit=["b"]))

    def test_repeated_withdrawal_does_not_imply_return(self):
        x=b.directive(group("RELATION",refs=["z"],mentions=["r"]))
        self.assertEqual(x["required"],["z"])
        self.assertEqual(x["add"],[])
        self.assertNotIn("return",x)
        with self.assertRaises(ValueError):
            b.directive(group("RELATION",refs=["z","x"],mentions=["r"]))

    def test_living_assignments_override_reference_list(self):
        x=group("SCOPE",side="CW",mentions=["a"])
        roster={"a":unit(active=False),"b":unit(assigned="h"),"c":unit(),"d":unit(side="AX")}
        self.assertEqual(b.assigned(x,roster,at=[4,2]),["c"])
        with self.assertRaises(ValueError):
            b.assigned(x,roster,at=[4,1])
        roster["c"]["assigned"]=None
        with self.assertRaises(ValueError):
            b.assigned(x,roster,at=[4,2])

    def test_choice_requires_current_side_strength_kind_and_count(self):
        available={"a":unit(),"b":unit(4),"c":unit(2),"d":unit(side="AX"),
                   "e":unit(active=False),"f":unit(kind="armor"),"g":unit(size="company"),
                   "h":unit(committed=True)}
        before=deepcopy(available)
        choose=lambda ids:b.nominate(selection(),available,ids,at=[4,2])
        self.assertEqual(choose(["b","a"]),dict(selected=["a","b"],short=[]))
        for ids in (["a","a"],["a"],["a","b","c"],*(["a",k] for k in "cdefgh")):
            with self.assertRaises(ValueError):
                choose(ids)
        self.assertEqual(available,before)

    def test_short_candidate_keeps_mandatory_restoration(self):
        roster={"a":unit(),"b":unit(2),"c":unit(1)}
        self.assertEqual(b.nominate(selection(),roster,["b","a"],at=[4,2])["short"],["b"])
        with self.assertRaises(ValueError):
            b.nominate(selection(),roster,["a","c"],at=[4,2])
        roster["c"]=unit(3,8)
        with self.assertRaisesRegex(ValueError,"UNRESOLVED"):
            b.nominate(selection(),roster,["a","c"],at=[4,2])

    def test_bad_clock_and_false_integers_are_rejected(self):
        for date in ([4,0],[112,1],[True,2],[4,2,1]):
            with self.assertRaises(ValueError):
                b.directive(group(at=date))
        for n in (False,-1,0,5):
            with self.assertRaises(ValueError):
                b.nominate(selection(),{"a":unit(n),"b":unit()},["a","b"],at=[4,2])


    def test_incompatible_shared_event_alias_and_group(self):
        for extra in (group("EXCLUDE_SET"),group("SET",side="CW",refs=["c","d"]),
                      group("SET",parent="another"),group("SET",at=[4,3])):
            data=packet()
            data["groups"].append(extra | dict(id="t",mentions=["m1","m2"]))
            data["pending"]+=["m1","m2"]
            with self.assertRaises(ValueError):
                bind(data)
        for refs in (["s","a"],["u","a"]):
            v=packet()
            v["groups"]=[group(side="CW",refs=refs)]
            with self.assertRaises(ValueError):
                bind(v)

    def test_live_evidence_and_owner_must_agree(self):
        for keys in (dict(status="lost"),dict(withdrawn=True),dict(physical="b")):
            with self.assertRaises(ValueError):
                b.nominate(selection(),{"a":unit(**keys),"b":unit()},["a","b"],at=[4,2])
        with self.assertRaises(ValueError):
            b.nominate(selection()|dict(side="AX"),{"a":unit(side="AX"),"b":unit(side="AX")},
                       ["a","b"],at=[4,2])
        g=group("SCOPE",side="CW",mentions=["m"])
        for members in ({"a":unit(assigned="a")},{"a":unit(),"g":unit(side="AX",assigned="")}):
            with self.assertRaises(ValueError):
                b.assigned(g,members,at=[4,2])

    def test_priority_ties_and_first_rejection_are_stable(self):
        for keys in ("abc","bca","acb","cab","cba","bac"):
            units=dict(zip(keys,[unit(1,2),unit(2,3),unit(4,6)],strict=True))
            with self.assertRaisesRegex(ValueError,"^BL_RANK$"):
                b.nominate(selection(),units,list(keys[:2]),at=[4,2])
            self.assertEqual(b.nominate(selection(),units,list(keys[1:]),at=[4,2])["short"],
                             sorted(keys[1:]))
        tied={"a":unit(2,4),"b":unit(2,4),"c":unit(1,2)}
        with self.assertRaisesRegex(ValueError,"^BL_RANK$"):
            b.nominate(selection(),tied,["a","c"],at=[4,2])


    def test_all_shortlists_against_independent_pair_scores(self):
        from fractions import Fraction
        from itertools import combinations,combinations_with_replacement
        states=[(1,2),(2,4),(3,4),(4,4),(5,8),(1,4),(2,3),(3,6)]
        pairs=list(combinations("abcd",2))
        for strengths in combinations_with_replacement(states,4):
            roster={k:unit(a,m) for k,(a,m) in zip("abcd",strengths,strict=True)}
            def score(pair,f):
                levels=[Fraction(roster[k]["strength"],roster[k]["full"]) for k in pair]
                high=sum(z >= Fraction(3,4) for z in levels)
                return high,sum(f(k,z) for k,z in zip(pair,levels,strict=True) if z < Fraction(3,4))
            absolute={p:score(p,lambda k,z:roster[k]["strength"]) for p in pairs}
            relative={p:score(p,lambda k,z:z) for p in pairs}
            best={p for p in pairs if absolute[p]==max(absolute.values())
                  and relative[p]==max(relative.values())}
            for p in pairs:
                try:
                    b.nominate(selection(),roster,list(p),at=[4,2])
                except ValueError as exc:
                    self.assertNotIn(p,best)
                    if not best and absolute[p][0]==max(absolute.values())[0]:
                        self.assertEqual(str(exc),"UNRESOLVED_BL_PRIORITY")
                else:
                    self.assertIn(p,best)


    def test_same_event_cannot_double_quota_or_mix_arrival_with_withdrawal(self):
        for group1 in (group(side="CW"),selection()):
            v=packet()
            v["groups"]=[group1,selection() | dict(id="s2",mentions=["k","l"])]
            v["pending"]+=["k","l"]
            with self.assertRaises(ValueError):
                bind(v)

    def test_nested_assignment_cycle_cannot_supply_a_withdrawal(self):
        g=group("SCOPE",mentions=["m"])
        with self.assertRaises(ValueError):
            b.assigned(g,{"a":unit(),"g":unit(assigned="x"),"x":unit(assigned="a")},at=[4,2])
