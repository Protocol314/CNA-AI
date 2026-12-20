"""Independent synthetic traces for the external GT/OS audit."""
from copy import deepcopy
import unittest

from land.clock_audit import audit


def stage(gt, os, winner="AX", lead="CW", *, initiative=False, final="RUNNING"):
    """Write a complete pair directly, including only mandatory commands."""
    at = [gt, os]
    follow = "CW" if lead == "AX" else "AX"
    rows = []

    def command(actor, action, *args, holder=winner, first=lead, active=lead):
        rows.append(dict(actor=actor, action=action, args=list(args), holder=holder,
                         first=first, active=active, before=at.copy(), after=at.copy(),
                         status="RUNNING"))

    if initiative:
        command("AX", "INITIATIVE", holder="", first="", active="")
    command(winner, "FIRST", lead, first="", active="")
    command(winner, "DETERMINE")
    for side in (lead, follow):
        for action in ("START", "FINISH_MOVES", "END", "HANDOFF"):
            command(side, action, active=side)
    rows[-1]["status"] = final
    if final == "RUNNING":
        rows[-1]["after"] = [gt, os+1] if os < 3 else [gt+1, 1]
    return rows


def advanced():
    rows = stage(1, 1)
    detail = [
        ("CW", "HOLD", ["watch"]),
        ("CW", "START", []),
        ("CW", "MARCH", ["left", [["north", "road"]]]),
        ("AX", "PASS", []),
        ("CW", "MARCH", ["right", [["inner", ""], ["shore", "track"]]]),
        ("AX", "REACT", ["guard", [["dock", ""]]]),
        ("CW", "ATTACK", ["right", "guard"]),
        ("CW", "ASSAULT", ["right", "guard"]),
        ("CW", "RELEASE", ["watch"]),
        ("CW", "LOCK", []),
        ("CW", "AGAIN", []),
        ("CW", "MARCH", ["right", [["next", ""]]]),
        ("CW", "FINISH_MOVES", []),
        ("CW", "ASSAULT", ["left", "guard"]),
    ]
    return rows[:2] + [dict(deepcopy(rows[2]), actor=actor, action=op, args=args)
                       for actor, op, args in detail] + rows[4:]


class ClockAudit(unittest.TestCase):
    def test_full_campaign_clock_with_both_orders(self):
        events = []
        for gt in range(1, 112):
            for os in range(1, 4):
                events += stage(gt, os, "AX" if gt%2 else "CW", "CW" if os%2 else "AX",
                                initiative=gt > 1 and os == 1,
                                final="TERMINAL" if (gt, os) == (111, 3) else "RUNNING")
        prior = deepcopy(events)
        self.assertEqual(audit(events), dict(stages=333, portions=666, turns=111,
                                             at=[111, 3], status="TERMINAL"))
        self.assertEqual(prior, events)
        with self.assertRaises(ValueError):
            audit(events + events[:1])

    def test_prefix_and_handoff_counts(self):
        events = stage(1, 1)
        for n in range(1, len(events)+1):
            expected = dict(at=[1, 2] if n == 10 else [1, 1], stages=int(n == 10),
                            portions=int(n >= 6)+int(n == 10), turns=0, status="RUNNING")
            self.assertEqual(audit(events[:n]), expected)
        events += stage(1, 2, lead="AX") + stage(1, 3)
        events += stage(2, 1, "CW", initiative=True)[:1]
        self.assertEqual(audit(events), dict(stages=3, portions=6, turns=1,
                                             at=[2, 1], status="RUNNING"))

    def test_reactions_and_repeats_keep_the_same_portion(self):
        events = advanced()
        self.assertEqual(audit(events), dict(stages=1, portions=2, turns=0,
                                             at=[1, 2], status="RUNNING"))
        for i in range(len(events)):
            forged = deepcopy(events)
            row = forged[i]
            row["actor"] = "AX" if row["actor"] == "CW" else "CW"
            with self.subTest(i=i), self.assertRaises(ValueError):
                audit(forged)
        for what in ("REACT", "PASS"):
            pos = next(i for i, r in enumerate(events) if r["action"] == what)
            with self.assertRaises(ValueError):
                audit(events[:pos] + events[pos-1:])
        for action in ("LOCK", "HOLD", "START", "AGAIN", "ASSAULT"):
            pos = next(i for i, r in enumerate(events) if r["action"] == action)
            with self.subTest(action=action), self.assertRaises(ValueError):
                audit(events[:pos] + events[pos+1:])

    def test_short_stop_and_first_stage_with_no_preset(self):
        events = stage(22, 2, "CW", "AX", initiative=True, final="SHORT_COMPLETE")
        limits = dict(start=[22, 2], stop=[22, 2])
        self.assertEqual(audit(events, **limits), dict(stages=1, portions=2, turns=0,
                                                       at=[22, 2], status="SHORT_COMPLETE"))
        for bad in (events + events, stage(22, 2), stage(22, 2, final="TERMINAL")):
            with self.assertRaises(ValueError):
                audit(bad, **limits)
        with self.assertRaises(ValueError):
            audit(events, start=[22, 2])

    def test_blocked_and_early_end_are_absorbing(self):
        for op, status in (("MARCH", "TERMINAL"), ("REACT", "TERMINAL"),
                           ("ASSAULT", "TERMINAL"), ("FINISH_MOVES", "BLOCKED")):
            events = advanced()
            pos = next(i for i, r in enumerate(events) if r["action"] == op)
            events[pos]["status"] = status
            self.assertEqual(audit(events[:pos+1]), dict(status=status, at=[1, 1], stages=0,
                                                          portions=0, turns=0))
            with self.assertRaises(ValueError):
                audit(events)
        for status in ("BLOCKED", "TERMINAL"):
            events = stage(1, 3)
            events[-1]["status"] = status
            self.assertEqual(audit(events, start=[1, 3]),
                             dict(status=status, at=[2, 1], stages=1, portions=2, turns=1))
        self.assertEqual(audit(stage(1, 3, final="TERMINAL"), start=[1, 3]),
                         dict(status="TERMINAL", at=[1, 3], stages=1, portions=2, turns=1))

    def test_unresolved_turn_end_follows_completed_both_portions(self):
        for gt in (1, 111):
            events = stage(gt, 3, final="BLOCKED")
            self.assertEqual(audit(events, start=[gt, 3]),
                             dict(stages=1, portions=2, turns=1, at=[gt, 3], status="BLOCKED"))
            with self.assertRaises(ValueError):
                audit(events + events[:1], start=[gt, 3])
        for length in (6, 10):
            events = stage(1, 1)[:length]
            events[-1]["status"] = "BLOCKED"
            with self.assertRaises(ValueError):
                audit(events)

    def test_optional_commands_must_preserve_pair_and_window(self):
        for op, args in (("HOLD", []), ("RELEASE", ["other"]),
                         ("MARCH", ["unit", [["dest", "road"], ["dest", ""]]]),
                         ("REACT", ["unit", [False]]), ("PASS", ["unexpected"]),
                         ("ATTACK", ["same", "same"]), ("ASSAULT", ["left", "guard"])):
            events = advanced()
            pos = next(i for i,r in enumerate(events) if r["action"] == op)
            events[pos]["args"] = args
            with self.subTest(action=op), self.assertRaises(ValueError):
                audit(events)
        for op in ("HOLD", "MARCH", "RELEASE", "PASS", "REACT", "LOCK", "END"):
            events = advanced()
            pos = next(i for i,r in enumerate(events) if r["action"] == op)
            with self.subTest(action=op), self.assertRaises(ValueError):
                audit(events[:pos+1] + events[pos:])

    def test_mandatory_rows_cannot_be_dropped_or_permuted(self):
        events = stage(1, 1) + stage(1, 2) + stage(1, 3) + stage(2, 1, "CW", initiative=True)
        for pos in range(len(events)-1):
            with self.subTest(pos=pos), self.assertRaises(ValueError):
                audit(events[:pos] + events[pos+1:])
            with self.subTest(pos=pos), self.assertRaises(ValueError):
                audit(events[:pos] + events[pos:pos+2][::-1] + events[pos+2:])

    def test_jump_owner_and_status_tampering(self):
        for idx, change in (
            (0, dict(before=[1, 2])), (0, dict(active="CW")), (0, dict(first="CW")),
            (0, dict(actor="CW")), (1, dict(holder="CW")), (1, dict(active="AX")),
            (1, dict(status="TERMINAL")), (3, dict(after=[1, 2])), (4, dict(after=[1, 2])),
            (5, dict(after=[1, 2])), (6, dict(active="CW")), (7, dict(first="AX")),
            (9, dict(after=[2, 1])), (9, dict(status="TERMINAL")), (9, dict(after=[1, 1])),
            (10, dict(holder="CW", actor="CW")), (10, dict(first="AX")),
            (30, dict(holder="AX")), (30, dict(actor="CW")), (31, dict(holder="AX")),
        ):
            events = stage(1, 1) + stage(1, 2) + stage(1, 3) + stage(2, 1, "CW", initiative=True)
            events[idx].update(change)
            with self.subTest(idx=idx, change=change), self.assertRaises(ValueError):
                audit(events)

    def test_shape_and_payload(self):
        for key in stage(1, 1)[0]:
            row = stage(1, 1)[0]
            del row[key]
            with self.assertRaises(ValueError):
                audit([row])
        for seq in ([], None, [None], [False], {}):
            with self.assertRaises(ValueError):
                audit(seq)
        for patch in (dict(after=[True, 1]), dict(before=[1.0, 1]), dict(first=None),
                      dict(extra="hidden"), dict(args=["other"]), dict(args=("AX",)),
                      dict(status="OS_COMPLETE"), dict(action="START"), dict(args=[[]])):
            with self.assertRaises(ValueError):
                audit([stage(1, 1)[0] | patch])
        for date in (None, [1], [1, False], [112, 1], [1, 4], [0, 2]):
            with self.assertRaises(ValueError):
                audit(stage(1, 1), stop=date)
        with self.assertRaises(ValueError):
            audit(stage(2, 1), start=[2, 1], stop=[1, 3])
