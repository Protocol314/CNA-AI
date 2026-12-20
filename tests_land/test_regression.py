"""BF legacy runner rejects incomplete, stale and imprecise totals."""
import unittest
from harness import land_regression as audit


class Legacy(unittest.TestCase):
    log = ("test_a (test_one.Sample.test_a) ... ok\n"
           "test_b (test_one.Sample.test_b) ... ok\n"
           "----------------------------------------------------------------------\n"
           "Ran 2 tests in 0.004s\n\nOK\n")
    ids = ["test_one.Sample.test_a","test_one.Sample.test_b"]

    def test_require_exact_methods_and_success(self):
        self.assertEqual(audit.report(self.log,self.ids),self.ids)
        for log in (self.log.replace("test_a","test_b"),self.log.replace("ok","skipped"),
                    self.log.replace("2 tests","3 tests"),self.log.replace("OK","OK (skipped=1)"),
                    self.log+"FAILED",self.log.replace("Sample","Unknown")):
            with self.subTest(log=log), self.assertRaises(ValueError):
                audit.report(log,self.ids)

    def test_legacy_inventory_includes_middle_steps(self):
        jobs = audit.suites()
        land = [x for x in jobs if x.startswith("p2-")]
        self.assertEqual(len(land),29)
        self.assertEqual(sum(len(audit.methods(k)) for k in land),1277)
        self.assertEqual(sum(len(audit.methods("p2-"+k)) for k in "fghijklmnopqr"),585)
        self.assertEqual(len(jobs)-len(land),15)
        with self.assertRaises(ValueError):
            audit.methods("../anything")
