"""Negative controls use synthetic data or in-memory copies only."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch


BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("r13_source", BASE / "source_replay.py")
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


def synthetic(seq, kind, unit, target=""):
    return dict(id=f"sample-{seq}", kind=kind, unit=unit, target=target, ref="sample",
                at=dict(gt=111, os=3, seq=seq))


class Transitions(unittest.TestCase):
    def test_invalid_rename_token(self):
        first = synthetic(1, "arrive", "x")
        for value in ("", "two words", "unit\n", "a" * 81, "이름"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                replay._fold("sample", [first, synthetic(2, "rename", "x", value)])

    def test_invalid_order_time_and_membership(self):
        first = synthetic(1, "arrive", "x")
        for bad in (first, synthetic(0, "withdraw", "x"), synthetic(2, "withdraw", "y"),
                    synthetic(2, "member", "x", "x"), synthetic(2, "attach", "x", "y"),
                    synthetic(2, "arrive", "x"), synthetic(2, "invented", "x")):
            with self.assertRaises(ValueError):
                replay._fold("sample", [first, bad])

    def test_invalid_range(self):
        for field, value in (("gt", True), ("gt", 112), ("os", 0), ("seq", 1000000)):
            event = synthetic(1, "arrive", "x")
            event["at"][field] = value
            with self.assertRaises(ValueError):
                replay._fold("sample", [event])

    def test_cross_relation_cycle_and_open_withdrawal(self):
        batch = [synthetic(1, "arrive", "x"), synthetic(2, "arrive", "y"),
                 synthetic(3, "member", "x", "y")]
        for bad in (synthetic(4, "assign", "y", "x"), synthetic(4, "withdraw", "y")):
            with self.assertRaises(ValueError):
                replay._fold("sample", batch + [bad])

    def test_history_depends_on_order_even_when_state_matches(self):
        x = [synthetic(1, "arrive", "x"), synthetic(2, "arrive", "y")]
        y = [synthetic(1, "arrive", "y"), synthetic(2, "arrive", "x")]
        s1, h1, p1 = replay._fold("sample", x)
        s2, h2, p2 = replay._fold("sample", y)
        self.assertEqual(s1, s2)
        self.assertNotEqual(h1, h2)
        self.assertNotEqual(p1, p2)


@unittest.skipUnless((BASE.parent / "reference_pack/.local/p1-r1").exists(), "private R1 absent")
class Archive(unittest.TestCase):
    def test_both_streams(self):
        summary = replay.verify()
        self.assertEqual((summary["observations"], summary["schedule_events"],
                          summary["opening_events"]), (22, 7, 5))
        for key in ("state_hash", "history_hash", "prefix_hash"):
            for prefix in ("", "opening_"):
                self.assertRegex(summary[prefix + key], "^[a-f0-9]{64}$")

    def test_anchor(self):
        with patch.object(replay, "ANCHOR", "0" * 64), self.assertRaises(ValueError):
            replay.verify()

    def test_unavailable_archive(self):
        with patch.object(replay, "_load", side_effect=OSError), self.assertRaises(ValueError):
            replay.verify()

    def test_internal_tampering(self):
        for key in ("source", "reader", "schedule", "opening", "opening_time", "tip", "scope"):
            with self.subTest(key=key):
                meta, observations, events, readers = replay._load()
                opening = meta["initial_only"]
                if key == "source":
                    observations[0]["source_id"] = "unknown"
                elif key == "reader":
                    next(iter(readers.values()))["B"]["rows"][0]["id"] = "unknown"
                elif key == "schedule":
                    meta["projection"][events[0]["id"]]["inputs"].pop()
                elif key == "opening":
                    opening["inputs"].pop(0)
                elif key == "opening_time":
                    opening["events"][-1]["at"]["os"] += 1
                elif key == "tip":
                    opening["history_hash"] = meta["history_hash"]
                else:
                    opening["scope"] = meta["scope"]
                with patch.object(replay, "_load", return_value=(meta, observations, events, readers)):
                    with self.assertRaises(ValueError):
                        replay.verify()
