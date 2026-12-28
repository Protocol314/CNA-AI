"""Synthetic ratings and fixed SHA-256 vectors for initiative."""
from copy import deepcopy
from collections import Counter
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import initiative
finally:
    sys.path.pop(0)


def fixture():
    return dict(cw=[[1, 74, 20], [75, 111, 44]],
                ax=dict(leader=51, german=32, other=20), faces=6)


FLAGS = dict(leader=False, german=False)


class Initiative(unittest.TestCase):
    def checked(self, seed, index, gt, **flags):
        rules = fixture()
        before = deepcopy(rules)
        winner, end, record = initiative.roll(seed, index, gt, rules, **flags)
        self.assertEqual((record["winner"], record["start"], record["end"]),
                         (winner, index, end))
        self.assertEqual(before, rules)
        restored = json.loads(json.dumps(record))
        with patch.object(initiative, "roll", side_effect=AssertionError):
            self.assertIsNone(initiative.check_roll(restored, seed, index, gt, rules, **flags))
        self.assertEqual(record, restored)
        return record

    def test_tie_and_resume(self):
        first = self.checked(0, 0, 1, **FLAGS)
        self.assertEqual(first, dict(
            stream="CNA-AI/initiative/sha256-byte/v1", gt=1, start=0, end=3,
            preset="", winner="TIE", faces=6,
            draws=[dict(side="AX", index=0, raw=175, accepted=True),
                   dict(side="CW", index=1, raw=252, accepted=False),
                   dict(side="CW", index=2, raw=169, accepted=True)],
            scores={side: dict(rating=20, die=2, total=22) for side in ("AX", "CW")}))
        second = self.checked(0, first["end"], 1, **FLAGS)
        self.assertEqual([d["raw"] for d in second["draws"]], [71, 70])
        self.assertEqual((second["winner"], second["end"]), ("AX", 5))

    def test_rejection_before_ax_and_die_limits(self):
        record = self.checked(17, 0, 74, **FLAGS)
        self.assertEqual([d["raw"] for d in record["draws"]], [255, 146, 245])
        self.assertEqual([d["side"] for d in record["draws"]], ["AX", "AX", "CW"])
        self.assertEqual(record["scores"]["CW"]["die"], 6)
        self.assertEqual(self.checked(22, 0, 1, **FLAGS)["scores"]["AX"]["die"], 1)

    def test_conditions_and_date_boundaries(self):
        for leader, german, expected in ((True, True, 51), (True, False, 51),
                                         (False, True, 32), (False, False, 20)):
            for gt, cw in ((1, 20), (74, 20), (75, 44), (111, 44)):
                with self.subTest(gt=gt, leader=leader, german=german):
                    r = self.checked(2**63-1, 100, gt, leader=leader, german=german)
                    self.assertEqual(r["scores"]["AX"]["rating"], expected)
                    self.assertEqual(r["scores"]["CW"]["rating"], cw)
        self.assertEqual(self.checked(0, 0, 75, **FLAGS)["winner"], "CW")

    def test_preset(self):
        for preset in ("CW", "AX"):
            with patch.object(initiative, "sha256", side_effect=AssertionError):
                r = self.checked(0, 0, 1, preset=preset, **FLAGS)
            self.assertEqual((r["winner"], r["end"], r["scores"], r["draws"]),
                             (preset, 0, {}, []))

    def test_exact_face_multiplicity_and_rejection(self):
        counts = Counter()
        for raw in range(256):
            with patch.object(initiative, "sha256") as hashed:
                hashed.return_value.digest.side_effect = [bytes([raw]), b"\x00", b"\x00"]
                _, end, record = initiative.roll(0, 0, 1, fixture(), **FLAGS)
            if raw < 252:
                self.assertEqual(end, 2)
                counts[record["scores"]["AX"]["die"]] += 1
            else:
                self.assertEqual(end, 3)
                self.assertFalse(record["draws"][0]["accepted"])
        self.assertEqual(counts, {face: 42 for face in range(1, 7)})

    def test_exhaustion_gives_no_result(self):
        with patch.object(initiative, "sha256") as hashed:
            hashed.return_value.digest.return_value = b"\xff"
            hashed.return_value.hexdigest.return_value = "ff"
            with self.assertRaisesRegex(ValueError, "DRAW_LIMIT"):
                initiative.roll(0, 0, 1, fixture(), **FLAGS)
            with self.assertRaisesRegex(ValueError, "NO_DRAW"):
                initiative.check_roll({}, 0, 0, 1, fixture(), **FLAGS)
        with self.assertRaisesRegex(ValueError, "CURSOR"):
            initiative.roll(0, 2**64 - 2, 1, fixture(), **FLAGS)

    def test_invalid_arguments(self):
        for changes in (dict(seed=True), dict(seed=-1), dict(seed=2**63), dict(index=-1),
                        dict(index=True), dict(index=2**64), dict(gt=False), dict(gt=112),
                        dict(gt=0), dict(gt=1.0), dict(leader=1), dict(german=None),
                        dict(preset="TIE"), dict(preset=False), dict(preset="AX", gt=2),
                        dict(preset="CW", index=1)):
            args = dict(seed=0, index=0, gt=1, rules=fixture(), **FLAGS) | changes
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                initiative.roll(**args)

    def test_invalid_table(self):
        for changes in (dict(faces=True), dict(faces=8), dict(cw=[]),
                        dict(cw=[[1, 3, 0], [3, 4, 0]]), dict(cw=[[2, 111, 0]]),
                        dict(cw=[[1, 111, False]]), dict(cw=[[True, 111, 1]]),
                        dict(cw=[[1, 2]]), dict(ax={}),
                        dict(ax=dict(leader=True, german=1, other=2))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                initiative.roll(0, 0, 1, fixture() | changes, **FLAGS)

    def test_reject_tampering(self):
        good = self.checked(0, 0, 1, **FLAGS)
        for key, value in (("gt", True), ("end", 3.0), ("winner", "CW"), ("extra", 1),
                           ("draws", good["draws"][::2]), ("draws", good["draws"][::-1])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                initiative.check_roll(good | {key: value}, 0, 0, 1, fixture(), **FLAGS)
        for path, key, value in ((("draws", 0), "accepted", 1), (("draws", 1), "raw", 253),
                                 (("scores", "AX"), "die", 3), (("scores", "CW"), "total", 3)):
            altered = deepcopy(good)
            altered[path[0]][path[1]][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                initiative.check_roll(altered, 0, 0, 1, fixture(), **FLAGS)
        with self.assertRaises(ValueError):
            initiative.check_roll(good, 1, 0, 1, fixture(), **FLAGS)
