import unittest

from land import minefield as mf, works, gunnery
from land.kernel import Session, replay
from tests_land.test_terrain import catalog
from tests_land.test_works import worksite, post
from tests_land.test_encounter import send


def setup(dummy=False, owner="CW", **changes):
    ground = dict(at="tile", terrain="clear", mine=True, decoy=dummy, mine_owner=owner, fort=0)
    unit = dict(pool="foot", steps=2, engineer=False, cpa=7, limit=15)
    rules = dict(catalog(), mine={"friendly":[2, 3], "friendly_engineer":[0, 0],
                                  "enemy":[5, "CPA"]}, mine_bp=[1, 3], hit=3)
    cfg = dict(ground=ground, side="AX", entrants={"a":unit, "b":unit}, rules=rules)
    return mf.opening(**(cfg | changes))


def enter(h, unit):
    send(h, "AX", "ENTER", unit)


class Fields(unittest.TestCase):
    def test_first_entry_reveals_later_unit_still_pays(self):
        state = setup(True)
        h = Session(mf, state)
        real = Session(mf, setup())
        self.assertEqual(h.observe("AX"), real.observe("AX"))
        self.assertEqual(h.candidates("AX"), real.candidates("AX"))
        self.assertNotIn("decoy", h.observe("AX"))
        self.assertTrue(h.observe("CW")["decoy"])
        enter(h, "a")
        self.assertTrue(h.observe("AX")["decoy"])
        self.assertNotIn(["ENTER", ["a"]], h.candidates("AX"))
        enter(h, "b")
        self.assertEqual([v["cp"] for v in h.state["moved"].values()], ["8", "8"])
        send(h, "AX", "END")
        self.assertFalse(h.state["ground"]["mine"])
        self.assertEqual(replay(mf, state, 0, h.record()).state, h.state)

    def test_completed_work_becomes_marker(self):
        h = Session(works, worksite())
        post(h, "START", "decoy")
        post(h, "CLOSE")
        post(h, "OPEN")
        x = Session(mf, setup(ground=h.state["sites"]["tile"]))
        send(x, "AX", "END")
        self.assertTrue(x.state["ground"]["mine"])
        self.assertNotIn("decoy", x.observe("AX"))

    def test_separate_vehicle_exposure_and_loss(self):
        u = dict(pool="tank", steps=1, engineer=False, cpa=7, limit=12)
        state = setup(entrants={"t":u, "p":dict(u, pool="trucks")})
        outcomes = set()
        for seed in range(20):
            h = Session(mf, state, seed)
            enter(h, "t")
            enter(h, "p")
            t = h.state["moved"]["t"]
            self.assertEqual((t["cp"], t["bp"]), ("12", "10"))
            self.assertEqual(t["steps"], int(t["die"] < 3))
            outcomes.add(t["steps"])
            self.assertEqual(replay(mf, state, seed, h.record()).state, h.state)
        self.assertEqual(outcomes, {0, 1})
        with self.assertRaisesRegex(ValueError, "AT_POOL"):
            Session(mf, setup(entrants={k:dict(u, pool="trucks") for k in "xy"}))

    def test_motor_decoy_held_and_reentry_forbidden(self):
        u = dict(pool="mounted", steps=3, engineer=False, cpa=4, limit=11)
        h = Session(mf, setup(True, entrants={"x":u}))
        enter(h, "x")
        self.assertTrue(h.state["hold"].startswith("UNRESOLVED"))
        self.assertEqual(h.candidates("AX"), [])
        self.assertEqual(h.record()["cursor"], 0)
        with self.assertRaises(ValueError):
            Session(mf, h.state)

    def test_escort_conflict_limit_and_release(self):
        u = dict(pool="foot", steps=3, engineer=True, cpa=6, limit=3)
        e = {"a":u, "b":dict(u, engineer=False)}
        self.assertEqual(Session(mf, setup(entrants=e)).candidates("AX"), [["END", []]])
        h = Session(mf, setup(owner="AX", entrants=e))
        enter(h, "a")
        self.assertEqual(h.state["moved"]["a"]["cp"], "3")
        self.assertNotIn(["ENTER", ["b"]], h.candidates("AX"))

    def test_clear_requires_whole_stationary_interval(self):
        for owner in ("AX", "CW"):
            g = setup(owner=owner)["ground"]
            facts = dict(engineer=True, began="tile", ended="tile", stayed=True, spent=0)
            for changes in (dict(engineer=False), dict(began="elsewhere"),
                            dict(ended="elsewhere"), dict(stayed=False), dict(spent="1/7")):
                with self.assertRaises(ValueError):
                    mf.clear(g, **(facts | changes))
            self.assertFalse(mf.clear(g, **facts)["mine"])
            self.assertTrue(g["mine"])

    def test_identification_handoff_and_ownership(self):
        s = setup()
        h = Session(mf, s)
        self.assertFalse(h.state["ground"]["known"])
        enter(h, "a")
        self.assertTrue(h.state["ground"]["known"])
        other = Session(mf, setup(ground=h.state["ground"]))
        self.assertFalse(other.observe("AX")["decoy"])
        for change in (dict(side="CW"), dict(steps=True)):
            with self.assertRaises(ValueError):
                setup(entrants={"x":dict(s["entrants"]["a"], **change)})

    def test_shift_columns_independent_of_dice(self):
        from tests_land.test_gunnery import armor, guns
        self.assertEqual(gunnery.anti(armor(), 8, [3, 2], False, shift=-50),
                         gunnery.anti(armor(), 1, [3, 2], False))
        self.assertEqual(gunnery.anti(armor(), 12, [3, 2], True, shift=-1), 4)
        self.assertEqual(gunnery.barrage(guns(), 28, [3, 2], shift=-50), "NONE")
        self.assertEqual(gunnery.barrage(guns(), 28, [1, 2], shift=-1), "NONE")
