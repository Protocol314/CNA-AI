import unittest
from land import works
from land.kernel import Session, replay
from tests_land.test_encounter import send


def worksite():
    site = dict(at="tile", terrain="clear", control=None, mine=False, fort=0, road="gap",
                rail="none", facility=False, dump=False, railhead=False,
                stores=20, water=8, ammo=11, fuel=8)
    workers = dict(a=dict(role="engineer", level="battalion", steps=4, side="CW", at="tile"),
                   i=dict(role="infantry", level="battalion", steps=5, side="CW", at="tile"))
    jobs = dict(wall=dict(at="tile", kind="fort", crew=["a", "i"]),
                road=dict(at="tile", kind="road", crew=["i"]),
                decoy=dict(at="tile", kind="dummy", crew=["a"]))
    rules = dict(durations=dict(fort=2, road=1, dummy=1),
                 supplies=dict(fort=dict(stores=5), road=dict(stores=2), dummy=dict(stores=1)),
                 infantry=4, road_span=2, rail_span=2, rail_team=3, fort_limit=3,
                 hot=3, banned=[], facility_cap=1)
    windows = [dict(weather={}, events={}) for _ in range(5)]
    return works.opening(workers, {"tile":site}, jobs, rules, windows, "CW", [8, 3])


def post(h, op, *args):
    send(h, "CW", op, *args)


class Construction(unittest.TestCase):
    def test_finish_next_organization(self):
        s = worksite()
        h = Session(works, s)
        post(h, "START", "wall")
        self.assertIn("a", h.state["locked"])
        post(h, "CLOSE")
        self.assertEqual(h.state["date"], [9, 1])
        post(h, "OPEN")
        post(h, "CONTINUE", "wall")
        post(h, "CLOSE")
        self.assertEqual(h.state["sites"]["tile"]["fort"], 0)
        post(h, "OPEN")
        self.assertEqual(h.state["sites"]["tile"]["fort"], 1)
        self.assertEqual(h.state["sites"]["tile"]["stores"], 15)
        self.assertFalse(h.state["locked"])
        self.assertEqual(replay(works, s, 0, h.record()).state, h.state)

    def test_interruption_consumes_stock_once(self):
        for flag in ("cp", "pin"):
            s = worksite()
            s["windows"][0]["events"] = {"a":{flag:1 if flag == "cp" else True}}
            h = Session(works, s)
            post(h, "START", "wall")
            post(h, "CLOSE")
            self.assertEqual(h.state["current"]["wall"]["progress"], 0)
            post(h, "OPEN")
            post(h, "CANCEL", "wall")
            self.assertEqual(h.state["sites"]["tile"]["stores"], 15)

    def test_rain_pauses_departure_resets(self):
        s = worksite()
        s["windows"][1]["weather"] = {"tile":"rain"}
        s["windows"][2].update(weather={"tile":"sand"}, events={"a":{"react":True, "left":True}})
        h = Session(works, s)
        post(h, "START", "wall")
        post(h, "CLOSE")
        post(h, "OPEN")
        post(h, "CONTINUE", "wall")
        post(h, "CLOSE")
        self.assertEqual(h.state["current"]["wall"]["progress"], 1)
        post(h, "OPEN")
        post(h, "CONTINUE", "wall")
        post(h, "CLOSE")
        self.assertFalse(h.state["current"])
        self.assertNotIn("a", h.state["workers"])

    def test_heat_and_conflicts(self):
        s = worksite()
        s["windows"][0]["weather"] = {"tile":"hot"}
        h = Session(works, s)
        post(h, "START", "wall")
        self.assertEqual(h.state["sites"]["tile"]["water"], 5)
        self.assertEqual(h.candidates("CW"), [["CLOSE", []]])
        s["sites"]["tile"]["water"] = 1
        self.assertEqual(Session(works, s).candidates("CW"), [["CLOSE", []]])

    def test_completed_road_cannot_be_built_twice(self):
        h = Session(works, worksite())
        post(h, "START", "road")
        post(h, "CLOSE")
        post(h, "OPEN")
        self.assertEqual(h.state["sites"]["tile"]["road"], "intact")
        self.assertNotIn(["START", ["road"]], h.candidates("CW"))

    def test_unresolved_recipe_and_restoration(self):
        s = worksite()
        s["rules"]["banned"] = ["fort"]
        h = Session(works, s)
        self.assertNotIn(["START", ["wall"]], h.candidates("CW"))
        post(h, "START", "road")
        with self.assertRaises(ValueError):
            Session(works, h.state)

    def test_dismantle_credit_is_typed_once(self):
        s = worksite()
        s["sites"]["tile"].update(facility=True, facility_damaged=True)
        s["jobs"] = {"remove":dict(kind="dismantle", crew=["a"], at="tile")}
        s["rules"]["supplies"]["dismantle"] = {}
        s["rules"]["durations"]["dismantle"] = 1
        for refund in (None, {"fort":77}, {"stores":-1, "fuel":0}):
            s["rules"]["returns"] = refund
            self.assertNotIn(["START", ["remove"]], Session(works, s).candidates("CW"))
        s["rules"]["returns"] = dict(stores=4, fuel=5)
        h = Session(works, s)
        post(h, "START", "remove")
        post(h, "CLOSE")
        post(h, "OPEN")
        site = h.state["sites"]["tile"]
        self.assertFalse(site["facility"] or site["facility_damaged"])
        self.assertEqual((site["stores"], site["fuel"]), (24, 13))
        self.assertNotIn(["START", ["remove"]], h.candidates("CW"))

    def test_later_event_cannot_reference_lost_worker(self):
        s = worksite()
        s["windows"][0]["events"]["a"] = dict(loss=4)
        s["windows"][1]["events"]["a"] = dict(pin=True)
        with self.assertRaisesRegex(ValueError, "AS_STALE"):
            Session(works, s)

    def test_major_repair_does_not_consume_temporary_quota(self):
        s = worksite()
        s["sites"]["tile"].update(terrain="city", facility=True, facility_major=True,
                                   facility_damaged=True, city_restored=True)
        s["sites"]["town"] = s["sites"]["tile"] | dict(at="town", facility=False,
                                facility_major=False, facility_damaged=False, terrain="village")
        s["workers"]["b"] = s["workers"]["a"] | dict(at="town")
        s["jobs"] = dict(big=dict(at="tile", crew=["a"], kind="facility"),
                         small=dict(at="town", crew=["b"], kind="facility"))
        for key in ("facility", "facility_repair"):
            s["rules"]["durations"][key] = 1
            s["rules"]["supplies"][key] = dict(fuel=1)
        h = Session(works, s)
        post(h, "START", "big")
        post(h, "START", "small")
        self.assertEqual(len(h.state["current"]), 2)
