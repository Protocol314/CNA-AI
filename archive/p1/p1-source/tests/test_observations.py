"""A second, point-in-time check based on readings, without the ledger's fold."""
import json
import unittest

from inputs import PRIVATE
from staging import build, as_of, initial_at
from timeline import Moment


def read_values():
    # The production loader has already verified both readers and the PDF hashes.
    raw = {}
    for name in ("reading.json", "context.json", "relation.json"):
        data = json.loads((PRIVATE / "B" / name).read_text(encoding="utf8"))
        for row in data["rows"]:
            raw[row["id"]] = row["value"]
    return raw


def date(s):
    os, gt = s.split("/")
    return int(gt), int(os)


class ObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = build()
        cls.values = read_values()

    def test_oa_boundaries_without_folding_events(self):
        rows = self.values
        start = date(rows["START"][0])
        change = tuple(map(int, rows["TRANSITION"][:2]))
        removal = date(rows["TRANSITION"][-1])
        arrivals = {k: date(rows[k][1]) for k in ("CW1", "CW2")}
        boundaries = {start, change, removal, *arrivals.values()}
        for point in sorted(boundaries):
            for sequence in (0, 999999):
                def reached(when):
                    return point > when or (point == when and sequence != 0)
                expected = {k for k, when in arrivals.items() if reached(when)}
                if reached(start) and not reached(removal):
                    expected.add("MARKER")
                snapshot = as_of(self.package, Moment(*point, sequence))
                self.assertEqual(snapshot.active, expected)
                if "MARKER" in expected:
                    self.assertEqual(snapshot.labels["MARKER"],
                                     "SECOND_FORM" if reached(change) else "MARKER")
                self.assertFalse(snapshot.attach)
                parents = {"CW2": "CW1"} if set(arrivals) <= expected else {}
                self.assertEqual(snapshot.member, parents)
                self.assertEqual(snapshot.assign, parents)

    def test_two_sources_one_subject(self):
        base, supplement = self.values["RELBASE"], self.values["RELNOTE"]
        self.assertEqual(base[0], supplement[0])
        self.assertNotEqual(base[1], supplement[1])
        self.assertEqual(base[2], supplement[1].split()[0])
        self.assertEqual(supplement[-2:], ["DIFFERENT", "MATCH"])
        self.assertEqual(base[4], "ATTACH")
        _, gt, os = self.values["DEPLOY"]
        view = initial_at(self.package, Moment(int(gt), int(os), 999999))
        self.assertEqual(view.assign, {"SUBJECT": "HOME"})
        self.assertEqual(view.attach, {"SUBJECT": "HOST"})
        self.assertEqual(view.active, {"HOME", "HOST", "SUBJECT"})
