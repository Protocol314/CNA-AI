from dataclasses import replace
from fractions import Fraction
import unittest

from land import corridors as ci, engine
from land.kernel import digest
from tests_land.test_junctions import inspect
from tests_land.test_passages import directions
from tests_land.test_shoreline import data


def regular():
    return ci.compile_row(inspect("CRRS11"),["CRRStr"]*2)


def setup(route=None, **options):
    r = regular() if route is None else route
    d = dict(expected=digest(r),rules=directions(),side="AX",motor=True,
             reverse=False,mode="AGREE",built=[None,True],limit=15)
    return ci.opening(r,**(d | options))


def game(route=None, **options):
    return engine.Engine(ci.name,setup(route,**options),4242)


def go(h,way=""):
    h.submit("v"+str(h.version),h.version,"AX","CROSS",[way])


class Corridors(unittest.TestCase):
    def test_fresh_reading_can_block_earlier_far_edge(self):
        x = inspect("CRRE11")
        prev = ["CRREct"]*2
        for s in ("YYYOCRRXix","YYYYCRRXir","YYYYCRREir","YYYYCRRCit"):
            with self.subTest(s=s):
                r = ci.compile_row(x,prev,s,s)
                self.assertEqual((r["scope"],r["legs"]),("HOLD",[]))
        s = "YYYYCRREit"
        self.assertEqual(ci.compile_row(x,prev,s,s)["scope"],"PRINT")

    def test_missing_later_tariff_prevents_initial_choice(self):
        for key in ("road","salt_allowed"):
            rules = directions()
            del rules[key]
            with self.subTest(key=key),self.assertRaises(ValueError):
                game(rules=rules,mode="TEXT")

    def test_schema_precedes_computation(self):
        s = game().state
        for key in s:
            with self.subTest(missing=key),self.assertRaisesRegex(ValueError,"CI_STATE"):
                ci.validate({k:v for k,v in s.items() if k != key})
        for bad in (None,[],s | {"bogus":False}):
            with self.assertRaisesRegex(ValueError,"CI_STATE"):
                ci.validate(bad)

    def test_both_physical_sides_charge_only_once(self):
        h = game(mode="TEXT")
        go(h)
        self.assertEqual(h.state["spent"],"7")
        self.assertEqual(h.candidates("AX"),[["CROSS",["road"]]])
        go(h,"road")
        self.assertEqual((h.state["spent"],h.state["wear"]),("37/5","44/5"))
        self.assertEqual(h.disposition().outcome,"DONE")
        self.assertFalse(h.disposition().strict)
        self.assertEqual(h.record()["cursor"],0)
        self.assertEqual(h.candidates("AX"),[])
        bundle = h.checkpoint()
        self.assertEqual(engine.restore(bundle,expected=digest(bundle)).state,h.state)

    def test_reverse_uses_new_arrival_and_order(self):
        h = game(mode="TEXT",reverse=True)
        go(h,"road")
        go(h,"track")
        self.assertEqual(h.state["spent"],str(Fraction(2,5)+Fraction(5,3)))
        self.assertEqual(h.state["wear"],str(Fraction(4,5)+Fraction(7,3)))

    def test_denial_and_disagreement_are_separate(self):
        for mode,code in (("AGREE","UNRESOLVED_SALT_ROAD"),("NOTE","ILLEGAL_SALT")):
            h = game(mode=mode)
            go(h,"track")
            self.assertEqual(h.state["phase"],"BLOCKED")
            self.assertEqual(h.state["denied"]["road"],code)
            self.assertEqual(h.state["denied"][""],"ILLEGAL_SALT")
            self.assertEqual(h.candidates("AX"),[])

    def test_not_built_becomes_track_for_this_leg_only(self):
        h = game(built=[None,False])
        go(h)
        self.assertEqual(h.candidates("AX"),[["CROSS",["track"]]])
        go(h,"track")
        self.assertEqual(h.state["spent"],"26/3")

    def test_text_only_applies_to_selected_road(self):
        r = ci.compile_row(inspect("CSSC11"),["CSSCrt"]*2)
        h = game(r,built=[True,None],mode="TEXT")
        go(h,"road")
        self.assertEqual(h.candidates("AX"),[["CROSS",["track"]]])
        self.assertNotIn("line",h.state["rules"]["salt_allowed"])
        with self.assertRaises(ValueError):
            go(h)

    def test_exempt_and_foot_modes_agree(self):
        for motor,kind in ((True,"recon"),(False,"line")):
            for way in ("","road"):
                finals = []
                for mode in ("TEXT","NOTE","AGREE"):
                    h = game(mode=mode,kind=kind,motor=motor)
                    go(h)
                    go(h,way)
                    finals.append((h.state["spent"],h.state["wear"]))
                self.assertEqual(len(set(finals)),1)

    def test_ordinary_row_is_bounded_without_details(self):
        r = ci.compile_row(inspect("CRRE00"))
        h = game(r,built=[None,None],limit=13)
        go(h)
        go(h)
        self.assertEqual(h.state["spent"],"13")
        h = game(r,built=[None,None],limit="129/10")
        go(h)
        self.assertEqual(h.state["denied"],{"":"CP_LIMIT"})
        self.assertEqual(h.state["phase"],"BLOCKED")

    def test_even_row_has_no_middle_and_no_road_assumption(self):
        r = ci.compile_row(inspect("C-R-1-",n=52),["C-R-r-"]*2)
        for flags in ([],[None],[0],[1],[False,None]):
            with self.assertRaises(ValueError):
                game(r,built=flags)
        h = game(r,built=[True])
        go(h,"road")
        self.assertEqual((h.state["phase"],h.state["spent"]),("DONE","2/5"))

    def test_slot_requires_opt_in_water_and_gaps_cannot_open(self):
        r = ci.compile_row(*data())
        self.assertEqual(r["scope"],"SLOT")
        with self.assertRaises(ValueError):
            game(r,built=[None,None])
        h = game(r,built=[None,None],slots=True)
        go(h,"track")
        go(h,"track")
        self.assertEqual(h.state["spent"],"17/3")
        for v in ("YYYYCXXExx","YYYYC?REit","NYYYCRREit"):
            with self.assertRaises(ValueError):
                game(ci.compile_row(*data(v)),slots=True,built=[None,None])

    def test_no_phantom_strip_or_third_side(self):
        x = inspect()
        for args in ((replace(x,first="CRRS00"),),(x,["CRRE00"]*2),
                     (inspect("CRRE11"),),
                     (inspect("CRRE11"),["CRREtr"]*2,"YYYYCRREtr","YYYYCRREtr")):
            with self.subTest(row=args[0].source),self.assertRaises(ValueError):
                ci.compile_row(*args)
        outside = ci.compile_row(inspect(kind="OUTSIDE"))
        self.assertEqual((outside["scope"],outside["legs"]),("OUTSIDE",[]))
        with self.assertRaises(ValueError):
            game(outside,slots=True)
        for field,value in (("scope","DONE"),("legs",[]),("legs",regular()["legs"]*2)):
            with self.assertRaises(ValueError):
                game(regular() | {field:value})
        r = regular()
        r["legs"][1]["origin"] = "clear"
        with self.assertRaises(ValueError):
            game(r)

    def test_changed_evidence_conflicting_modes_and_bad_limit(self):
        for config in (dict(mode="STRICT"),dict(reverse=1),dict(slots=1),dict(motor=1),
                       dict(expected="stale"),dict(limit=-1),dict(kind="convoy")):
            with self.assertRaises(ValueError):
                game(**config)

    def test_actor_and_costs_cannot_be_forged(self):
        h = game()
        self.assertEqual(h.observe("CW"),{"version":0})
        self.assertEqual(h.candidates("CW"),[])
        self.assertNotIn("rules",h.observe("AX"))
        old = h.record()
        for params in (("CW",["track"]),("AX",["road"]),("AX",["track",0])):
            with self.assertRaises(ValueError):
                h.submit("bad",0,params[0],"CROSS",params[1])
        self.assertEqual(h.record(),old)
        go(h)
        for field,v in (("wear","0"),("phase","DONE"),("spent","1"),("ways",[])):
            with self.assertRaises(ValueError):
                ci.validate(h.state | {field:v})
        with self.assertRaises(ValueError):
            engine.Engine(ci.name,h.state,3)

    def test_bad_road_does_not_remove_non_salt_restriction(self):
        r = ci.compile_row(inspect("C-E-1-",n=52),["C-E-r-"]*2)
        h = game(r,mode="TEXT",kind="light_truck",built=[True])
        self.assertEqual(h.state["phase"],"BLOCKED")
        self.assertEqual(h.state["denied"]["road"],"ILLEGAL_DESERT")

    def test_cliff_track_is_directional_across_both_prints(self):
        d = data("YYYYCRREjt")
        r = ci.compile_row(*d)
        self.assertEqual(game(r,built=[None,None]).state["phase"],"BLOCKED")
        h = game(r,reverse=True,built=[None,None])
        go(h,"track")
        self.assertEqual(h.candidates("AX"),[["CROSS",["track"]]])
        go(h,"track")
        self.assertEqual(h.state["spent"],"12")
