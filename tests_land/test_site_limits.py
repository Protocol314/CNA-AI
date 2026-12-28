"""DV. Geography for initial occupancy, with field-level conflicts."""
from copy import deepcopy
import unittest

from land import site_limits as m
from land.kernel import digest


def sample():
    reading={"A0101":["COMMON",False,"AIRFIELD"],"B1232":["CITY",False,"STRIP"],
             "A0506":["MOUNTAIN",True,"BASIN"],"C2101":["DESERT",False,"NONE"]}
    sites={k:"LAND" for k in reading}|{"BOX/START":"BOX"}
    return dict(sites=sites,first=reading,second=deepcopy(reading),menus={"a":list(sites)},
                scale=dict(common=7,city=9,mountain=4,airfield=6,strip=2),
                proof=digest("prior"),readers=[digest("left"),digest("right")])


def read(v):
    return m.classify(v,expected=digest(v))


def cell(v,s="A0101"):
    return read(v)["sites"][s]


class Sites(unittest.TestCase):
    def test_explicit_city_and_ground(self):
        v=sample()
        self.assertEqual(cell(v)["limits"],[7])
        self.assertEqual(cell(v,"B1232")["limits"],[9])
        self.assertEqual(cell(v,"A0506")["limits"],[4])
        self.assertEqual(cell(v,"C2101")["limits"],[7])
        self.assertTrue(cell(v,"B1232")["city"])
        self.assertFalse(cell(v,"B1232")["garrison"])
        self.assertTrue(cell(v,"A0506")["garrison"])

    def test_separate_air_and_ground(self):
        v=sample()
        self.assertEqual(cell(v)["air_slots"],6)
        self.assertEqual(cell(v,"B1232")["air_slots"],2)
        self.assertEqual(cell(v,"A0506")["air_slots"],0)
        self.assertTrue(cell(v,"B1232")["city"])

    def test_offboard_is_explicit(self):
        r=cell(sample(),"BOX/START")
        self.assertTrue(r["box"])
        self.assertEqual(r["limits"],[])
        self.assertIsNone(r["air_slots"])
        self.assertEqual(r["issues"],[])

    def test_same_limit_not_terrain_consensus(self):
        v=sample()
        v["first"]["A0101"][0]="SALT"
        r=cell(v)
        self.assertEqual(r["limits"],[7])
        self.assertIsNone(r["ground"])
        self.assertFalse(r["city"])
        self.assertEqual(r["issues"],["TERRAIN"])

    def test_different_ground_results_retained(self):
        v=sample()
        v["second"]["A0101"][0]="MOUNTAIN"
        self.assertEqual(cell(v)["limits"],[4,7])
        v["second"]["A0101"][0]="CITY"
        self.assertEqual(cell(v)["limits"],[7,9])
        self.assertIsNone(cell(v)["city"])

    def test_unread_cannot_grant_a_slot(self):
        v=sample()
        for k in ("first","second"):
            v[k]["A0101"]=[None,None,None]
        r=cell(v)
        self.assertFalse(r["box"])
        self.assertIsNone(r["ground"])
        self.assertEqual(r["limits"],[])
        self.assertIsNone(r["air_slots"])
        self.assertIsNone(r["city"])
        self.assertEqual(r["issues"],["AIR","GARRISON","TERRAIN"])

    def test_one_unknown_ground_is_not_a_bound(self):
        v=sample()
        v["second"]["A0101"][0]=None
        self.assertEqual(cell(v)["limits"],[])
        self.assertEqual(cell(v)["air_slots"],6)

    def test_conflicting_field_does_not_erase_other_results(self):
        v=sample()
        v["second"]["A0101"][2]="STRIP"
        r=cell(v)
        self.assertIsNone(r["air_slots"])
        self.assertEqual(r["limits"],[7])
        self.assertFalse(r["garrison"])
        self.assertIn("A0101",read(v)["pending"])

    def test_conflicting_assignment(self):
        v=sample()
        v["second"]["A0101"][1]=True
        self.assertIsNone(cell(v)["garrison"])
        self.assertEqual(cell(v)["issues"],["GARRISON"])

    def test_coast_still_requires_verified_terrain(self):
        v=sample()
        v["sites"]["A0101"]="COAST"
        self.assertEqual(cell(v)["limits"],[7])
        v["sites"]["A0101"]="WATER"
        with self.assertRaises(ValueError):
            read(v)

    def test_reader_must_cover_the_whole_map_only(self):
        for k in ("first","second"):
            for site in ("A0101","BOX/START","A0202"):
                v=sample()
                if site in v[k]:
                    del v[k][site]
                else:
                    v[k][site]=["COMMON",False,"NONE"]
                with self.assertRaises(ValueError):
                    read(v)

    def test_menu_set_exact(self):
        for sites in ([],["X"],["A0101","A0101"],["A0101"]):
            v=sample()
            v["menus"]["a"]=sites
            with self.assertRaises(ValueError):
                read(v)

    def test_duplicate_readings(self):
        for alias in ("reader","row"):
            v=sample()
            if alias=="reader":
                v["readers"][0]=v["readers"][1]
            else:
                v["first"]["A0101"]=v["second"]["A0101"]
            with self.assertRaises(ValueError):
                read(v)

    def test_invalid_terrain_or_flags(self):
        for x in ([],None,["SEA",False,"NONE"],["CITY",1,"NONE"],
                  ["SALT",False,""],["BOX",False,"AIRFIELD"]):
            v=sample()
            v["first"]["A0101"]=x
            with self.assertRaises(ValueError):
                read(v)

    def test_bad_reference(self):
        for key in ("A0001","A0234","F1012","BOX/X","A0100","A6103"):
            v=sample()
            v["sites"][key]="LAND"
            v["menus"]["a"].append(key)
            for side in ("first","second"):
                v[side][key]=["COMMON",False,"NONE"]
            with self.assertRaises(ValueError):
                read(v)

    def test_box_spoof(self):
        v=sample()
        v["sites"]["A0101"]="BOX"
        del v["first"]["A0101"],v["second"]["A0101"]
        with self.assertRaises(ValueError):
            read(v)

    def test_box_grammar_shared_with_opening(self):
        for name in ("OPEN LAND","West","T-X","East's Parc","Zone W.","Öst"):
            v=sample()
            old,new="BOX/START","BOX/"+name
            v["sites"][new]=v["sites"].pop(old)
            v["menus"]["a"][-1]=new
            self.assertTrue(cell(v,new)["box"])
        for name in ("A","A_","LEFT_BOX","A0101","A0101+3","/WEST"," WEST",""):
            v=sample()
            old,new="BOX/START","BOX/"+name
            v["sites"][new]=v["sites"].pop(old)
            v["menus"]["a"][-1]=new
            with self.assertRaises(ValueError):
                read(v)

    def test_box_grammar_shared_with_opening(self):
        for name in ("OPEN LAND","West","T-X","East's Parc","Zone W.","Öst"):
            v=sample()
            old,new="BOX/START","BOX/"+name
            v["sites"][new]=v["sites"].pop(old)
            v["menus"]["a"][-1]=new
            self.assertTrue(cell(v,new)["box"])
        for name in ("A","A_","LEFT_BOX","A0101","A0101+3","/WEST"," WEST",""):
            v=sample()
            old,new="BOX/START","BOX/"+name
            v["sites"][new]=v["sites"].pop(old)
            v["menus"]["a"][-1]=new
            with self.assertRaises(ValueError):
                read(v)

    def test_scale(self):
        for k,x in (("common",True),("city",7),("mountain",9),("airfield",1),("strip",0)):
            v=sample()
            v["scale"][k]=x
            with self.assertRaises(ValueError):
                read(v)

    def test_no_approval_and_pin(self):
        v=sample()
        pin=digest(v)
        r=read(v)
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertFalse(r["activated"])
        self.assertEqual(r["seal"],digest({k:q for k,q in r.items() if k!="seal"}))
        r["sites"]["A0101"]["limits"].clear()
        self.assertEqual(digest(v),pin)
        v["menus"]["a"].reverse()
        with self.assertRaises(ValueError):
            m.classify(v,expected=pin)
