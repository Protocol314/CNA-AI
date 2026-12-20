import unittest

from land import weather as w, terrain
from land.kernel import Session, replay
from tests_land.test_terrain import catalog
from tests_land.test_encounter import send


def table():
    return dict(faces=3, zones=["BC", "DE", "AB"], water=3, loss=15,
                weather=dict(warm=dict(normal=[11, 13], hot=[21, 22], sand=[23, 32], rain=[33, 33]),
                             wet=dict(rain=[11, 33])),
                seasons=dict(warm=[[1, 2]], wet=[[3, 4]]))


def cells():
    base = dict(section="E", kind="land", water=20, fuel=10, well=3, capacity=7,
                carried=15, consumed=10)
    return {k:dict(base, kind=k) for k in ("land", "delta", "sea", "coast", "outside", "air_base")}


def state(**options):
    r = table()
    ctx = dict(date=[1, 3], initiative="AX", rules=r, sites=cells(), calendar=r["seasons"])
    return w.opening(**(ctx | options))


class Weather(unittest.TestCase):
    def test_calendar_gap_disagreement_override(self):
        for date, cal in [([3, 1], {"warm":[[1, 3]]}), ([111, 1], {}),
                          ([1, 1], {"warm":[[1, 1]], "wet":[[1, 2]]})]:
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                state(date=date, calendar=cal)
        s = state(date=[111, 1], calendar=None, dev_season="warm")
        self.assertEqual(s["mode"], "DEV_ROW")
        with self.assertRaises(ValueError):
            state(date=[112, 1], dev_season="warm")

    def test_lookup_ranges_and_ambiguity(self):
        self.assertEqual(w.read(table(), "warm", [2, 3]), "sand")
        self.assertEqual(w.read(table(), "warm", [3, 3]), "rain")
        for value in ([1, 4], [False, 1], [0, 0]):
            with self.assertRaises(ValueError):
                w.read(table(), "wet", value)
        for lo in (11, 22):
            rules = table()
            rules["weather"]["warm"]["hot"][0] = lo
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                state(rules=rules)

    def test_local_exceptions(self):
        for typ in ("rain", "sand", "hot", "normal"):
            values = {k:w.localize(typ, "DE", c) for k, c in cells().items()}
            self.assertEqual(values["outside"], "normal")
            self.assertEqual(values["coast"], typ)
            self.assertEqual(values["air_base"], typ)
            for k in ("sea", "delta"):
                self.assertEqual(values[k], "normal" if typ == "sand" else typ)
        self.assertEqual(w.localize("rain", "AB", cells()["land"]), "normal")

    def test_draws_announcement_once_and_replay(self):
        outcomes = set()
        s = state()
        for seed in range(50):
            h = Session(w, s, seed)
            self.assertEqual(h.candidates("CW"), [])
            send(h, "AX", "DETERMINE")
            x = h.state
            outcomes.add(x["weather"])
            self.assertFalse(h.candidates("AX"))
            self.assertEqual(len(x["dice"]), 2+int(x["weather"] in ("rain", "sand")))
            self.assertEqual(h.observe("CW"), h.observe("AX"))
            self.assertNotIn("sites", h.observe("CW"))
            self.assertEqual(replay(w, s, seed, h.record()).state, x)
            with self.assertRaises(ValueError):
                Session(w, x)
            if x["weather"] == "hot":
                cell = x["sites"]["land"]
                self.assertEqual((cell["water"], cell["fuel"], cell["well"]), ("17", "17/2", 3))
                self.assertEqual((cell["carried"], cell["consumed"]), (15, 10))
                self.assertEqual(cell["demand"], 3)
        self.assertEqual(outcomes, {"rain", "sand", "hot", "normal"})

    def test_rain_replenishes_well_and_applies_route_rules(self):
        for seed in range(20):
            h = Session(w, state(date=[3, 2]), seed)
            send(h, "AX", "DETERMINE")
            cell = h.state["sites"]["land"]
            if cell["weather"] == "rain":
                self.assertEqual(cell["well"], 7)
                self.assertFalse(cell["construction"])
                with self.assertRaisesRegex(ValueError, "RAIN_WADI"):
                    terrain.quote(catalog(), "CW", "line", True, "clear", "clear",
                                  "wadi", "", "", cell["weather"])
                return
        self.fail("missing location")
