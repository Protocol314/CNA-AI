from dataclasses import replace
from fractions import Fraction
import unittest

from land import passages as p
from tests_land.test_junctions import inspect, source, table
from land.junctions import inspect as scan


def directions():
    t = table()
    t["crossing"].update(up=[2,4,3], down=[1,2,1])
    return t


def strip(a, b=None, old="CRRE11"):
    return inspect(old), a, a if b is None else b


def quote(data, start, end, **options):
    return p.step(*data, directions(), "AX", True, start, end, **options)


def correction():
    return dict(local_applied=True, strict_approved=False, propagate=False,
                scope="UNDIRECTED_EDGE", guard="NO_DIRECTION", value="ESCARPMENT",
                target="B1211/B1311")


class Passages(unittest.TestCase):
    def test_two_slopes_invert_independently(self):
        d = strip("CRREud")
        self.assertEqual(quote(d, "C5333", "C5334"), (11,11))
        self.assertEqual(quote(d, "C5334", "C5333"), (7,8))
        self.assertEqual(quote(d, "C5334", "D5302"), (8,4))
        self.assertEqual(quote(d, "D5302", "C5334"), (11,11))

    def test_single_leg_does_not_confer_passage(self):
        d = strip("CRRE0t", "CRRE0r", old="CRRE01")
        self.assertEqual(quote(d, "C5333", "C5334"), (7,8))
        with self.assertRaises(ValueError):
            quote(d, "C5334", "D5302")
        with self.assertRaises(ValueError):
            quote(d, "C5333", "D5302")

    def test_omitted_site_is_never_billable(self):
        d = (inspect("C-R-1-", n=52), "C-R-u-", "C-R-u-")
        self.assertEqual(quote(d, "C5233", "D5201"), (11,11))
        with self.assertRaises(ValueError):
            quote(d, "C5233", "C5234")

    def test_failed_end_does_not_block_other_end(self):
        x = inspect("CRRE00","CRRC00")
        d = (x, "CRRE00", "CRRC00")
        self.assertEqual(quote(d, "C5333", "C5334"), (7,8))
        with self.assertRaises(ValueError):
            quote(d, "C5334", "D5302")
        self.assertEqual(quote((x,"CRRE00","CRRE00"), "C5334", "D5302"), (6,3))

    def test_no_invented_third_kind_or_bad_alias(self):
        for a in ("CRRCtt","CRCEtt","CXXEtt","C??Ett"):
            with self.assertRaises(ValueError):
                quote(strip(a), "D5302", "C5334")

    def test_missing_surface_and_road_are_separate(self):
        d = strip("CRREtt")
        self.assertEqual(quote(d, "C5333", "C5334"), (7,8))
        self.assertEqual(quote(d, "C5333", "C5334", way="track"),
                         (Fraction(7,3),Fraction(8,3)))
        with self.assertRaises(ValueError):
            quote(d, "C5333", "C5334", way="road")
        with self.assertRaises(ValueError):
            quote(strip("CRRE0t"), "C5333", "C5334")

    def test_double_reversal_partial_data_and_multi_feature(self):
        for a in ("CRREct", "CRRE?t", "CRRElt", "CRRExt"):
            with self.assertRaises(ValueError):
                quote(strip(a), "C5333", "C5334")
        with self.assertRaises(ValueError):
            quote(strip("CRREtt", old="CRRE01"), "C5333", "C5334")
        for a in ("CRREt", "CRREtm", "C-R-u-", "CRRE10", "", None):
            with self.assertRaises(ValueError):
                p.segments(*strip(a))

    def test_previous_records_cannot_be_relabelled(self):
        d = strip("CRREuu")
        with self.assertRaises(ValueError):
            p.segments(replace(d[0], reason=""), *d[1:])
        with self.assertRaises(ValueError):
            p.segments(inspect(), "CRRE00", "CRRE00")

    def test_faint_approach_never_makes_a_through_route(self):
        v = source(kind="PAIR_ONLY")
        v["history"] = [dict(id=v["id"], review="PAIR_ONLY", reader=["?CL","YCL","Y?L"],
                             printed_pair=True, adjacent_labels="?Y")]
        d = (scan(v, "CRRE00","CRRE00"), "CRRE00","CRRE00")
        self.assertEqual(quote(d, "C5334", "D5302"), (6,3))
        with self.assertRaises(ValueError):
            quote(d, "C5333", "C5334")

    def test_coast_and_unclear_overlap_never_use_track(self):
        for kind in ("COAST","OPEN_SCAN","KEEP_SEPARATE","OBSCURED","OUTLINE_ONLY"):
            d = (inspect("CRRE11", kind=kind), "CRREtt", "CRREtt")
            with self.assertRaises(ValueError):
                quote(d, "C5333", "C5334", way="track")

    def test_motor_cliff_denied_wadi_and_ridge_valid(self):
        for marker in "UD":
            with self.assertRaisesRegex(ValueError, "ESCARPMENT"):
                quote(strip("CRRE"+marker+"t"), "C5333", "C5334")
        self.assertEqual(quote(strip("CRREws"), "C5333", "C5334"), (13,16))
        self.assertEqual(quote(strip("CRREws"), "D5302", "C5334"), (14,13))

    def test_unoriented_correction_requires_two_flanking_sides(self):
        before = correction()
        support = ["B1210","B1312"]
        d = p.cliff(before, support, "UU", "UU")
        self.assertEqual(d["candidate"], "B1311")
        self.assertFalse(d["approved"])
        flip = dict(before, target="B1311/B1211")
        self.assertEqual(d, p.cliff(flip, list(reversed(support)), "UU", "UU"))
        for a,b in (("UD","UD"),("DD","UU"),("U?","U?")):
            self.assertIsNone(p.cliff(before, support, a,b)["candidate"])
        for pair in (["B1210","B1210"],["B1410","B1312"],["A1210","B1312"]):
            with self.assertRaises(ValueError):
                p.cliff(before, pair, "UU", "UU")


    def test_foot_cost_distinguishes_cliff_directions(self):
        d = strip("CRREUt")
        self.assertEqual(p.step(*d, directions(), "CW", False, "C5333", "C5334"), (9, 0))
        self.assertEqual(p.step(*d, directions(), "CW", False, "C5334", "C5333"), (5, 0))

    def test_cliff_facing_sorted_endpoints_and_bad_data(self):
        anchors = ["B1210","B1312"]
        self.assertEqual(p.cliff(correction(), anchors, "DD", "DD")["candidate"], "B1211")
        with self.assertRaises(ValueError):
            p.cliff(None, anchors, "UU", "UU")

    def test_unknowns_are_not_positive_support(self):
        for f in ("0","t"):
            with self.assertRaisesRegex(ValueError, "PRIOR_MARK"):
                quote(strip("CRRE"+f+"t", old="CRRE?1"), "C5333", "C5334")


    def test_reverse_pairing_matches_explicit_costs_for_symmetric_terrain(self):
        # Use the same terrain at each end, so only the edge can change a quote.
        symbols = "0trwsudUD"
        reverse = dict(zip(symbols, "0trwsduDU", strict=True))
        for f in symbols:
            with self.subTest(feature=f):
                mark = "0" if f == "0" else "1"
                x = inspect("CCCC"+mark+"1")
                first, other = ("CCCC"+k+"t" for k in (f,reverse[f]))
                for side in ("AX","CW"):
                    a = p.step(x, first, first, directions(), side, False, "C5333","C5334")
                    b = p.step(x, other, other, directions(), side, False, "C5334","C5333")
                    self.assertEqual(a,b)
                    self.assertGreater(a[0],0)
                    self.assertEqual(a[1],0)

    def test_different_middle_on_either_reading_blocks_both_legs(self):
        for k in (1,2):
            invalid = list("CRREtt")
            invalid[k] = "?"
            d = strip("CRREtt", "".join(invalid))
            for first,second in (("C5333","C5334"),("D5302","C5334")):
                with self.assertRaisesRegex(ValueError, "TERRAIN"):
                    quote(d, first, second)
