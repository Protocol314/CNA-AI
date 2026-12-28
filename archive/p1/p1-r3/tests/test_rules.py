import unittest

from catalog import compare_row
from joins import resolve, projection
from identity import decide, stable, check_history, normal


class SourceRules(unittest.TestCase):
    def test_kind(self):
        self.assertRaises(ValueError, compare_row, ["X","1","DIFFERENT","note"], ["X","1","DIFFERENT","note"])

    def test_location_only(self):
        val = ["CORRECTION","3","LOCATOR","note"]
        self.assertEqual("LOCATOR", compare_row(val, val))

    def test_unreadable(self):
        val = ["CORRECTION","?","DIFFERENT","note"]
        self.assertEqual("UNKNOWN", compare_row(val, val))

    def test_change_requires_both(self):
        val = ["CORRECTION","2","DIFFERENT","note"]
        self.assertEqual("DISPUTED", compare_row(val, ["CORRECTION","2","SAME","note"]))
        self.assertEqual("DISPUTED", compare_row(val, ["CORRECTION","1","DIFFERENT","note"]))

    def test_context(self):
        for code in ("DIFFERENT","EXTEND","SAME","RELATED"):
            val = ["NOTE","2",code,"note"]
            self.assertEqual(code, compare_row(val, [*val[:3],"other"]))

    def test_bad_notes(self):
        for note in (None, "", "x"*81, "aaa\nbbb", True):
            val = ["NOTE","2","EXTEND",note]
            self.assertRaises(ValueError, compare_row, val, val)


class Edges(unittest.TestCase):
    def test_never_fill_digit(self):
        self.assertEqual("INCOMPLETE", resolve("YCL","?CL","L"))
        self.assertEqual("INCOMPLETE", resolve("Y?L","Y?L","L"))

    def test_prior_conflict(self):
        self.assertEqual("PRIOR_CONFLICT", resolve("YCL","YCL","l"))

    def test_open_closed(self):
        self.assertEqual("DISPUTED", resolve("YOL","YCL","?"))
        self.assertEqual("l", projection("YOL"))
        self.assertEqual("M", projection("YCM"))

    def test_digit_mismatch(self):
        self.assertEqual("WRONG_NUMBER", resolve("XCL","XCL","?"))
        self.assertEqual("SUPPORTED", resolve("YCS","YCS","S"))

    def test_invalid_probe(self):
        for v in (None, "YAL", "QCL", "", 0):
            self.assertRaises(ValueError, resolve, v, "YCL", "?")


class Records(unittest.TestCase):
    def test_scope(self):
        self.assertNotEqual(stable("AX","x"),stable("CW","x"))
        self.assertNotEqual(stable("CW","x"),stable("CW","xx"))
        self.assertEqual(stable("CW","x"),stable("CW","x"))

    def test_bad_id(self):
        for v in ("../", "", "A"*128, 42):
            self.assertRaises(ValueError, stable, "AX", v)

    def test_edition(self):
        for edition in ("SPI79", "SPI79_SEP_REVIEW"):
            self.assertEqual([8,1], decide(edition, [6,1], [8,1], True))
        self.assertIsNone(decide("UNKNOWN", [6,1], [8,1], True))

    def test_unverified_identity(self):
        self.assertIsNone(decide("SPI79", [6,1], [8,1], False))
        self.assertIsNone(decide("SPI79", None, [8,1], True))
        self.assertIsNone(decide("SPI79", [6,1], [8,1], True, direct=True))

    def test_bounds(self):
        for v in ("111/4", "999/2", "1/0", "1/1/2", "1/01", False):
            self.assertRaises(ValueError, normal, v, "GT")
        self.assertEqual(normal("3/61","OA"), normal("61/3","GT"))

    def test_cannot_backfill(self):
        self.assertRaises(ValueError, check_history, [("return",[3,2])])
        self.assertRaises(ValueError, check_history, [("initial",[1,1]),("arrive",[3,2])])
        self.assertRaises(ValueError, check_history, [("arrive",[3,2]),("withdraw",[3,2])])

    def test_reappearance(self):
        self.assertEqual("ACTIVE", check_history([("initial",[1,1]),("withdraw",[2,3]),("return",[3,2])]))
        self.assertEqual("WITHDRAWN", check_history([("arrive",[1,2]),("withdraw",[2,1])]))
