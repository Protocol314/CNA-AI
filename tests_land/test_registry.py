"""BF. Exercise the evidence joins with invented cases and public method names."""
import unittest

from harness import land_registry as registry


class Differences(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(registry.difference("D", "attack", ["test_one"], ["test_one"]), [])

    def test_second_review_preserves_original_evidence(self):
        for group, method in (("escape", "test_impossible_history_is_rejected"),
                              ("calendar", "test_escape_snapshot_isolation")):
            original = ["test_two"]
            result = registry.difference("O", group, original, [method, *original])
            self.assertEqual(result, [["REVIEW_ADDED", None, method]])
            self.assertEqual(original, ["test_two"])

    def test_two_historical_spellings_are_retained(self):
        for group, old, current in (
            ("arrival", "test_loss_removes_mover_xithout_resurrection",
             "test_loss_removes_mover_without_resurrection"),
            ("authority", "test_single_xriter", "test_single_writer"),
        ):
            self.assertEqual(registry.difference("X", group, [old], [current]),
                             [["SPELLING", old, current]])

    def test_no_fuzzy_corrections(self):
        for step, group, a, b in (
            ("O", "authority", ["test_single_xriter"], ["test_single_writer"]),
            ("X", "arrival", ["test_single_xriter"], ["test_single_writer"]),
            ("X", "authority", ["test_single_xriter"], ["test_single_writer", "test_new"]),
            ("O", "escape", ["test_a"], ["test_other", "test_a"]),
            ("Y", "source", ["test_a", "test_b"], ["test_b", "test_a"]),
        ):
            with self.subTest(step=step, group=group), self.assertRaises(ValueError):
                registry.difference(step, group, a, b)


def make_group():
    refs = {"demo": {"source_row": "sealed"}}
    private = dict(id="motion", module="motion.py", status="DEV_PARTIAL", strict="BLOCKED",
                   rule_ids=["demo"], source_rows={"demo": "sealed"}, test_ids=["test_walk"])
    public = dict(group="motion", module="motion.py", status="DEV_PARTIAL", strict="BLOCKED",
                  refs="1", cases="demo", tests="test_walk")
    return refs, private, public


class Joins(unittest.TestCase):
    def test_count_only_report_b(self):
        refs, group, _ = make_group()
        public = dict(group="motion", module="motion", scope="DEV_PARTIAL",
                      strict="BLOCKED", refs="1")
        self.assertEqual(registry._bindings("B", group, public, refs), (["test_walk"], []))

    def test_exact_report(self):
        refs, group, public = make_group()
        self.assertEqual(registry._bindings("D", group, public, refs), (["test_walk"], []))

    def test_wrong_count_or_schema_or_scope(self):
        refs, group, public = make_group()
        for changes in (dict(refs="2"), dict(module="wrong.py"), dict(cases="extra"),
                        dict(tests="test_invented"), dict(strict="VERIFIED"), dict(group="bad")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                registry._bindings("D", group, public | changes, refs)

    def test_missing_reference_or_forged_locator(self):
        refs, group, public = make_group()
        for changes in (dict(rule_ids=["unknown"]), dict(source_rows={"demo":"tampered"}),
                        dict(rule_ids=["demo","demo"]), dict(source_rows={"demo":"sealed","x":"a"}),
                        dict(test_ids=[]), dict(status="VERIFIED")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                registry._bindings("D", group | changes, public, refs)

    def test_legacy_hash_keeps_utf8(self):
        from hashlib import sha256
        expected = sha256('{"a":1,"b":"판독"}'.encode("utf-8")).hexdigest()
        self.assertEqual(registry._legacy({"b":"판독", "a":1}), expected)
        self.assertNotEqual(registry.digest({"a":1, "b":"판독"}), expected)

    def test_old_review_delta_is_not_a_live_exception(self):
        refs, group, public = make_group()
        group["id"] = public["group"] = "escape"
        public["tests"] = "test_impossible_history_is_rejected test_walk"
        with self.assertRaises(ValueError):
            registry._bindings("O", group, public, refs)

    def test_group_evidence_keeps_unassigned_tests_separate(self):
        from collections import Counter
        from hashlib import sha256
        refs, group, public = make_group()
        refs["demo"]["groups"] = []
        group["module"] = public["module"] = "land_registry.py"
        group["links"] = []
        base = registry.ROOT / "harness"
        build = {group["module"]:sha256((base / group["module"]).read_bytes()).hexdigest()}
        tests = {"test_walk": dict(test_id="test_map.Moves.test_walk", coverage_groups=["motion"]),
                 "test_wait": dict(test_id="test_map.Moves.test_wait", coverage_groups=[])}
        totals = Counter()
        n = registry._join("D", base, build, [group], [public], tests, {}, refs, totals)
        self.assertEqual((n, totals["tests"], totals["group_tests"]), (1, 2, 1))
        self.assertEqual(refs["demo"]["groups"][0]["tests"], ["test_map.Moves.test_walk"])
        tests["test_wait"]["coverage_groups"].append("motion")
        with self.assertRaises(ValueError):
            registry._join("D", base, build, [group], [public], tests, {}, refs, Counter())
        self.assertEqual(len(refs["demo"]["groups"]), 1)

    def test_graph_relation_both_ways(self):
        node = dict(id="demo", refs=["demo"], rule_ids=["LAND-5.2", "LAND-demo"],
                    strict="BLOCKED", effects="UNIMPLEMENTED")
        rules = {"LAND-5.2": {"nodes":["demo"]}, "LAND-demo":{"nodes":["demo"]},
                 "unused":{"nodes":[]}}
        self.assertEqual(registry._graph([node], rules)["unused"], [])
        for nodes in ([node, node], [node | dict(refs=[])], [node | dict(effects="VERIFIED")],
                      [node | dict(rule_ids=["LAND-5.2", "LAND-demo", "rogue"])]):
            with self.assertRaises(ValueError):
                registry._graph(nodes, rules)
        rules["unused"]["nodes"].append("demo")
        with self.assertRaises(ValueError):
            registry._graph([node], rules)

    def test_module_outside_root_or_wrong_hash(self):
        with self.assertRaises(ValueError):
            registry._read(registry.ROOT.parent / "outside.py")
        with self.assertRaises(ValueError):
            registry._read(registry.ROOT / "harness/land_registry.py", "0"*64)

    def test_public_receipt_needs_matching_method_and_pass(self):
        base = registry.ROOT / "archive/p2/p2-a"
        _, _, tests = registry._public("A", *registry._reports()["A"])
        receipt = tests[0]
        for patch in (dict(status="NOT_RUN"), dict(fixture_hash=""),
                      dict(test_id="test_independent.IndependentTests.test_nonexistent")):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                registry._methods([receipt | patch], base)
        with self.assertRaises(ValueError):
            registry._methods([receipt, receipt], base)

    def test_public_checksums_and_test_sources_without_private_inputs(self):
        reports = registry._reports()
        ids = set()
        visible = {"A":{"test_independent"},
                   "B":{"test_independent","test_initiative","test_points","test_terrain"},
                   "C":{"test_duty","test_wear"},"D":{"test_allocation","test_costs","test_fall"},
                   "E":{"test_clash"},"F":{"test_renew"},"I":{"test_allocate_i"},"N":{"test_assign_n"}}
        published = 0
        for step in registry.STAGES:
            report, coverage, tests = registry._public(step, *reports[step])
            self.assertTrue(coverage)
            self.assertEqual(report["strict"], "BLOCKED")
            subset = [t for t in tests if t["test_id"].split(".")[0] in visible.get(step,set())]
            actual = registry._methods(subset, registry.ROOT / "archive/p2" / ("p2-"+step.lower()))
            published += len(actual)
            if step != "A":
                ids.update((step, t["test_id"]) for t in tests)
        self.assertEqual(len(ids), 1240)
        self.assertEqual(published, 170)
