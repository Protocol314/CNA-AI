import unittest

from land import salvage as engine
from land.kernel import Session, replay


GRAPH = [["road", "x", 2], ["back", "x", 1], ["x", "y", 3], ["y", "d", 2],
         ["y", "x", 3], ["x", "road", 2], ["road", "d", 6]]


def hit(os, side, location="road", **kwargs):
    return dict(os=os, side=side, mode="CONTACT", location=location, qualified=True,
                protected=[], blocked=[], reach=1) | kwargs


def fix(os, side, **kwargs):
    return dict(os=os, side=side, mode="SERVICE", depots=["d"], blocked=[],
                field=["x", "y"], budget=3, results=[1, 1]) | kwargs


def launch(*windows):
    return Session(engine, engine.opening(GRAPH, [["original", "AX", "x", 4]], list(windows)), 3)


def act(h, action, *args):
    side = h.state["windows"][h.state["i"]]["side"]
    h.submit("event" + str(h.version), h.version, side, action, list(args))


class Salvage(unittest.TestCase):
    def test_contact_cannot_be_waived_and_immediate_move_is_limited(self):
        h = launch(hit(1, "CW"), fix(1, "CW"), fix(2, "CW"))
        self.assertEqual(h.candidates("AX"), [])
        with self.assertRaises(ValueError):
            act(h, "PASS")
        with self.assertRaises(ValueError):
            act(h, "TAKE", 0, ["y", "d"])
        act(h, "TAKE", 0, ["y"])
        self.assertEqual(h.state["lots"][0]["owner"], "CW")
        self.assertEqual(h.candidates("CW"), [["END_TOW", []]])
        act(h, "END_TOW")
        self.assertEqual(h.candidates("CW"), [["END_REPAIR", []]])
        act(h, "END_REPAIR")
        act(h, "TOW", 0, 4, ["d"])
        self.assertEqual(h.state["lots"][0]["at"], "d")

    def test_success_survives_capture_and_recapture(self):
        h = launch(fix(1, "AX"), hit(1, "CW"), fix(1, "CW"),
                   hit(2, "AX", "back"), fix(2, "AX"))
        initial = h.state
        act(h, "END_TOW")
        act(h, "REPAIR", "x", "OWN")
        act(h, "END_REPAIR")
        act(h, "TAKE", 0, [])
        self.assertEqual(h.state["lots"][0]["qty"], 3)
        self.assertEqual(h.candidates("CW"), [["END_TOW", []]])
        act(h, "END_TOW")
        with self.assertRaises(ValueError):
            act(h, "REPAIR", "x", "ALL")
        act(h, "END_REPAIR")
        act(h, "TAKE", 0, [])
        act(h, "TOW", 0, 2, ["y"])
        act(h, "END_TOW")
        act(h, "REPAIR", "x", "OWN")
        act(h, "END_REPAIR")
        self.assertEqual([x["qty"] for x in h.state["lots"]], [0, 2])
        self.assertEqual([x["owner"] for x in h.state["released"]], ["AX", "AX"])
        self.assertEqual([x["to"] for x in h.state["captures"]], ["CW", "AX"])
        self.assertEqual(replay(engine, initial, 3, h.record()).state, h.state)

    def test_failed_attempt_cannot_be_repeated_after_capture(self):
        h = launch(fix(1, "AX", results=[0, 0]), hit(1, "CW"), fix(1, "CW"), fix(2, "CW"))
        act(h, "END_TOW")
        act(h, "REPAIR", "x", "OWN")
        act(h, "END_REPAIR")
        act(h, "TAKE", 0, [])
        act(h, "END_TOW")
        self.assertEqual(h.candidates("CW"), [["END_REPAIR", []]])
        act(h, "END_REPAIR")
        act(h, "END_TOW")
        act(h, "REPAIR", "x", "ALL")
        self.assertEqual(h.state["released"][0]["owner"], "CW")
        self.assertEqual(h.state["lots"][0]["qty"], 3)

    def test_tow_same_os_and_repeated_partial_tows(self):
        h = launch(fix(1, "AX"), fix(2, "AX"), fix(3, "AX", field=["d"]))
        for n in (0, True, 5):
            with self.assertRaises(ValueError):
                act(h, "TOW", 0, n, ["y"])
        act(h, "TOW", 0, 2, ["y"])
        self.assertNotIn(["TOW", [1, 1, ["d"]]], h.candidates("AX"))
        act(h, "END_TOW")
        self.assertNotIn(["REPAIR", ["y", "OWN"]], h.candidates("AX"))
        act(h, "END_REPAIR")
        act(h, "TOW", 1, 2, ["d"])
        self.assertEqual(h.state["tows"][1]["cp"], 2)
        act(h, "END_TOW")
        act(h, "END_REPAIR")
        act(h, "END_TOW")
        act(h, "REPAIR", "d", "OWN")
        self.assertEqual(h.state["lots"][1]["qty"], 1)

    def test_only_authorized_contacts(self):
        for options in [dict(qualified=False), dict(protected=["x"]), dict(location="d")]:
            h = launch(hit(1, "CW", **options))
            self.assertEqual(h.candidates("CW"), [["PASS", []]])
            act(h, "PASS")
            self.assertEqual(h.state["lots"][0]["owner"], "AX")

    def test_monotone_windows(self):
        for orders in [(fix(2, "AX"), fix(1, "CW")), (fix(1, "AX"), fix(1, "AX"))]:
            with self.assertRaises(ValueError):
                launch(*orders)

    def test_duplicate_edges_fail_before_any_orders(self):
        with self.assertRaises(ValueError):
            engine.opening(GRAPH + GRAPH[:1], [["one", "AX", "x", 1]], [fix(1, "AX")])

    def test_wrong_movement_or_quantity_never_published(self):
        h = launch(fix(1, "AX"))
        before = h.record()
        for bad in [("TOW", 0, 4, ["road"]), ("TOW", True, 3, ["y"]), ("REPAIR", "x", "OWN")]:
            with self.assertRaises(ValueError):
                act(h, *bad)
        self.assertEqual(before, h.record())

    def test_recover_lock_from_history(self):
        h = launch(fix(1, "AX"), hit(1, "CW"), fix(1, "CW"))
        act(h, "TOW", 0, 1, ["y"])
        act(h, "END_TOW")
        act(h, "REPAIR", "x", "OWN")
        act(h, "END_REPAIR")
        act(h, "TAKE", 0, [])
        for i, key in [(0, "attempted"), (1, "moved")]:
            fake = h.state
            fake["lots"][i][key] = 0
            with self.assertRaises(ValueError):
                Session(engine, fake)

    def test_no_second_free_transfer_same_os(self):
        h = launch(fix(1, "AX"), hit(1, "CW", "x"))
        act(h, "TOW", 0, 4, ["y"])
        act(h, "END_TOW")
        act(h, "END_REPAIR")
        self.assertEqual(h.candidates("CW"), [["TAKE", [0, []]]])
