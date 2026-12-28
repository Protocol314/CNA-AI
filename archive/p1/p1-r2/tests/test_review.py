import unittest

from boundaries import survey, classify
from schedules import date, timeline, markers, reconcile
from corrections import assess, SPEC


def map_sample(who):
    return {"reader": who, "sha256": "m", "seams": {
        s: {"33": "L"*60, "34": "N"*60, "01": "L"*60}
        for s in ("AB", "BC", "CD", "DE")}}


class MapTest(unittest.TestCase):
    def setUp(self):
        self.a, self.b = map_sample("A"), map_sample("B")

    def scan(self, baseline=None):
        return survey(self.a, self.b, "m", baseline or {})

    def test_coverage(self):
        rows = self.scan()
        self.assertEqual(240, len({(r["seam"], r["row"]) for r in rows}))
        self.assertEqual(720, sum(r["matched"] for r in rows))
        self.assertTrue(all(r["status"] == "PROVISIONAL_ADJACENCY" for r in rows))

    def test_two_directions(self):
        for triple, expected in [("LNL", "PROVISIONAL_ADJACENCY"), ("LLL", "ALIAS"),
                                 ("LLl", "OPEN_PAIR"), ("MNS", "COAST"),
                                 ("NNN", "OUTSIDE"), ("LNN", "NO_PAIR")]:
            self.assertEqual(expected, classify("AB", 19, triple))

    def test_reader_and_hash(self):
        for key in ("reader", "sha256", "extra"):
            self.b = map_sample("B")
            self.b[key] = "A"
            with self.assertRaises(ValueError):
                self.scan()

    def test_missing_seam(self):
        del self.b["seams"]["DE"]
        with self.assertRaises(ValueError):
            self.scan()

    def test_columns(self):
        for v in ("L"*59, "L"*61, [], "0"*60):
            self.a["seams"]["CD"]["01"] = v
            with self.assertRaises(ValueError):
                self.scan()

    def test_identical_unknown_is_held(self):
        for x in self.a, self.b:
            x["seams"]["AB"]["34"] = "?X" + "N"*58
        self.assertEqual(["UNREADABLE", "NUMBER"], [r["status"] for r in self.scan()[:2]])

    def test_conflict_never_fills_from_pattern(self):
        self.b["seams"]["AB"]["34"] = "L" + "N"*59
        result = self.scan()[0]
        self.assertEqual("DISAGREE", result["status"])
        self.assertEqual(2, result["matched"])

    def test_prior_conflict(self):
        self.assertEqual("R1_MISMATCH", self.scan({"A0134": "L"})[0]["status"])


class ScheduleTest(unittest.TestCase):
    def test_inverted_order(self):
        self.assertEqual([111, 3], date("3/111", "OA"))
        self.assertEqual([111, 3], date("111/3", "GT"))
        self.assertNotEqual(date("1/2", "OA"), date("1/2", "GT"))

    def test_range(self):
        for x in ["112/1", "1/4", "0/1", "1/01", "?", True, "D"]:
            with self.assertRaises(ValueError):
                date(x, "GT")
        with self.assertRaises(ValueError):
            date("1/1", "maybe")

    def test_return_requires_withdrawal(self):
        self.assertRaises(ValueError, timeline, "subject", [("return", [2, 3], "A")])
        self.assertRaises(ValueError, timeline, "subject", [
            ("arrive", [1, 1], "A"), ("arrive", [2, 3], "B")])

    def test_order(self):
        with self.assertRaises(ValueError):
            timeline("subject", [("arrive", [10, 1], "A"), ("withdraw", [9, 1], "B")])

    def test_lifetime(self):
        trace = timeline("subject", [("arrive", [1, 1], "A"), ("withdraw", [2, 1], "B"),
                                     ("return", [3, 1], "C"), ("withdraw", [4, 1], "D")])
        self.assertEqual([True, False, True, False], trace["active"])

    def test_marker_occurrences(self):
        inv = ["WD@3/2", "WD@3/2", "RTN@6/1"]
        self.assertEqual({"WD": 2, "RTN": 1}, markers(inv, inv)["agreed"])

    def test_no_marker_reordering(self):
        reversed_rows = ["WD@5/1", "RTN@3/1"]
        self.assertRaises(ValueError, markers, reversed_rows, reversed_rows)

    def test_inventory_one_missing_does_not_shift(self):
        inv = ["WD@3/2", "WD@3/2", "RTN@6/1"]
        rec = markers(inv, inv[1:])
        self.assertEqual({"WD": 1, "RTN": 1}, rec["agreed"])
        self.assertFalse(rec["exact"])

    def test_invalid_marker(self):
        for inv in [[], ["RTN@2/4"], ["WD@0/1"], ["?" for _ in range(129)], ["WO@1/2"]]:
            self.assertRaises(ValueError, markers, inv, inv)

    def test_unreadable_is_not_absence(self):
        self.assertFalse(markers(["?"], ["?"])["exact"])
        self.assertEqual(None, reconcile("?", "?"))
        self.assertEqual(None, reconcile("1/2", "2/1"))
        self.assertEqual("NONE", reconcile("NONE", "NONE"))


class CorrectionTest(unittest.TestCase):
    def setUp(self):
        self.key = "052"
        self.a = ["12.34", "12.35"]
        self.b = self.a.copy()

    def test_unique_targets(self):
        self.assertEqual(10, len(SPEC))
        self.assertFalse(set(SPEC).intersection({"071", "074", "075"}))

    def test_candidate(self):
        self.assertEqual("CANDIDATE", assess(self.key, self.a, self.b))

    def test_noop(self):
        self.a[0] = self.a[1]
        self.assertEqual("ALREADY_MATCHES", assess(self.key, self.a, self.a))

    def test_disagreement(self):
        self.b[0] = "11.1"
        self.assertEqual("DISAGREE", assess(self.key, self.a, self.b))

    def test_unknown(self):
        self.b[0] = "?"
        self.assertEqual("UNREADABLE", assess(self.key, self.a, self.b))

    def test_field_type(self):
        for value in [[], ["xyz", "11.1"], ["12.1", True], ["1", "2"]]:
            self.assertRaises(ValueError, assess, self.key, self.a, value)
