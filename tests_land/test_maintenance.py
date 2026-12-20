import unittest

from land import maintenance as m, wear
from land.kernel import Session, replay
from tests_land.test_wear import stock, leg, table
from tests_land.test_workshop import config


class IntegratedStop(unittest.TestCase):
    def test_premature_column_lock(self):
        with self.assertRaises(ValueError):
            wear.stop({"x": stock(checked=1)}, [leg(weather="hot")], table(), lambda n: 1)

    def test_stop_distribution_and_attempts(self):
        for seed in range(24):
            h = Session(m, m.opening(
                side="AX", at="stop", weather="CLEAR",
                site=dict(kind="TEMP", support=True, fuel=20, stores=20, neutralized=False,
                          enemy_zone=False, occupied=False, damage=0, city=False),
                stocks={"A": stock(nation="DE", model="LIGHT"),
                        "B": stock(nation="IT", model="HEAVY")},
                legs=[leg(bp=16, weather="hot")], chart=table(), rules=config()), seed)
            initial = h.state
            while h.candidates("AX"):
                op, args = h.candidates("AX")[0]
                h.submit(str(h.version), h.version, "AX", op, args)
                self.assertLess(h.version, 15)
            s = h.state
            self.assertEqual(s["phase"], "DONE")
            self.assertEqual(sum(v["ready"] for v in s["stocks"].values()) +
                             sum(x["n"] for x in s["work"]["lots"] + s["work"]["returned"]), 10)
            self.assertEqual(replay(m, initial, seed, h.record()).state, s)
            self.assertTrue(all(e["actor"] == "AX" for e in h.record()["events"]))

    def test_no_damage_no_repair_window(self):
        h = Session(m, m.opening(side="CW", at="site", weather="CLEAR",
                    site=dict(kind="NONE", support=False, fuel=0, stores=0, neutralized=False,
                              enemy_zone=False, occupied=False, damage=0, city=False),
                    stocks={"T": stock(nation="CW", model="LIGHT")},
                    legs=[leg(bp=0)], chart=table(), rules=config()))
        h.submit("a", 0, "CW", "CHECK", [])
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.record()["cursor"], 0)
