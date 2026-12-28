import unittest

from timeline import Moment, Event, Ledger, replay


def event(seq, kind, who, target="", gt=1, os=1):
    return Event(f"e{gt}-{os}-{seq}", Moment(gt, os, seq), kind, who, target, "synth-1")


def start():
    return (event(1, "arrive", "A"), event(2, "arrive", "B"),
            event(3, "arrive", "C"), event(4, "arrive", "D"))


class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.log = Ledger("synthetic")
        self.first = self.log.append(0, start())

    def test_three_distinct_parents_and_delayed_entry(self):
        self.log.append(4, (event(5, "member", "D", "A"), event(6, "assign", "D", "B"),
                            event(7, "attach", "D", "C"), event(1, "arrive", "E", gt=2)))
        during = self.log.at(Moment(1, 1, 7))
        self.assertEqual((during.member["D"], during.assign["D"], during.attach["D"]), ("A", "B", "C"))
        self.assertNotIn("E", during.active)
        self.assertIn("E", self.log.at(Moment(2, 1, 1)).active)
        self.assertFalse(self.first.member)
        with self.assertRaises(TypeError):
            during.member["D"] = "C"

    def test_detach_preserves_assignment_and_old_snapshot(self):
        self.log.append(4, (event(5, "assign", "B", "A"), event(6, "attach", "B", "A"),
                            event(1, "detach", "B", "A", os=2)))
        self.assertEqual(self.log.at(Moment(1, 1, 6)).attach["B"], "A")
        state = self.log.at(Moment(1, 2, 1))
        self.assertEqual(state.assign["B"], "A")
        self.assertNotIn("B", state.attach)

    def test_reparent_and_return(self):
        result = self.log.append(4, (event(5, "member", "B", "A"), event(6, "unmember", "B", "A"),
                                     event(7, "member", "B", "C"), event(8, "withdraw", "D"),
                                     event(9, "return", "D"), event(10, "rename", "D", "NEXT")))
        self.assertEqual(result.member["B"], "C")
        self.assertEqual(self.log.at(Moment(1, 1, 5)).member["B"], "A")
        self.assertNotIn("D", self.log.at(Moment(1, 1, 8)).active)
        self.assertEqual(result.labels["D"], "NEXT")
        self.assertNotIn("NEXT", result.active)
        self.assertEqual(len(result.active), 4)

    def test_invalid_batches_are_atomic(self):
        before = self.log.records()
        for tail in (event(6, "member", "A", "B"), event(6, "assign", "A", "B"),
                     event(6, "member", "B", "C"), event(6, "withdraw", "A"),
                     event(6, "withdraw", "B"), event(6, "attach", "B", "MISSING"),
                     event(6, "unmember", "B", "C"), event(6, "return", "B"),
                     event(6, "arrive", "B"), event(6, "return", "E"),
                     event(6, "member", "D", "D"), event(6, "patch", "D"),
                     event(5, "withdraw", "D"), event(3, "withdraw", "D")):
            with self.subTest(event=tail), self.assertRaises(ValueError):
                self.log.append(4, (event(5, "member", "B", "A"), tail))
            self.assertEqual(self.log.records(), before)
            self.assertEqual(self.log.at(Moment(1, 3, 1)), self.first)

    def test_stale_version_and_duplicate_event_id(self):
        changed = Event("e1-1-1", Moment(1, 1, 9), "withdraw", "B", "", "other")
        with self.assertRaisesRegex(ValueError, "DUPLICATE"):
            self.log.append(4, (changed,))
        with self.assertRaisesRegex(ValueError, "STALE"):
            self.log.append(3, (event(5, "withdraw", "D"),))
        with self.assertRaises(ValueError):
            self.log.append(4, (event(5, "withdraw", "D"), event(5, "withdraw", "A", os=2),
                                Event("e1-1-5", Moment(1, 2, 6), "return", "D", "", "other")))

    def test_bounds(self):
        self.assertFalse(self.log.at(Moment(1, 1, 0)).active)
        self.assertEqual(self.log.at(Moment(111, 3, 999999)), self.first)
        for args in [(0, 1, 0), (112, 1, 0), (1, 0, 1), (1, 4, 0),
                     (1, True, 0), (1, 1, -1), (1, 1, 1000000)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                Moment(*args)

    def test_returned_snapshot_cannot_patch_next_commit(self):
        self.first.__setstate__([4, frozenset({"GHOST"})])
        final = self.log.append(4, (event(5, "arrive", "E"),))
        self.assertNotIn("GHOST", final.active)
        self.assertEqual(replay("synthetic", self.log.records(), final.tip), final)

    def test_empty_prefix_replay(self):
        empty = self.log.at(Moment(1, 1, 0))
        self.assertEqual(replay("synthetic", (), empty.tip), empty)
        with self.assertRaises(ValueError):
            replay("other", (), empty.tip)

    def test_same_version_one_writer(self):
        from concurrent.futures import ThreadPoolExecutor
        def writer(name):
            try:
                self.log.append(4, (event(5, "arrive", name),))
                return "OK"
            except ValueError as exc:
                return str(exc)
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(writer, ("F", "G")), ["OK", "STALE"])
        self.assertEqual(len(self.log.records()), 5)

    def test_hash_and_replay(self):
        import dataclasses
        result = self.log.append(4, (event(5, "withdraw", "D"), event(6, "return", "D")))
        self.assertEqual(self.first.state_hash, result.state_hash)
        self.assertNotEqual(self.first.tip, result.tip)
        self.assertEqual(replay("synthetic", self.log.records(), result.tip), result)
        altered = list(self.log.records())
        altered[0] = dataclasses.replace(altered[0], ref="other")
        for events in (altered, altered[:-1], altered[::-1]):
            with self.assertRaises(ValueError):
                replay("synthetic", events, result.tip)
        with self.assertRaises(ValueError):
            replay("other", self.log.records(), result.tip)
