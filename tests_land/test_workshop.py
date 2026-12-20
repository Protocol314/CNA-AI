import unittest
from land.kernel import Session, replay
from land import workshop as w


def config(**options):
    rates = dict(faces=4, no_single=15, correction=[0, 2, 3], price=[2, 1],
                 single_rows={"TEMP": [3], "MAJOR": [5], "TANK": [3], "GUN": [3]},
                 tank_fuel=2, size={"LIGHT": 1, "MEDIUM": 1, "HEAVY": 3},
                 field=dict(TRUCK=[3, 2, 1, 0], RECCE=[1, 0, 0, 0],
                            TANK=[80, 50, 15, 0], GUN=[70, 60, 15, 0]),
                 TEMP=[65, 40, 15, 0, 0, 0, 0], MAJOR=[90, 70, 50, 30, 15, 0, 0])
    return rates | options


def lot(nation="DE", family="TRUCK", kind="LIGHT", n=3, **changes):
    return dict(nation=nation, family=family, kind=kind, n=n, at="site", owner="AX",
                towed=False, attempted=False) | changes


def scenario(lots=None, rules=None, **changes):
    site = dict(kind="TEMP", city=False, damage=0, neutralized=False, support=True,
                enemy_zone=False, occupied=False, fuel=10, stores=7)
    options = dict(side="AX", weather="CLEAR", site=site, at="site", lots=lots or [lot()],
                   rules=rules or config())
    for key in changes:
        (site if key in site else options)[key] = changes[key]
    return Session(w, w.opening(**options), seed=71)


def play(h, *actions):
    for action in actions:
        h.submit(f"n{h.version}", h.version, h.state["side"], *action)


class Workshop(unittest.TestCase):
    def test_categories_and_custody(self):
        lots = [lot(), lot("IT"), lot("CW"), lot(kind="MEDIUM"), lot("DE", "TANK", "type1"),
                lot("DE", "TANK", "type2"), lot("DE", owner="CW"), lot(towed=True),
                lot(attempted=True), lot(at="far")]
        h = scenario(lots)
        self.assertEqual(w.groups(h.state), [[0, 3], [1], [2], [4], [5]])
        for item in lots:
            item["owner"] = "CW"
        self.assertEqual(w.groups(scenario(lots, side="CW").state), [[0, 1, 2, 3, 6], [4], [5]])

    def test_field_options_cannot_count_heavy_as_light(self):
        h = scenario([lot(n=4), lot(kind="HEAVY", n=2)], kind="NONE")
        initial = h.state
        play(h, ("TRY", ["FIELD", 0, 6]))
        roll = h.state["pending"]["adjusted"]
        capacity = config()["field"]["TRUCK"][roll-1]
        expected = [[a, b] for a in range(5) for b in range(3)
                    if a + 3*b == capacity]
        self.assertCountEqual([args for op, args in h.candidates("AX")], expected)
        play(h, ("RELEASE", expected[0]))
        self.assertEqual(h.state["site"]["fuel"], 10)
        self.assertEqual(replay(w, initial, 71, h.record()).state, h.state)

    def test_tank_field_prepay_and_no_retry(self):
        h = scenario([lot("CW", "TANK", "type1", 4)], fuel=5, kind="NONE")
        self.assertNotIn(["TRY", ["FIELD", 0, 3]], h.candidates("AX"))
        play(h, ("TRY", ["FIELD", 0, 2]))
        self.assertEqual(h.state["site"]["fuel"], 1)
        self.assertEqual(h.state["site"]["stores"], 7)
        play(h, h.candidates("AX")[0])
        self.assertEqual(h.candidates("AX"), [["FINISH", []]])

    def test_weather_damage_and_sites(self):
        for weather in ["RAIN", "SAND"]:
            self.assertEqual(scenario(weather=weather).candidates("AX"), [["FINISH", []]])
            m = scenario(kind="MAJOR", weather=weather)
            self.assertEqual({args[0] for op, args in m.candidates("AX") if args}, {"MAJOR"})
        self.assertEqual(scenario(neutralized=True, support=False).candidates("AX"), [["FINISH", []]])
        self.assertEqual(scenario(enemy_zone=True).candidates("AX"), [["FINISH", []]])
        self.assertIn(["TRY", ["TEMP", 0, 1]], scenario(enemy_zone=True, city=True).candidates("AX"))
        self.assertEqual(scenario(occupied=True, kind="MAJOR").candidates("AX"), [["FINISH", []]])

    def test_adjustment_zero_and_prepaid_failure(self):
        h = scenario(city=True, damage=2, rules=config(TEMP=[0]*7, single_rows={}))
        play(h, ("TRY", ["TEMP", 0, 3]))
        s = h.state
        self.assertEqual(s["pending"]["adjusted"], s["pending"]["die"] + 3)
        play(h, ("RELEASE", [0]))
        self.assertEqual((h.state["site"]["fuel"], h.state["site"]["stores"]), (4, 4))
        self.assertEqual(h.state["lots"][0]["n"], 3)
        self.assertEqual(h.state["returned"], [])
        self.assertEqual(h.record()["cursor"], 1)

    def test_percentage_boundaries(self):
        for n in range(1, 61):
            for rate in range(101):
                expected = 0 if (n, rate) == (1, 15) else -(-n*rate // 100)
                self.assertEqual(w.percentage(n, rate, 15), expected)

    def test_only_marked_cells_trigger_single_exception(self):
        r = config(TEMP=[15]*7, MAJOR=[15]*7, single_rows={"TEMP": list(range(1, 8))})
        for mode, n in (("TEMP", 0), ("MAJOR", 1)):
            h = scenario([lot("DE", "TANK", "toy", 1)], rules=r, kind=mode, city=True, damage=2)
            play(h, ("TRY", [mode, 0, 1]))
            self.assertEqual(h.state["pending"]["capacity"], n)

    def test_no_free_repair_or_faked_quantity(self):
        h = scenario(support=False, fuel=3)
        for op in [("TRY", ["TEMP", 0, 2]), ("TRY", ["FIELD", 0, 1]), ("RELEASE", [5])]:
            with self.assertRaises(ValueError):
                play(h, op)
        play(h, ("TRY", ["TEMP", 0, 1]))
        before = h.record()
        with self.assertRaises(ValueError):
            play(h, ("RELEASE", [3]))
        self.assertEqual(before, h.record())

    def test_table_validation(self):
        for args in [dict(TEMP=[True]*7), dict(no_single=101), dict(correction=[1, 3]),
                     dict(single_rows={"TEMP": [1]}),
                     dict(MAJOR=[12, 33, 55, 77])]:
            with self.assertRaises(ValueError):
                scenario(rules=config(**args))

    def test_pending_must_match_die_and_quoted_cost(self):
        h = scenario()
        play(h, ("TRY", ["TEMP", 0, 1]))
        for key, value in (("capacity", 3), ("adjusted", 99), ("die", 0), ("ids", [])):
            s = h.state
            s["pending"][key] = value
            with self.assertRaises(ValueError):
                Session(w, s)

    def test_bounded_distribution_precedes_roll(self):
        with self.assertRaisesRegex(ValueError, "UNRESOLVED_AF_DISTRIBUTION"):
            scenario([lot(n=2) for _ in range(24)])
