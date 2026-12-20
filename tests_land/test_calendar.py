import unittest
from land import calendar as c, refit
from land.kernel import Session, replay
from tests_land.test_refit import stage
from tests_land.test_encounter import send


def event(key, time, kind, subject, **kw):
    return dict(id=key, at=time, kind=kind, subject=subject, side="CW", approved=True,
                exclusions=[], inherit_members=False) | kw


def draft():
    def row(status, here="", steps=6):
        return dict(side="CW", status=status, at=here, steps=steps, maximum=9,
                    kind="tank", weight=2)
    units = dict(A=row("reserve"), B=row("live", "West"), C=row("reserve"),
                 X=row("reserve") | dict(side="AX"))
    events = [event("start", [2, 1], "arrive", "A", sites=["West", "East"]),
              event("supply", [2, 2], "stock", "B", category="tank", count=3, weight=1, sites=["East"]),
              event("w", [3, 1], "withdraw", "A", substitutes=[]),
              event("r", [4, 3], "return", "A", previous="w", sites=["East", "West"]),
              event("x", [4, 3], "arrive", "X", side="AX", sites=["Port"])]
    return c.opening(units, events, {"East":3, "West":5, "Port":5}, ["West"], [2, 3])


class Calendar(unittest.TestCase):
    def test_return_only_after_verified_departure(self):
        s = draft()
        h = Session(c, s)
        send(h, "CW", "ENTER", "West")
        send(h, "CW", "DELIVER", "East")
        send(h, "CW", "WITHDRAW", "A")
        self.assertEqual(h.state["units"]["A"]["status"], "off")
        send(h, "CW", "ENTER", "East")
        send(h, "AX", "ENTER", "Port")
        self.assertEqual(h.state["phase"], "DONE")
        self.assertEqual(h.state["units"]["A"]["status"], "live")
        self.assertEqual(len(h.state["units"]), 4)
        self.assertEqual(h.state["points"]["supply"]["count"], 3)
        self.assertFalse(h.state["points"]["supply"]["trained"])
        self.assertEqual(replay(c, s, 0, h.record()).state, h.state)

    def test_missing_deadline_is_not_return_authority(self):
        h = Session(c, draft())
        send(h, "CW", "ENTER", "East")
        send(h, "CW", "DELIVER", "East")
        send(h, "CW", "MISS")
        self.assertEqual(h.state["units"]["A"]["status"], "lost")
        self.assertEqual(h.candidates("CW"), [["NO_RETURN", []]])
        send(h, "CW", "NO_RETURN")
        self.assertEqual(h.state["units"]["A"]["status"], "lost")

    def test_substitute_does_not_restore_other_id(self):
        s = draft()
        s["units"]["A"]["steps"] = 5
        s["events"][2]["substitutes"] = ["B"]
        h = Session(c, s)
        send(h, "CW", "ENTER", "West")
        send(h, "CW", "DELIVER", "East")
        self.assertEqual(h.candidates("CW"), [["WITHDRAW", ["B"]]])
        send(h, "CW", "WITHDRAW", "B")
        self.assertEqual(h.candidates("CW"), [["RETARGET", ["supply", "A"]]])
        send(h, "CW", "RETARGET", "supply", "A")
        self.assertEqual(h.candidates("CW"), [["HOLD", []]])
        send(h, "CW", "HOLD")
        self.assertEqual(h.state["phase"], "BLOCKED")

    def test_no_space_and_no_inference(self):
        s = draft()
        s["limits"]["West"] = 2
        h = Session(c, s)
        self.assertEqual(h.candidates("CW"), [["ENTER", ["East"]]])
        self.assertEqual(h.candidates("AX"), [])
        s["events"][0]["approved"] = False
        self.assertEqual(Session(c, s).candidates("CW"), [["HOLD", []]])

    def test_reject_invalid_predecessor_or_duplicate_id(self):
        for change in (dict(previous="start"), dict(previous="r"), dict(id="w")):
            s = draft()
            s["events"][3].update(change)
            with self.assertRaises(ValueError):
                Session(c, s)

    def test_integration_no_cyclic_attachment_or_overdrawn_stock(self):
        s = stage()
        s["units"]["h"]["attached"] = "a"
        with self.assertRaises(ValueError):
            Session(refit, s)
        s = stage()
        s["points"]["r"]["spent"] = "500"
        self.assertEqual(Session(refit, s).candidates("CW"), [["HOLD", []]])
        s["units"]["a"]["withdrawn"] = True
        s["units"]["b"]["cpa"] = 900
        self.assertEqual(Session(refit, s).candidates("CW"), [["HOLD", []]])

    def test_supply_stock_controls_entry_and_category(self):
        s = draft()
        s["events"] = s["events"][1:2] + [s["events"][-1]]
        s["events"][-1]["sites"] = ["East"]
        h = Session(c, s)
        send(h, "CW", "DELIVER", "East")
        self.assertEqual(h.candidates("AX"), [["HOLD", []]])
        s["events"][0]["category"] = "gun"
        with self.assertRaisesRegex(ValueError, "AQ_STOCK"):
            Session(c, s)
