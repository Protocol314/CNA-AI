"""DW. Position checks for real and missing exemptions."""
from copy import deepcopy
from itertools import combinations,product
import unittest

from land import opening_stacks as m
from land.kernel import digest
from tests_land.test_opening_grades import setup,unit
from tests_land.test_site_limits import sample


def record(u):
    return dict(physical=u["physical"],post=None,marked=False,pure=False,
                zero_plus=False,motor=False)


def example():
    ground=sample()
    army=setup()
    for u in army["units"].values():
        u["at"]="A0101"
    ground["menus"]={k:list(ground["sites"]) for k in army["units"]}
    return dict(army=army,ground=ground,services={k:record(u) for k,u in army["units"].items()},
                omitted=[],nonland={},special={},proof=digest("prior"),company_max=3)


def independent(n=0,aa=False,grade="battalion"):
    v=example()
    for k in ("a","b","c","d","b0","b1","b2","c0","c1","c2"):
        for d in (v["services"],v["army"]["units"],v["ground"]["menus"]):
            del d[k]
    v["army"]["singles"]={}
    for i in range(n):
        k=str(i)
        body=unit(k,"company","company",at="A0101",current=None,maximum=None) if grade=="company" else (
            unit(k,"battalion","line",at="A0101"))
        v["army"]["units"][k]=body
        v["services"][k]=dict(record(body),pure=aa)
        v["ground"]["menus"][k]=list(v["ground"]["sites"])
    return v


def check(v):
    return m.review(v,expected=digest(v))


def site(v,k="A0101"):
    return check(v)["sites"][k]


def put(v,k):
    for u in v["army"]["units"].values():
        u["at"]=k


def posting(v,k="A0101",g=True):
    for reader in ("first","second"):
        v["ground"][reader][k][1]=g


class Stacks(unittest.TestCase):
    def test_only_roots_and_never_authorizes(self):
        v=example()
        r=site(v)
        self.assertEqual(r["pieces"],["a"])
        self.assertEqual(r["outcomes"],[[9,0]])
        self.assertEqual(r["status"],"OVER")
        x=check(v)
        self.assertEqual(x["strict"],"UNRESOLVED")
        self.assertFalse(x["activated"])

    def test_actual_post_and_remote_marker(self):
        v=independent(4)
        posting(v)
        s=v["services"]["0"]
        s.update(post="A0506",marked=True)
        self.assertEqual(site(v)["status"],"OVER")
        s["post"]="A0101"
        self.assertEqual(site(v)["status"],"FIT")
        self.assertEqual(site(v)["outcomes"],[[6,0]])

    def test_disagreement_about_post(self):
        v=independent(4)
        v["services"]["0"].update(post="A0101",marked=True)
        self.assertEqual(site(v)["status"],"DEPENDENT")
        self.assertEqual(site(v)["outcomes"],[[6,0],[8,0]])

    def test_hq_with_foreign_attachment(self):
        v=example()
        posting(v)
        for s in v["services"].values():
            s.update(post="A0101",marked=True)
        self.assertEqual(site(v)["outcomes"],[[0,0]])
        v["services"]["c1"].update(post=None,marked=False)
        self.assertEqual(site(v)["status"],"DEPENDENT")

    def test_post_requires_mark(self):
        v=example()
        v["services"]["a"]["post"]="A0101"
        with self.assertRaises(ValueError):
            check(v)

    def test_city_vs_limited_slots(self):
        v=independent(6,True)
        put(v,"B1232")
        self.assertEqual(site(v,"B1232")["outcomes"],[[0,0]])
        put(v,"A0506")
        self.assertEqual(site(v,"A0506")["outcomes"],[[12,0]])
        put(v,"A0101")
        self.assertEqual(site(v)["outcomes"],[[0,0]])

    def test_aa_can_choose_nonuniform_weights(self):
        v=independent(3,True)
        v["ground"]["scale"].update(airfield=2,strip=1)
        v["army"]["units"]["2"]["current"]=2
        r=site(v)
        self.assertEqual(r["outcomes"],[[0,1],[2,0]])

    def test_air_slot_does_not_cover_attached_unit_twice(self):
        v=independent(3,True)
        v["ground"]["scale"].update(airfield=2,strip=1)
        posting(v)
        v["services"]["0"].update(marked=True,post="A0101")
        self.assertEqual(site(v)["outcomes"],[[0,0]])

    def test_zero_plus_requires_not_motorized(self):
        v=independent(4)
        s=v["services"]["0"]
        s.update(zero_plus=True,motor=True)
        self.assertEqual(site(v)["status"],"OVER")
        s["motor"]=None
        self.assertEqual(site(v)["status"],"DEPENDENT")
        s["motor"]=False
        self.assertEqual(site(v)["status"],"FIT")

    def test_independent_company_limit(self):
        v=independent(4,False,"company")
        self.assertEqual(site(v)["outcomes"],[[0,4]])
        self.assertEqual(site(v)["status"],"OVER")
        put(v,"B1232")
        self.assertEqual(site(v,"B1232")["status"],"FIT")

    def test_assigned_unattached_company(self):
        v=example()
        v["army"]["units"]["b0"].update(grade="company",level="company",kind="company",
                                         attached=None,maximum=None,current=None)
        self.assertEqual(site(v)["outcomes"],[[9,0]])
        v["army"]["units"]["b0"]["assigned"]=None
        self.assertEqual(site(v)["outcomes"],[[9,1]])

    def test_unknown_size_and_air(self):
        v=independent(4)
        v["services"]["0"]["pure"]=True
        v["ground"]["second"]["A0101"][2]=None
        self.assertEqual(site(v)["status"],"UNRESOLVED")
        v["services"]["0"]["pure"]=False
        self.assertEqual(site(v)["status"],"OVER")
        v["army"]["units"]["0"]["current"]=None
        self.assertEqual(site(v)["status"],"DEPENDENT")

    def test_missing_ground_never_free(self):
        v=independent(1)
        v["ground"]["first"]["A0101"][0]=None
        self.assertEqual(site(v)["status"],"UNRESOLVED")

    def test_choices_of_limit(self):
        v=independent(3)
        v["ground"]["first"]["A0101"][0]="MOUNTAIN"
        self.assertEqual(site(v)["status"],"DEPENDENT")
        v["ground"]["first"]["A0101"][0]="CITY"
        self.assertEqual(site(v)["status"],"FIT")

    def test_no_opposition_or_foreign_box(self):
        v=independent(2)
        v["army"]["units"]["0"]["side"]="CW"
        with self.assertRaises(ValueError):
            check(v)
        put(v,"BOX/START")
        for u in v["army"]["units"].values():
            u["side"]="CW"
        with self.assertRaises(ValueError):
            check(v)
        for u in v["army"]["units"].values():
            u["side"]="AX"
        self.assertEqual(site(v,"BOX/START")["status"],"BOX")

    def test_omit_and_supplement(self):
        v=example()
        v["ground"]["menus"]["ship"]=v["ground"]["menus"].pop("a")
        v.update(omitted=["ship"],special={"a":"A0101"},
                 nonland={"ship":dict(physical="boat",kind="SHIP",evidence=digest("deck"))})
        self.assertEqual(site(v)["pieces"],["a"])
        for row in (dict(omitted=["ship","ship"]),dict(special={}),dict(special={"a":"B1232"}),
                    dict(omitted=[]),dict(omitted=["x"]),dict(omitted=["ship","b"])):
            with self.assertRaises(ValueError):
                check(v|row)

    def test_no_extra_fighting_counter(self):
        v=example()
        del v["ground"]["menus"]["b0"]
        v["special"]["b0"]="A0101"
        with self.assertRaises(ValueError):
            check(v)

    def test_services_cover_and_physical_match(self):
        for delta in (dict(motor=0),dict(zero_plus=1),dict(marked=2),dict(pure="no"),
                      dict(physical="replacement"),dict(free=True),dict(marked=True,post="B9123")):
            v=example()
            v["services"]["b1"].update(delta)
            with self.assertRaises(ValueError):
                check(v)
        del v["services"]["b0"]
        with self.assertRaises(ValueError):
            check(v)

    def test_all_menus_including_subordinates(self):
        v=example()
        v["ground"]["menus"]["b0"]=["B1232"]
        with self.assertRaises(ValueError):
            check(v)

    def test_input_identity_and_seal(self):
        v=example()
        u=deepcopy(v)
        r=check(v)
        seal=r.pop("seal")
        self.assertEqual(seal,digest(r))
        self.assertEqual(u,v)
        v["company_max"]=False
        with self.assertRaises(ValueError):
            check(v)
        with self.assertRaises(ValueError):
            m.review(u,expected=digest(v))

    def test_only_the_selected_units_are_exempt(self):
        for n in range(1,6):
            for small in product([False,True],repeat=n):
                v=independent(n,True)
                for k,tiny in enumerate(small):
                    if tiny:
                        v["army"]["units"][str(k)]["current"]=1
                v["ground"]["scale"].update(airfield=2,strip=1)
                costs=set()
                for counted in combinations(small,max(n-2,0)):
                    costs.add((2*counted.count(False),counted.count(True)))
                self.assertEqual(site(v)["outcomes"],list(map(list,sorted(costs))))

    def test_incomplete_relief_cannot_be_used_to_hide_unknowns(self):
        v=independent(3,True)
        v["ground"]["scale"].update(airfield=2,strip=1)
        v["services"]["0"].update(marked=True,post="A0101")
        self.assertEqual(site(v)["outcomes"],[[0,0],[2,0]])

    def test_no_unproven_omission(self):
        v=independent(4)
        v["omitted"]=["0"]
        del v["army"]["units"]["0"],v["services"]["0"]
        for nonland in ({},{"0":dict(physical="f1",kind="SHIP",evidence=digest("deck"))},
                        {"0":dict(physical="f0",kind="LAND",evidence=digest("deck"))}):
            with self.assertRaises(ValueError):
                check(v|dict(nonland=nonland))

    def test_only_explicit_individual_zero(self):
        for k in ("a","d"):
            v=example()
            v["services"][k]["zero_plus"]=True
            with self.assertRaises(ValueError):
                check(v)

    def test_two_air_readings(self):
        v=independent(4)
        v["services"]["0"]["pure"]=True
        v["ground"]["second"]["A0101"][2]="STRIP"
        self.assertEqual(site(v)["status"],"FIT")
        v["ground"]["second"]["A0101"][2]="BASIN"
        self.assertEqual(site(v)["status"],"DEPENDENT")
        v["ground"]["first"]["A0101"][2]="ALIGHTING"
        self.assertEqual(site(v)["status"],"OVER")

    def test_shared_index(self):
        v=independent(4)
        for k in ("0","2"):
            v["services"][k].update(post="A0101",marked=True)
        self.assertEqual(site(v)["outcomes"],[[4,0],[8,0]])

    def test_boolean_proof_rejected(self):
        with self.assertRaises(ValueError):
            check(example()|dict(proof=True))
