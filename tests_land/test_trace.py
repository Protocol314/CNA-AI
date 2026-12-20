"""BF public controls for the difference between references and execution."""
import unittest
from harness import land_trace as trace


class Trace(unittest.TestCase):
    def test_ranges_only_match_printed_labels_at_the_stated_depth(self):
        names = {"5.0","5.1","5.11","5.12","5.14","5.2","6.11"}
        self.assertEqual(trace.match("5.11-14",names),{"5.11","5.12","5.14"})
        self.assertEqual(trace.match("5.1",names),{"5.1"})
        self.assertEqual(trace.match("5.13",names),set())
        self.assertEqual(trace.match("5",names),{"5.0"})
        for k in ("5.1-11","5.14-11","5.11-6.22","5*","05.1","5.1.1"):
            with self.subTest(label=k), self.assertRaises(ValueError):
                trace.match(k,names)

    def test_bound_test_must_call_declared_module(self):
        step = "AD"
        subjects = {"1.0","2.0"}
        methods = {"tests_land.test_unit.A.test_go":["land.sample.move"]}
        rec = trace.link(step,"sample","go","1",methods,subjects)
        self.assertEqual(rec["ids"],["LAND-1.0"])
        self.assertEqual(rec["strict"],"UNRESOLVED")
        for attr in (("other","go"),("sample","missing")):
            with self.assertRaises(ValueError):
                trace.link(step,*attr,"1",methods,subjects)
        more = methods | {"tests_land.test_extra.B.test_go":["land.sample.move"]}
        with self.assertRaises(ValueError):
            trace.link(step,"sample","go","1",more,subjects)

    def test_pinned_evidence_and_scope(self):
        book = trace.reports()
        self.assertEqual(len(book),28)
        self.assertEqual(set(book),set(trace.INDEX))
        self.assertEqual(sum(len(row["added_tests"]) for row in book.values()),513)
        self.assertTrue(all(r["strict"] == "BLOCKED" for r in book.values()))
