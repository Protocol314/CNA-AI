import copy
import unittest

from inputs import IntegrityError, PRIVATE, pinned
from timeline import Moment
from staging import build, as_of, compare_package, proposed_events, review_corrections


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = build()

    def test_sources_and_status(self):
        s = self.package
        self.assertEqual(s["profile"], "PRIVATE-STAGING")
        self.assertEqual(len(s["observations"]), 22)
        self.assertEqual(len(s["sources"]), 5)
        self.assertEqual({r["review"] for r in s["observations"]}, {"AGREED"})
        for row in s["observations"]:
            self.assertRegex(row["page_gray72_sha256"], r"^[0-9a-f]{64}$")
            self.assertEqual(row["sha256"], s["sources"][row["source_id"]])
        self.assertEqual(len(s["candidates"]), 3)
        self.assertFalse(any(r["applied"] for r in s["candidates"]))
        self.assertEqual(sum(len(r["base_values"]) for r in s["candidates"]), 4)
        self.assertEqual(s["strict"], "BLOCKED")
        with self.assertRaises(IntegrityError):
            pinned(PRIVATE/"A"/"reading.json", "f"*64)

    def test_seam_status(self):
        s = self.package["geometry"]
        self.assertEqual(len(s["edges"]), 1)
        self.assertEqual(len(s["candidates"]), 1)
        self.assertFalse(s["aliases"])
        self.assertEqual(len(s["blocked"]), 3)
        self.assertFalse(set(s["blocked"]) & set(s["positions"]))
        self.assertTrue(set(s["candidates"]) <= set(s["blocked"]))

    def test_reference_only(self):
        s = self.package
        events = s["events"]
        moment = next(e["at"] for e in events if e["unit"] == "CW1" and e["kind"] == "arrive")
        gt, os = moment["gt"], moment["os"]
        before = as_of(s, Moment(gt, os, 0))
        after = as_of(s, Moment(gt, os, 999999))
        self.assertNotIn("CW1", before.active)
        self.assertEqual(after.member["CW2"], "CW1")
        self.assertEqual(after.assign["CW2"], "CW1")
        self.assertFalse(after.attach)
        rename = next(e for e in events if e["kind"] == "rename")
        changed = as_of(s, Moment(**rename["at"]))
        self.assertEqual(changed.labels[rename["unit"]], rename["target"])
        self.assertNotIn(rename["unit"], as_of(s, Moment(111, 3, 999999)).active)

    def test_changed_leaves_rejected(self):
        for field in ("observations", "events", "candidates"):
            clone = copy.deepcopy(self.package)
            clone[field].pop()
            with self.subTest(field=field), self.assertRaises(IntegrityError):
                compare_package(clone, self.package)
        clone = copy.deepcopy(self.package)
        clone["strict"] = "PASS"
        with self.assertRaises(IntegrityError):
            compare_package(clone, self.package)

    def test_undefined_conventions_fail(self):
        values = {r["id"]: tuple(r["value"]) for r in self.package["observations"]}
        for change in ({"DATELEGEND": ("GT", "OS")}, {"INDENT": ("ROOT", "ROOT")},
                       {"START": ("3/111",)}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                proposed_events({**values, **change})

    def test_real_precondition_guard(self):
        from inputs import evidence
        pins, routes = evidence()
        values = {r["id"]: tuple(r["value"]) for r in self.package["observations"]}
        with self.assertRaises(ValueError):
            review_corrections({**values, "BASE71": ("different",)}, pins, routes)
        routes["SEP-075-1"]["applied"] = "YES"
        with self.assertRaises(ValueError):
            review_corrections(values, pins, routes)

    def test_query_checks_complete_package(self):
        for field, value in (("events", self.package["events"][:-1]), ("holds", {}),
                             ("game_ready", True), ("profile", "FULL-STRICT")):
            with self.subTest(field=field), self.assertRaises(IntegrityError):
                as_of({**self.package, field: value}, Moment(1, 1, 0))

    def test_projection_keeps_evidence_separate_from_approval(self):
        s = self.package
        self.assertEqual(set(s["projection"]), {e["id"] for e in s["events"]})
        ids = {r["id"] for r in s["observations"]}
        for e in s["events"]:
            p = s["projection"][e["id"]]
            self.assertTrue(set(p["inputs"]) <= ids)
            self.assertIn(e["ref"], p["inputs"])
            self.assertEqual(s["holds"][p["hold"]], "UNRESOLVED")
            if e["kind"] == "assign":
                self.assertEqual(p["status"], "INFERRED_CANDIDATE")
                self.assertTrue({"CW1", "CW2", "INDENT"} <= set(p["inputs"]))

    def test_initial_pair_is_one_observation_at_two_distinct_parents(self):
        from staging import initial_at
        before = initial_at(self.package, Moment(1, 1, 0))
        self.assertFalse(before.active)
        state = initial_at(self.package, Moment(1, 1, 999999))
        self.assertEqual(len(state.active), 3)
        self.assertEqual(set(state.assign), set(state.attach))
        self.assertEqual(len(state.assign), 1)
        self.assertNotEqual(state.assign, state.attach)
        self.assertFalse(state.member)
        self.assertIsNone(initial_at(self.package, Moment(1, 2, 0)))

    def test_relationship_cannot_be_joined_by_similarity(self):
        from staging import initial_events
        values = {r["id"]: tuple(r["value"]) for r in self.package["observations"]}
        for idx in (0, 1, 2, 3, 4):
            altered = list(values["RELNOTE"])
            altered[idx] = "OTHER"
            with self.subTest(idx=idx), self.assertRaises(ValueError):
                initial_events({**values, "RELNOTE": tuple(altered)})
