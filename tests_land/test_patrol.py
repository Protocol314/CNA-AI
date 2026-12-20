import unittest
from land import patrol
from land.kernel import Session, replay
from tests_land.test_encounter import send


def fixture(*, defense="line", first="AX", survival=None, objective=None, recon=1, os=1):
    def row(side, at, kind):
        return dict(side=side, at=at, steps=3, kind=kind, cohesion=-1, designation="Blue",
                    battalion=True, motor=False, cpa=9, spent="0", training=False)
    units = dict(scout=row("AX", "a", "recon"), hidden=row("CW", "b", defense))
    cells = {k:dict(fuel=8, ammo=4, bombed=False, storm=False, zoc=[]) for k in ("a", "b")}
    rules = dict(range=3, source_limit=3, target_limit=3, cutoff=-4, ammo=2, fuel=4,
                 tolerance=1, recon_adjust=1, anti=False, close=False,
                 bonus_limit=4, collapse=-15, idle_gain=2, vacate_gain=2, static_cpa=5)
    tables = dict(faces=4, survival=[survival or [0, 0]]*5,
                  objective=[objective or [0, 0]]*4, recon=[[recon]*3]*4)
    return patrol.opening(units, cells, [["a", "b", ["recon", "light", "motor"]]], rules, tables,
                          active="AX", first=first, os=os)


def launch(s, points=1):
    h = Session(patrol, s, seed=4)
    send(h, "AX", "PATROL", "b", {"scout":points})
    return h


class Patrol(unittest.TestCase):
    def test_sealed_report_and_price(self):
        original = fixture()
        h = launch(original, 2)
        self.assertEqual(h.state["cells"]["a"]["fuel"], 0)
        self.assertNotIn("hidden", str(h.observe("AX")))
        with self.assertRaises(ValueError):
            send(h, "CW", "REPORT", "hidden", 8)
        send(h, "CW", "REPORT", "hidden", 2)
        view = h.observe("AX")
        self.assertEqual(view["reports"][0]["estimate"], 2)
        self.assertNotIn("hidden", str(view))
        self.assertNotIn("REPORT", str(h.candidates("CW")))
        send(h, "AX", "END")
        self.assertEqual(h.state["next"], ["III.F", "CW", 1])
        self.assertEqual(h.state["units"]["scout"]["cohesion"], -1)
        self.assertEqual(replay(patrol, original, 4, h.record()).state, h.state)

    def test_destroyed_patrol_still_inflicts_objective_loss(self):
        h = launch(fixture(survival=[1, 0], objective=[0, 1]))
        send(h, "AX", "LOSE", "scout")
        self.assertEqual(h.state["phase"], "OBJECTIVE")
        send(h, "CW", "LOSE", "hidden")
        self.assertFalse(h.state["reports"])
        self.assertEqual(h.state["units"]["hidden"]["steps"], 2)
        self.assertFalse(h.state["prisoners"])
        self.assertEqual(sum(d["accepted"] for e in h.record()["events"] for d in e["draws"]), 2)

    def test_noncombat_skips_survival(self):
        h = launch(fixture(defense="aa", survival=[1, 0], recon=0))
        self.assertEqual(h.state["phase"], "L")
        self.assertEqual(h.state["units"]["scout"]["steps"], 3)
        self.assertEqual(sum(d["accepted"] for e in h.record()["events"] for d in e["draws"]), 2)
        self.assertEqual(h.observe("AX")["empty"], ["b"])

    def test_shared_end_and_stage_clock(self):
        for os, next_node in enumerate(("IV", "V", "VI"), 1):
            s = fixture(first="CW", os=os)
            s["units"]["hidden"]["spent"] = "2"
            h = Session(patrol, s)
            send(h, "AX", "END")
            self.assertEqual(h.state["next"][0], next_node)
            self.assertEqual(h.state["units"]["scout"]["cohesion"], 0)
            self.assertEqual(h.state["units"]["hidden"]["cohesion"], -1)
            self.assertEqual(h.state["units"]["hidden"]["spent"], "0")

    def test_hq_excluded_and_captor_balance(self):
        s = fixture(objective=[0, 1])
        s["units"]["staff"] = s["units"]["hidden"] | dict(kind="hq", designation="Staff")
        h = launch(s)
        self.assertNotIn("staff", str(h.candidates("CW")))
        send(h, "CW", "REPORT", "hidden", 3)
        send(h, "CW", "LOSE", "hidden")
        self.assertEqual(h.state["prisoners"], [{"source":"hidden", "captor":"AX", "count":1}])

    def test_anti_or_close_participation_ends_patrol(self):
        for kind in ("anti", "close"):
            s = fixture()
            s["rules"][kind] = True
            self.assertEqual(Session(patrol, s).candidates("AX"), [["END", []]])

    def test_overloss_is_held_after_payment(self):
        h = launch(fixture(survival=[1, 1]))
        self.assertEqual(h.state["phase"], "BLOCKED")
        self.assertEqual(h.state["cells"]["a"]["ammo"], 2)
        self.assertEqual(h.candidates("AX"), [])

    def test_engineer_can_be_disclosed_with_combat_unit(self):
        s = fixture()
        s["units"]["e"] = s["units"]["hidden"] | dict(kind="engineer", designation="Relay")
        h = launch(s)
        send(h, "CW", "REPORT", "e", 3)
        self.assertEqual(h.observe("AX")["reports"][0]["kind"], "engineer")

    def test_dummy_is_indistinguishable_in_report(self):
        observations = []
        for kind in ("armor", "dummy"):
            s = fixture()
            s["units"]["t"] = s["units"]["hidden"] | dict(kind=kind, designation="Echo",
                                                            cover=3, motor=True)
            h = launch(s)
            send(h, "CW", "REPORT", "t", 3)
            observations.append(h.observe("AX"))
        self.assertEqual(*observations)
        with self.assertRaisesRegex(ValueError, "UNRESOLVED_AN_DUMMY"):
            Session(patrol, fixture(defense="dummy"))

    def test_multiple_patrols_cannot_reopen_source_limit(self):
        s = fixture(recon=0)
        s["cells"]["a"].update(ammo=100, fuel=100)
        s["rules"]["source_limit"] = 2
        h = launch(s)
        send(h, "AX", "PATROL", "b", {"scout":1})
        self.assertEqual(h.candidates("AX"), [["END", []]])
