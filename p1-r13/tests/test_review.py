from collections import Counter
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE),str(BASE.parent/"p1-r10")]
import custody as store
import intake as stage
if stage.BASE != BASE:
    raise ImportError('R13 gate missing')


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = stage.build()
        cls.rows = store.unique(cls.doc["register"])
        cls.data = store.archive(12,stage.PARENT)

    def test_fingerprint(self):
        self.assertEqual(store.digest(self.doc),stage.CONTENT)
        self.assertEqual(store.digest(store.archive(stage.NUM-1,stage.PARENT)["register"]),
                         self.doc["previous_register"])

    def test_rights(self):
        for key in ("new_approvals","new_applied","strict_approvals","rules_applied",
                    "engine_input","game_ready"):
            self.assertFalse(self.doc[key])
        self.assertEqual(len(self.doc["holds"]),6)
        self.assertEqual(set(self.doc["holds"].values()),{"UNRESOLVED"})
        self.assertEqual(self.doc["distribution"],"EXCLUDED")

    def test_registry(self):
        self.assertEqual(len(self.rows),152)
        self.assertEqual(sum(r["applied"] for r in self.rows.values()),22)
        self.assertTrue(all(r["strict"]=="UNRESOLVED" and r["status"]!="PENDING"
                            for r in self.rows.values()))
        self.assertEqual(Counter(r["priority"] for r in self.rows.values()
                                 if r["priority"] and not r["applied"]),{1:32,2:64,3:15})

    def test_frozen(self):
        with TemporaryDirectory(dir=stage.LOCAL) as path, patch.object(stage,"DEST",Path(path)/"run"):
            _,anchor = store.encode(stage,self.doc)
            with self.assertRaisesRegex(ValueError,"ANCHOR"):
                store.seal(stage,self.doc,"0"*64)
            store.seal(stage,self.doc,anchor)
            with self.assertRaises(FileExistsError):
                store.seal(stage,self.doc,anchor)
            (stage.DEST/"extra").write_bytes(b"!")
            with self.assertRaisesRegex(ValueError,"MEMBERS"):
                store.compare(stage,store.encode(stage,self.doc)[0])

    def test_changed_input(self):
        with self.assertRaisesRegex(ValueError,"CONTENT"):
            store.encode(stage,{**self.doc,"engine_input":True})

    def test_scope(self):
        s = self.doc["summary"]
        self.assertEqual(s["p1_fixture_gate"], "PASS")
        self.assertEqual(s["p1_source_data"], "PARTIAL")
        self.assertEqual(s["p2"], "NOT_STARTED")
        self.assertEqual(s["full_adjudicated"], "BLOCKED")
        self.assertEqual(s["seat_isolation"], "UNRESTRICTED")
        self.assertEqual(s["holds_released"],0)

    def test_untrusted_full_engine(self):
        with self.assertRaisesRegex(ValueError,"BOUNDARY"):
            stage.boundary(dict(self.data,engine_input=True))

    def test_missing_hold(self):
        with self.assertRaisesRegex(ValueError,"BOUNDARY"):
            stage.boundary(dict(self.data,holds={}))

    def test_checkpoint_mismatch(self):
        with self.assertRaisesRegex(ValueError,"REPLAY"):
            stage.synthetic_result(dict(self.doc["synthetic"],engine_resume_hash="0"*64))

    def test_source_prefixes(self):
        evidence = self.doc["independent"]
        self.assertEqual((evidence["schedule_events"],evidence["opening_events"]),(7,5))
        for key in ("prefix_hash","opening_prefix_hash","history_hash","opening_state_hash"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,"STAGING"):
                stage.compare_staging(self.doc["staging"],dict(evidence,**{key:"0"*64}),
                                      self.doc["prefixes"])

    def test_all_six(self):
        holds = store.unique(self.doc["findings"])
        self.assertEqual(set(holds),set(self.data["holds"]))
        for r in holds.values():
            self.assertEqual(r["strict"],"UNRESOLVED")
            self.assertTrue(r["remaining"] and r["decision_ids"] and r["pages"])
            self.assertFalse(r["released"])

    def test_seam_cannot_grant_access(self):
        for flag in ("placement","movement","merge","create_cell"):
            with self.subTest(flag=flag), self.assertRaisesRegex(ValueError,"ACCESS"):
                r = self.data["seams"]
                stage.map_evidence([dict(r[0],**{flag:True})]+r[1:],self.data["fields"])

    def test_undirected(self):
        field = self.data["internal_edge"]
        with self.assertRaisesRegex(ValueError,"EDGE"):
            stage.map_evidence(self.data["seams"],self.data["fields"]+[field])
        with self.assertRaisesRegex(ValueError,"EDGE"):
            stage.map_evidence(self.data["seams"],[dict(field,propagate=True)])

    def test_controls_for_actual_withdrawal(self):
        e = self.data["events"]
        altered = [dict(r,requires_actual_withdrawal=False) if r["kind"]=="return" else r for r in e]
        with self.assertRaisesRegex(ValueError,"RETURN"):
            stage.identities(dict(self.data,events=altered))

    def test_no_inferred_end(self):
        rows = self.data["exceptions"]
        with self.assertRaisesRegex(ValueError,"ASSIGNMENT"):
            stage.assignments([dict(rows[0],until=[12,2]),rows[1]],self.rows)
        with self.assertRaisesRegex(ValueError,"ASSIGNMENT"):
            stage.assignments([dict(rows[0],parent=rows[0]["subject"]),rows[1]],self.rows)

    def test_transition_window(self):
        probes = self.doc["prefixes"]["marker_checks"]
        self.assertEqual([r["marker"] for r in probes],
                         ["ORIGINAL","RENAMED","RENAMED","RENAMED","RENAMED","REMOVED"])
        self.assertTrue(all(r["relationship_limit"]=="UNRESOLVED" for r in probes))

    def test_missing_score_is_not_zero(self):
        self.assertEqual([stage.score_class(x) for x in (None,0,-1,1)],
                         ["MISSING","ZERO","NEGATIVE","POSITIVE"])
        for bad in (False,"0",0.0):
            with self.assertRaisesRegex(ValueError,"SCORE_TYPE"):
                stage.score_class(bad)

    def test_same_scan_counts_once(self):
        pages = stage.catalog()
        self.assertEqual(stage.duplicates(pages)["distinct_images"],196)
        pages["scenarios:13"]["one_image_raw_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError,"DUPLICATE_SCAN"):
            stage.duplicates(pages)

    def test_ruling_populations(self):
        meta = stage.corrections(self.data)
        self.assertEqual([meta[k] for k in ("applied_links","unapproved","other")],[22,111,19])
        self.assertEqual(meta["unreviewed"],0)
        self.assertEqual(meta["last_round"],36)
        self.assertEqual(meta["unapproved_by_priority"],{"1":32,"2":64,"3":15})

    def test_no_candidate_promotion(self):
        rows = self.data["proposals"]
        with self.assertRaisesRegex(ValueError,"PROPOSAL"):
            stage.corrections(dict(self.data,proposals=rows[1:]+[dict(rows[0],approved=True)]))

    def test_review_cannot_satisfy_dependency(self):
        data = self.data["rulings"]
        with self.assertRaisesRegex(ValueError,"DEPENDENCY"):
            stage.dependencies([dict(r,dependencies=[]) for r in data],self.rows)

    def test_unverified_exception(self):
        for status in ("SUPPORTED","APPLIED_PRIVATE"):
            with self.subTest(status=status), self.assertRaisesRegex(ValueError,"QUALIFICATION"):
                stage.qualification({**self.rows,"SEP-032-1":{"status":status}})

    def test_full_inventory(self):
        self.assertEqual(len(store.unique(self.doc["inventory"])),21)
        self.assertEqual(len(store.unique(self.doc["decisions"])),20)
        self.assertTrue(all(r["strict"]=="BLOCKED" for r in self.doc["inventory"]))
        self.assertEqual(len(self.doc["sources"]),10)
        self.assertEqual(len(stage.references(self.doc)),216)
