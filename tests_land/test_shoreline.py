from copy import deepcopy
from dataclasses import replace
from fractions import Fraction
import unittest

from land import shoreline as ch, passages
from tests_land.test_junctions import inspect
from tests_land.test_passages import directions


def data(v="YPPYCRREit", *, b=None, prior="CRREct", original="CRRE11", n=53, kind="OBSCURED"):
    x = inspect(original,n=n,kind=kind)
    return x,[prior,prior],v,b or v


def quote(args, i=0, back=False, way="", motor=True):
    return ch.quote(*args,i,directions(),"CW",motor,reverse=back,way=way)


class Shoreline(unittest.TestCase):
    def test_blank_margin_cannot_confirm_an_ocean_hex(self):
        for d in (data("OYYYXRRExt",b="YYYYXRRExt",original="XRREX1",prior="XRRExt"),
                  data("YOYYCXXExx",b="YYOYCXXExx",original="CXXEXX",prior="CXXExx")):
            self.assertEqual(ch.inspect(*d,0)["basis"],"HOLD")

    def test_compound_does_not_erase_a_contrary_direction(self):
        x,old,a,b = data("YYYYCRREht")
        for sign in "uDUwr0":
            with self.subTest(sign=sign),self.assertRaises(ValueError):
                quote((x,[old[0],"CRRE"+sign+"t"],a,b))
        for sign in "td?":
            self.assertEqual(quote((x,[old[0],"CRRE"+sign+"t"],a,b)),(9,9))

    def test_partial_number_has_only_a_cost_comparison(self):
        d = data()
        self.assertEqual(ch.inspect(*d,0)["basis"],"SLOT")
        self.assertEqual(quote(d),(11,11))
        self.assertEqual(quote(d,back=True),(7,8))
        self.assertEqual(quote(d,way="track"),(Fraction(11,3),Fraction(11,3)))
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_BJ_NUMBER"):
            passages.step(d[0],*d[1],directions(),"CW",True,"C5333","C5334")

    def test_printed_names_and_partial_do_not_grant_movement(self):
        full = ch.inspect(*data("YYYYCRREit"),1)
        self.assertEqual(full["basis"],"PRINT")
        self.assertFalse(full["access"])
        self.assertEqual(ch.inspect(*data("YYYYCRREit",b="YYPYCRREit"),1)["basis"],"SLOT")

    def test_omitted_even_and_opposite_edge_do_not_participate(self):
        d = data("Y-Y-C-R-0-",prior="C-R-0-",original="C-R-0-",n=52)
        self.assertEqual(quote(d),(7,8))
        self.assertEqual(quote(d,back=True),(5,7))
        for idx in (-1,1,False,0.0):
            with self.subTest(idx=idx),self.assertRaises(ValueError):
                quote(d,idx)
        with self.assertRaises(ValueError):
            quote(data("YYYYCRREit",n=52,prior="C-R-0-",original="C-R-0-"))

    def test_one_clear_half_cannot_create_shared_ground(self):
        for b in ("YPPYCCREit","YPPYC?REit","YPPYCR?Eit","YPPYCRXEit"):
            for i in range(2):
                with self.subTest(b=b,i=i),self.assertRaises(ValueError):
                    quote(data(b=b),i)
        for i in range(2):
            with self.assertRaisesRegex(ValueError,"OVERLAP"):
                quote(data("YYYYCCREit",original="CCRE11",prior="CCREct"),i)

    def test_sea_needs_an_entire_endpoint(self):
        land = data("YYYYCRRExx",prior="CRRExx",kind="COAST")
        self.assertEqual(ch.inspect(*land,0)["basis"],"HOLD")
        for i in range(2):
            with self.assertRaisesRegex(ValueError,"UNRESOLVED"):
                quote(land,i)
        for i in range(2):
            sea = data("YYYYCXXExx",prior="CXXExx",original="CXXEXX",kind="COAST")
            self.assertEqual(ch.inspect(*sea,i)["basis"],"WATER")
            with self.assertRaisesRegex(ValueError,"ILLEGAL_WATER"):
                quote(sea,i)

    def test_one_outer_sea_cell_excludes_only_its_own_leg(self):
        d = data("YYYYXRRExr",prior="XRRExr",original="XRREX1",kind="COAST")
        self.assertEqual(ch.inspect(*d,0)["basis"],"WATER")
        self.assertEqual(quote(d,1),(6,3))
        with self.assertRaises(ValueError):
            quote(d,0,way="road")

    def test_no_hex_and_missing_name_are_different(self):
        d = data("OOYYXXXXxx",b="OOYY??XX?x",prior="XXXXxx",original="XXXXXX")
        self.assertEqual(ch.inspect(*d,0)["basis"],"ABSENT")
        self.assertEqual(ch.inspect(*d,1)["basis"],"WATER")
        with self.assertRaisesRegex(ValueError,"NUMBER"):
            quote(data("NYYYCRREit"))
        self.assertEqual(quote(data("NYYYCRREit"),1),(6,3))

    def test_water_requires_both_readers_and_prior_support(self):
        d = data("YYYYXRRExt",b="YYYY?RRExt",original="XRREX1",prior="XRRExt")
        self.assertEqual(ch.inspect(*d,0)["basis"],"HOLD")
        self.assertEqual(ch.inspect(*data("YYYYXRRExt"),0)["basis"],"HOLD")
        with self.assertRaises(ValueError):
            quote(data("OYYYCRREit"))

    def test_different_far_end_does_not_remove_near_cost(self):
        d = data(b="YPPYCRR?ir")
        self.assertEqual(quote(d),(11,11))
        with self.assertRaises(ValueError):
            quote(d,1)

    def test_composite_direction_uses_same_edge_both_ways(self):
        for mark in ("j","k"):
            d = data("YYYYCRRE"+mark+"t")
            with self.assertRaisesRegex(ValueError,"ESCARPMENT"):
                quote(d,back=mark=="k",way="track")
            with self.assertRaisesRegex(ValueError,"ESCARPMENT"):
                quote(d,back=mark=="j")
            self.assertIsInstance(quote(d,back=mark=="j",way="track")[0],Fraction)
        self.assertEqual(quote(data("YYYYCRREht"),way="track"),(3,3))

    def test_rail_never_grants_transport_or_road_upgrade(self):
        for mark in "flg":
            d = data("YYYYCRRE"+mark+"t")
            link = "road" if mark == "g" else "track"
            self.assertIsInstance(quote(d,way=link)[0],Fraction)
            with self.assertRaises(ValueError):
                quote(d,way="rail")
            with self.assertRaises(ValueError):
                quote(d,way="track" if mark=="g" else "road")

    def test_old_readings_and_new_directions_both_needed(self):
        for d in (data(prior="CRREtt"),data(original="CRRE01"),
                  data(b="YYYYCRREht"),data("YYYYCRREct"),data("YYYYCCCEit")):
            with self.subTest(d=d[2]),self.assertRaises(ValueError):
                quote(d)

    def test_immutable_evidence_and_only_bj_holds(self):
        d = data()
        before = deepcopy(d)
        quote(d)
        self.assertEqual(d,before)
        for v in ((replace(d[0],source="OPEN_PAIR"),*d[1:]),(d[0],d[1][:1],*d[2:]),
                  data(kind="OUTSIDE"),data(kind="OPEN_PAIR",prior="CRREtt"),
                  data("YYYCRREit"),data("YYYYCRRE?*")):
            with self.assertRaises(ValueError):
                quote(v)
        for val in (0,"",None):
            with self.assertRaises(ValueError):
                quote(d,back=val)
