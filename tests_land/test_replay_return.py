"""Handwritten vehicle handoffs. No movement or breakdown engine imports."""
from copy import deepcopy
from hashlib import sha256
import unittest

from land.replay_return import review
from tests_land.test_replay_audit import marker, seal


def sample(mobile=True, *, quiet=False, alternate=False):
    row = dict(unit="van", at="home", side="CW", parent=marker("receipt"),
               initial=9, ready=2, returned=4, broken=1, destroyed=2, required=5, cohesion=-3)
    chart = dict(lower=[0, 7], bar=dict(truck=0, recon=2), faces=3, hot=2,
                 bar_range=[-2, 4], single_ignore=25, alternate=dict(percent=25, ratio="1/4"),
                 rows=[[0, [[11, 33], None]], [40, [None, [11, 33]]], [25, [None, None]]])
    if quiet:
        chart["bar"]["truck"] = -1
    if alternate:
        chart["alternate"].update(percent=40, ratio="2/5")
    leg = ["home", "out", 5, 7, "normal"]
    c = dict(row=row, chart=chart, fuel=6, mount=3, allowance=12, nation="N", model="M", legs=[leg])
    r = row | dict(phase="III.C.1", assigned=0, free=4, mounted=False, initial_fuel=6, fuel=6,
                   issued=0, spent=0, bp=0, links=[leg[:4]], mount_cost=3, truck_cpa=12,
                   designated=True, parent_present=True, origin="home")
    state = {"config": c, "seal": marker(c), "return": r, "at": "home",
             "prior_site": "home", "totals": None, "checks": [], "status": "ORG"}
    events = []
    b = dict(domain="BC/vehicle-return-v1", profile="DEV-LAND", seed=975,
             start=deepcopy(state), record=dict(events=events))

    def add(action, args, draws=None):
        events.append(dict(id="id" + str(len(events)), version=len(events), actor="CW",
                           action=action, args=args, draws=draws or [], after=marker(state)))

    r.update(assigned=3, ready=5, free=1)
    add("ASSIGN", [3])
    r.update(issued=3, fuel=3)
    add("ISSUE", [])
    if mobile:
        r.update(mounted=True, spent=3)
        add("MOUNT", [])
    r["phase"] = "III.G.1"
    add("END_ORG", [])
    if mobile:
        r.update(at="out", spent=8, bp=7, phase="III.G.2")
        state.update(at="out", status="CHECK")
        add("MOVE", ["out"])
        if quiet:
            state.update(bp="7", status="CLOSED",
                         totals=dict(ready=5, new=0, free=1, old=1, destroyed=2))
            add("CHECK", [])
            return seal(b)
        dice, draws = [], []
        while len(dice) < 2:
            n = len(draws)
            x = sha256(f"land/v1/975/{n}".encode()).digest()[0]
            draws.append(dict(index=n, raw=x, faces=3, accepted=x < 255))
            if x < 255:
                dice.append(x%3 + 1)
        state.update(bp="7", checks=[dict(family="truck", bar=0, raw=1, column=1,
                     dice=dice, percent=40, broken=2, choices=[{"van": 2}])])
        state.update(status="CLOSED", totals=dict(ready=3, new=2, free=1, old=1, destroyed=2))
        add("CHECK", [], draws)
    else:
        r["phase"] = "STOP"
        state.update(status="CLOSED", totals=dict(ready=5, new=0, free=1, old=1, destroyed=2))
        add("HOLD", [])
    return seal(b)


class ReturnAudit(unittest.TestCase):
    def test_moving_lot_can_close_without_a_roll(self):
        b = sample(quiet=True)
        result = review(b, expected=marker(b))
        self.assertTrue(result["moved"])
        self.assertEqual((result["draws"], result["breakdowns"]), (0, 0))
        b = sample(alternate=True)
        self.assertEqual(review(b, expected=marker(b))["breakdowns"], 2)

    def test_unsupported_weather_leg_or_missing_chart(self):
        for item in ("weather", "extra", "overlap", "gap", "fuel"):
            b = sample()
            s = b["start"]
            c = s["config"]
            if item == "weather":
                c["legs"][0][-1] = "rain"
            elif item == "extra":
                c["legs"].append(c["legs"][0])
            elif item == "overlap":
                c["chart"]["rows"][-1][-1][-1] = [11, 11]
            elif item == "gap":
                c["chart"]["rows"][1][1][1][0] = 12
            else:
                c["fuel"] = False
            s["seal"] = marker(c)
            with self.subTest(item=item), self.assertRaises(ValueError):
                review(seal(b), expected=marker(b))

    def test_mobile_and_held(self):
        for moved in (False, True):
            b = sample(moved)
            prior = deepcopy(b)
            checked = review(b, expected=marker(b))
            self.assertEqual(b, prior)
            self.assertEqual(checked["status"], "CLOSED")
            self.assertIs(checked["moved"], moved)
            self.assertEqual(checked["breakdowns"], 2 if moved else 0)
            self.assertEqual(checked["final"], b["record"]["state"])

    def test_every_resealed_intermediate_divergence(self):
        for index in range(6):
            b = sample()
            b["record"]["events"][index]["after"] = marker("wrong")
            with self.assertRaises(ValueError):
                review(seal(b), expected=marker(b))

    def test_invalid_actions_and_snapshot(self):
        for patch in (lambda b: b["start"]["return"].update(fuel=4),
                      lambda b: b["start"]["config"].update(fuel=7),
                      lambda b: b["record"]["events"][0].update(args=[True]),
                      lambda b: b["record"]["events"][1].update(actor="AX"),
                      lambda b: b["record"]["events"][4].update(args=["other"]),
                      lambda b: b["record"]["events"][5].update(draws=[]),
                      lambda b: b["record"]["events"].pop(),
                      lambda b: b.update(domain="AD/return-v1")):
            b = sample()
            patch(b)
            with self.assertRaises(ValueError):
                review(seal(b), expected=marker(b))
