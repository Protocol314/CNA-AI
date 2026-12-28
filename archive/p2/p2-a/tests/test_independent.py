"""Independent structure checks. Unbranched runs use anonymous fixture keys."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from independent import check_trace, check_windows
finally:
    sys.path.pop(0)


def fixture(gt=1, result="PRESET_CW"):
    printed = [f"fixture-{n}" for n in range(40)]
    names = {
        0: "I", 1: "II", 4: "III", 5: "III.A", 7: "III.C", 8: "III.C.1",
        9: "III.C.2", 12: "III.C.3", 15: "III.D", 19: "III.F", 20: "III.G",
        21: "III.G.1", 22: "III.G.2", 25: "III.G.3.b", 26: "III.G.3.c",
        29: "III.G.3.f", 30: "III.G.4", 31: "III.H", 32: "III.J", 33: "III.K",
        35: "III.K.2", 36: "III.L", 37: "IV", 38: "V", 39: "VI",
    }
    for index, label in names.items():
        printed[index] = label
    events = []
    holder = first = active = ""
    stage = cycle = 0

    def add(index, choice=""):
        node = printed[index] if isinstance(index, int) else index
        if events:
            events[-1]["target"] = node
        events.append(dict(node=node, gt=gt, os=stage, holder=holder, first=first,
                           active=active, cycle=cycle, choice=choice))

    if not result.startswith("PRESET"):
        add(0, "TIE")
        add(0, "TIE")
    add(0, result)
    holder = result.split("_")[-1]
    for n in range(1, 5):
        add(n)
    for stage, boundary in enumerate((37, 38, 39), 1):
        add(5, "SECOND" if stage == 2 else "FIRST")
        first = holder if stage != 2 else ("AX" if holder == "CW" else "CW")
        add(6)
        add(7)
        for start, stop in ((12, 15), (8, 9), (9, 12)):
            for n in range(start, stop):
                add(n)
            add(7)
        for n in range(15, 19):
            add(n)
        for active in (first, "CW" if first == "AX" else "AX"):
            cycle = 1
            add(19)
            for cycle in range(1, stage + 1):
                add(20)
                add(21)
                for _ in range(cycle - 1):
                    add("REACT")
                    add(21)
                for n in range(22, 26):
                    add(n)
                add("RESOLVE")
                for n in range(26, 29):
                    add(n)
                add(29, "NONE" if cycle == 1 else "ASSAULT")
                add(30)
                add("REPEAT", "END" if cycle == stage else "AGAIN")
            for n in range(31, 37):
                if n != 32 or active == "CW":
                    add(n)
            add("HANDOFF")
        first = active = ""
        cycle = 0
        add(boundary)
    events[-1]["target"] = "LIMIT" if gt == 111 else "I"
    return printed, events


class IndependentTests(unittest.TestCase):
    def test_preset_must_be_initial(self):
        printed, events = fixture(1, "CW")
        check_trace(printed, events)
        events[2]["choice"] = "PRESET_CW"
        with self.assertRaises(ValueError):
            check_trace(printed, events)

    def test_complete_turns(self):
        for gt, result in ((1, "PRESET_AX"), (1, "PRESET_CW"), (2, "AX"), (111, "CW")):
            with self.subTest(gt=gt, result=result):
                self.assertIsNone(check_trace(*fixture(gt, result)))

    def test_bad_state_or_choice(self):
        for node, key, value in (
            ("I", "gt", True), ("I", "holder", "AX"), ("I", "choice", "FIRST"),
            ("III", "os", 1), ("III.A", "choice", "SECOND"),
            ("III.C", "holder", "AX"), ("III.F", "active", "AX"),
            ("III.G", "cycle", True), ("III.G.1", "os", 0),
            ("III.G.3.f", "choice", "SKIP"), ("REPEAT", "choice", "AGAIN"),
            ("REACT", "cycle", 3), ("RESOLVE", "first", "AX"),
            ("III.J", "active", "AX"), ("HANDOFF", "cycle", 0),
            ("IV", "first", "CW"), ("V", "gt", 2), ("VI", "target", "LIMIT"),
        ):
            with self.subTest(node=node, key=key), self.assertRaises(ValueError):
                printed, events = fixture()
                next(e for e in events if e["node"] == node)[key] = value
                check_trace(printed, events)

    def test_spliced_nodes_even_with_relinked_targets(self):
        for label in ("III.C.1", "III.G.2", "RESOLVE", "III.J", "III.L", "HANDOFF", "IV"):
            with self.subTest(label=label), self.assertRaises(ValueError):
                printed, events = fixture()
                i = next(i for i, e in enumerate(events) if e["node"] == label)
                events[i - 1]["target"] = events.pop(i)["target"]
                check_trace(printed, events)

    def test_duplicate_organization_segment(self):
        printed, events = fixture()
        i = next(i for i, e in enumerate(events) if e["node"] == "III.C.1")
        events[i:i] = [dict(e) for e in events[i:i+2]]
        events[i+1]["target"] = "III.C.1"
        with self.assertRaises(ValueError):
            check_trace(printed, events)

    def test_gt_and_shape(self):
        for args in ((0, "AX"), (112, "CW"), (2, "PRESET_AX")):
            with self.assertRaises(ValueError):
                check_trace(*fixture(*args))
        printed, events = fixture()
        for trace in ([], events[:-1], events + events, [None], [{}]):
            with self.assertRaises(ValueError):
                check_trace(printed, trace)
        with self.assertRaises(ValueError):
            check_trace(printed[:-1], events)


def window(node, actors, choice="", target="", active="AX", holder="CW"):
    return dict(node=node, actors=actors, choice=choice, target=target,
                active=active, holder=holder)


class WindowTests(unittest.TestCase):
    def test_actor_roles_and_order(self):
        rows = [
            window("I", ["FIXTURE"], "AX", "II", "", ""),
            window("III.A", ["CW"], "SECOND", "III.B", ""),
            window("III.B", ["CW"], active=""),
            window("III.C", ["FIXTURE"], "TWO", "III.C.2", ""),
            window("III.C", ["ENGINE"], "ADVANCE", "III.D", ""),
            window("III.C.3.b", ["AX", "CW"], active=""),
            window("III.E.1", ["CW"], active=""),
            window("III.G.1", ["AX"], "CONTACT", "REACT"),
            window("REACT", ["CW"], "PASS", "III.G.1"),
            window("REACT", ["CW"], "REACT", "III.G.1"),
            window("III.G.1", ["AX"], "DONE", "III.G.2"),
            window("III.G.3.c", ["CW"], "PASS", "III.G.3.d"),
            window("III.G.3.c", ["CW"], "RETREAT", "III.G.3.d"),
            window("III.J", ["CW"], active="CW"),
            window("III.K.2", ["AX"]),
            window("RESOLVE", ["ENGINE"]),
        ]
        self.assertIsNone(check_windows(rows))
        for row in rows:
            actors = row["actors"]
            for bad in (actors[::-1] if len(actors) == 2 else ["BOTH"], tuple(actors), [], [None]):
                with self.subTest(node=row["node"], actors=bad), self.assertRaises(ValueError):
                    check_windows([dict(row, actors=bad)])

    def test_crossed_window(self):
        for node, actor, choice, target in (
            ("III.C", "FIXTURE", "ONE", "III.C.3"),
            ("III.G.1", "AX", "CONTACT", "III.G.2"),
            ("III.G.1", "AX", "DONE", "REACT"),
            ("REACT", "CW", "REACT", "III.G.2"),
            ("REACT", "CW", "DONE", "III.G.1"),
            ("III.G.3.c", "CW", "REACT", "III.G.3.d"),
            ("III.G.3.c", "CW", "PASS", "III.G.4"),
            ("III.L", "ENGINE", "SKIP", "HANDOFF"),
        ):
            with self.subTest(node=node, choice=choice), self.assertRaises(ValueError):
                check_windows([window(node, [actor], choice, target)])

    def test_both_sides_and_stage_reset(self):
        for mark, engaged in (("NONE", set()), ("ACTIVE", {"AX"}),
                              ("OTHER", {"CW"}), ("BOTH", {"AX", "CW"})):
            prefix = [window("III.G.3.e", ["AX", "CW"], mark, "III.G.3.f"),
                      window("III.G.3.e", ["AX", "CW"], "NONE", "III.G.3.f"),
                      window("III.G.3.f", ["AX"], "NONE", "III.G.4")]
            for side in ("AX", "CW"):
                skip = window("III.L", ["ENGINE"], "SKIP", "HANDOFF", side)
                patrol = window("III.L", [side], "PATROL", "HANDOFF", side)
                good, bad = (skip, patrol) if side in engaged else (patrol, skip)
                check_windows(prefix + [good, window("IV", ["ENGINE"], active=""), patrol])
                with self.assertRaises(ValueError):
                    check_windows(prefix + [bad])

    def test_assault_and_invalid_participation(self):
        prefix = [window("III.G.3.f", ["CW"], "ASSAULT", "III.G.4", "CW")]
        check_windows(prefix + [window("III.L", ["AX"], "PASS", "HANDOFF"),
                                window("III.L", ["ENGINE"], "SKIP", "HANDOFF", "CW")])
        for bad in (window("III.L", ["CW"], "PASS", "HANDOFF", "CW"),
                    window("III.L", ["CW"], "SKIP", "HANDOFF", "CW"),
                    window("III.G.3.e", ["AX", "CW"], "UNKNOWN", "III.G.3.f"),
                    window("III.G.3.f", ["AX"], "BOTH", "III.G.4")):
            with self.assertRaises(ValueError):
                check_windows(prefix + [bad])
