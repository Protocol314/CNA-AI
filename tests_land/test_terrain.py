from fractions import Fraction
import unittest
from land import terrain as t
from land.kernel import Session, replay


def catalog():
    return dict(terrain={land: [3, 5, 7, 11] for land in
                         ("clear", "salt", "delta", "desert", "city", "rough", "swamp")},
                crossing={"ridge": [3, 7, 5], "wadi": [2, 6, 8], "major": [7, None, None],
                          "minor": [2, 7, 3], "cliff_up": [5, None, None], "cliff_down": [2, 8, 9]},
                road=[2, "2/5", "4/5"], track_factor="1/3", dev_d10=True, sand_factor=3,
                desert_excluded=["light_truck"], salt_allowed=["recon"], rain_wadi=5)


def price(weather="normal", dest="clear", edge="", link="", motor=True, kind="line", pick=None):
    return t.quote(catalog(), "CW", kind, motor, "clear", dest, edge, link,
                   link if pick is None else pick, weather)


def route(**changes):
    cfg = dict(side="AX", kind="line", motor=True, at="a", limit=6, rules=catalog(),
               cells={"a": "clear", "b": "rough", "c": "salt"},
               edges=[["a", "b", "", "road", "normal"], ["b", "c", "", "track", "sand"]])
    return Session(t, t.opening(**(cfg | changes)))


class Terrain(unittest.TestCase):
    def test_track_road_and_crossings(self):
        self.assertEqual(price(edge="ridge", link="road"), (Fraction(2, 5), Fraction(4, 5)))
        self.assertEqual(price(edge="ridge", link="road", pick=""), (12, 12))
        self.assertEqual(price(edge="ridge", link="track"), (4, 4))
        self.assertEqual(price(edge="cliff_down", link="track"), (Fraction(29, 3), Fraction(34, 3)))
        with self.assertRaises(ValueError):
            price(edge="cliff_up", link="track")

    def test_weather_does_not_turn_roads_into_physical_tracks(self):
        self.assertEqual(price("rain", link="road"), price(link="track"))
        self.assertEqual(price("rain", "delta", link="road"), price(link="track"))
        for way in ["", "track"]:
            with self.assertRaises(ValueError):
                price("rain", "delta", link=way)
            with self.assertRaises(ValueError):
                price("rain", edge="minor", link=way, motor=False)
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            price("rain", edge="wadi", link="road")
        self.assertEqual(price("sand", "delta"), price())
        self.assertEqual(price("sand", edge="ridge"), (36, 12))
        self.assertEqual(price("hot"), price())

    def test_salt_and_desert(self):
        self.assertEqual(price(dest="salt", kind="recon"), (5, 7))
        self.assertEqual(price(dest="salt", link="track"), price(link="track"))
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            price(dest="salt", link="road")
        with self.assertRaises(ValueError):
            price(dest="desert", link="track", kind="light_truck")

    def test_journey_conserves_fractional_costs(self):
        h = route()
        initial = h.state
        for i, (op, args) in enumerate([("STEP", ["b", "road"]), ("STEP", ["c", "track"]), ("STOP", [])]):
            h.submit(str(i), i, "AX", op, args)
        self.assertEqual((h.state["spent"], h.state["bp"]), ("27/5", "47/15"))
        self.assertEqual(h.state["legs"][-1]["cp"], "5")
        self.assertEqual(replay(t, initial, 0, h.record()).state, h.state)
        forged = h.state
        forged["bp"] = "1"
        with self.assertRaises(ValueError):
            Session(t, forged)

    def test_unverified_direction_and_delta_start(self):
        h = route(delta_hold=True, cells={"a": "delta", "b": "rough", "c": "salt"})
        self.assertEqual(h.candidates("AX"), [["STOP", []]])
        h = route(edges=[["a", "b", "", "road", "normal"]], at="b")
        self.assertEqual(h.candidates("AX"), [["STOP", []]])

    def test_boundary_and_route_selection(self):
        h = route(limit=5)
        h.submit("1", 0, "AX", "STEP", ["b", "road"])
        self.assertEqual(h.candidates("AX"), [["STOP", []]])
        with self.assertRaises(ValueError):
            h.submit("2", 1, "AX", "STEP", ["c", "road"])

    def test_malformed_wet_quote_and_restore(self):
        for invalid in (None, [], [1]):
            r = catalog()
            r["terrain"]["rough"] = invalid
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                t.quote(r, "AX", "line", True, "clear", "rough", "", "road", "road", "rain")
        with self.assertRaises(ValueError):
            Session(t, route().state | {"legs": {}})
        r = catalog()
        r["terrain"]["phantom"] = [1, 1, 1, 1]
        with self.assertRaises(ValueError):
            t.quote(r, "CW", "line", True, "clear", "phantom", "", "", "", "hot")

    def test_mixed_heat_blocked_before_wear(self):
        h = route(edges=[["a", "b", "", "road", "hot"], ["b", "c", "", "track", "sand"]])
        h.submit("leg", 0, "AX", "STEP", ["b", "road"])
        self.assertEqual(h.candidates("AX"), [["STOP", []]])
