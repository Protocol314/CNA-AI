"""BG. Fail closed on stale evidence, false promotion and selective counts."""
from copy import deepcopy
import json
import unittest

from harness import land_gate as gate
from land.kernel import digest


class Inputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blobs = gate.inputs()
        cls.report = gate.evaluate(cls.blobs)

    def test_formal_release_denied_with_bounded_checks(self):
        d = self.report
        self.assertEqual(d["fixture"],"PASS")
        self.assertEqual(d["p2"],"PARTIAL")
        self.assertEqual(d["completion"],"BLOCKED")
        self.assertEqual((d["strict"],d["competitive"]),("BLOCKED","BLOCKED"))
        self.assertFalse(d["p3_started"] or d["p4_started"])
        self.assertEqual((d["verified_rules"],d["official_runs"]),(0,0))
        self.assertEqual(d["open_holds"],[f"H0{i}" for i in range(1,7)])
        self.assertEqual(set(d["validation"]),{f"V{i:02}" for i in range(1,13)})
        self.assertEqual(d["validation"]["V08"],"NOT_RUN")

    def test_isolated_policy_is_cumulative(self):
        d = self.report
        self.assertEqual((d["stages"],d["prior_tests"]),(29,576))
        self.assertEqual(d["classification"]["COMPONENT"],24)
        self.assertEqual(sum(d["classification"].values()),31)
        self.assertEqual((d["ports"],d["idle"]),(32,13))
        self.assertEqual(d["excluded"],[32,47,58])

    def test_variants_are_not_missing_land_links(self):
        d = self.report
        self.assertEqual(d["land"],dict(DEV_REFERENCE=406,STRUCTURE_ONLY=20,NO_DIRECT_LINK=495))
        self.assertEqual(d["variant_only"],61)
        self.assertEqual(d["land_count"],921)
        self.assertEqual(sum(d["land"].values())+d["variant_only"],982)

    def test_rewriting_history_is_detected_even_after_recount(self):
        docs = self.blobs.copy()
        for key in ("AD","AZ","BA","BC","BF","holds","r13"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                gate.evaluate(docs | {key:docs[key]+b" "})

    def test_registry_is_exact(self):
        for key in self.blobs:
            forged = self.blobs.copy()
            del forged[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                gate.evaluate(forged)
        with self.assertRaises(ValueError):
            gate.evaluate(self.blobs | {"APPROVAL":b"true"})

    def test_promotion_and_population_rewrite_with_modified_parent(self):
        for step,changes in (("BF",dict(strict="PASS")),("BA",dict(passing=True)),
                             ("BB",dict(scope="FULL-STRICT")),("BF",dict(previous=None))):
            obj = json.loads(self.blobs[step]) | changes
            with self.assertRaises(ValueError):
                gate.evaluate(self.blobs | {step:json.dumps(obj).encode()})

    def test_failed_and_partial_samples_remain_in_the_denominator(self):
        d = self.report
        self.assertEqual(d["sample_status"]["BLOCKED"],1)
        self.assertEqual(d["sample_status"]["RUNNING"],2)
        self.assertEqual(sum(d["sample_status"].values()),36)
        self.assertEqual(d["unscored_short"],11)
        self.assertEqual(d["clocks"],dict(normal=1,automatic=2,short=11))
        self.assertEqual(d["cases"],146)

    def test_cannot_edit_a_returned_decision_in_place(self):
        first = gate.evaluate(self.blobs)
        first["land"]["DEV_REFERENCE"] = 921
        first["open_holds"].clear()
        first["strict"] = "PASS"
        self.assertEqual(gate.evaluate(self.blobs),self.report)

    def test_checked_summary_does_not_elevate_unverified_claims(self):
        for title in ("p2","strict"):
            self.assertEqual(gate.exit_code(self.report,title),3)
        self.assertEqual(gate.exit_code(self.report,"fixture"),0)
        for request in ("",True,None,"FULL","P3"):
            with self.assertRaises(ValueError):
                gate.exit_code(self.report,request)

    def test_summary_is_not_a_certificate(self):
        for claim in (dict(strict="PASS"),dict(completion="PASS"),dict(fixture="FAIL"),
                      dict(competitive="PASS"),dict(p2="PASS"),dict(official_runs=1)):
            with self.assertRaises(ValueError):
                gate.exit_code(self.report | claim,"strict")

    def test_altered_local_evidence_is_refused(self):
        for wrong in (dict(anchor="0"*64),dict(windows=dict(union_edges=67)),
                      dict(report=self.report | {"fixture":"FAIL"})):
            fake = dict(report=self.report,anchor="1"*64,windows={}) | wrong
            with self.assertRaisesRegex(ValueError,"BG_LOCAL_PIN"):
                gate.sealed(fake)


class Trace(unittest.TestCase):
    def test_prior_graph_uses_utf8_and_array_encoding(self):
        from harness.land_windows import legacy_digest
        self.assertEqual(legacy_digest({"text":"가","v":(1,2)}),
                         "3ca9cb3578091f7a5033f066e9cade68b7d9c543b1a4f806b9e46c2c3fc3f9f3")

    def test_bad_path_cut_and_repeated_turn(self):
        from harness.land_windows import partition
        for labels in ([[1,0,"bad"]],[[1,3,"bad"]],[[2,1,"bad"]],[[1,1,"a"],[1,1,"b"]],
                       [[1,True,"a"]],[[1,1,True]]):
            with self.assertRaises(ValueError):
                partition(["a","b"],labels,[])

    def test_exact_tail_required(self):
        from harness.land_windows import partition
        key = digest(["a"])
        self.assertEqual(partition(["a","b"],[[1,1,key]],["b"]),
                         [(1,["a"],key),(2,["b"],None)])
        for extra in ([],["a"],["b","c"]):
            with self.assertRaises(ValueError):
                partition(["a","b"],[[1,1,key]],extra)

    def test_inconsistent_coverage_counts(self):
        raw = json.loads(gate.inputs()["BF"])["local"]
        for row in (dict(commands=0),dict(status={"TERMINAL":36}),dict(rejected=True),
                    dict(sections={}),dict(boundaries=0)):
            with self.assertRaises(ValueError):
                gate.coverage(raw | row)

    def test_no_held_boundary_erased_by_section_totals(self):
        raw = json.loads(gate.inputs()["BF"])["local"]
        alt = deepcopy(raw)
        alt["sections"]["32"] = {"DEV_REFERENCE":61}
        with self.assertRaises(ValueError):
            gate.coverage(alt)

    def test_extra_abstract_section_blocks_summary(self):
        raw = json.loads(gate.inputs()["BF"])["local"]
        raw["sections"]["47"] = {"NO_DIRECT_LINK":2}
        with self.assertRaises(ValueError):
            gate.coverage(raw)
