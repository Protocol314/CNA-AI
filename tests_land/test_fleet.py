"""Invented fleet counters, voyages and exposure windows."""
from copy import deepcopy
from fractions import Fraction
import unittest

from land import fleet
from land.kernel import Session, replay


def ship(**patch):
    return dict(gun=8, maximum=8, aa=13, heavy=True) | patch


def start(**patch):
    sea = {"bay":dict(distance=18, coastal=True, adjacent=["hill"]),
           "blue":dict(distance=5, coastal=False, adjacent=[]),
           "far":dict(distance=19, coastal=True, adjacent=[])}
    rules = dict(range=18, sea_limit=2, recovery=3, barrage_wait=2,
                 away_limit=1, repair_period=3, far_divisor=4)
    args = dict(ships={"s":ship()}, sea=sea, rules=rules)
    return fleet.opening(**(args | patch))


def play(h, order, *args):
    h.submit("f" + str(h.version), h.version, "CW", order, list(args))


def rest(h):
    play(h, "ASSIGN", "s", "HOME")
    play(h, "END_FLEET")


class FleetTest(unittest.TestCase):
    def test_sortie_barrage_and_replay(self):
        initial = start(stages=5)
        h = Session(fleet, initial)
        self.assertNotIn(["ASSIGN", ["s", "far"]], h.candidates("CW"))
        self.assertNotIn("hits", h.observe("CW"))
        self.assertEqual(h.candidates("AX"), [])
        play(h, "ASSIGN", "s", "bay")
        play(h, "BARRAGE", "s", "hill")
        self.assertEqual(h.state["shots"][0]["strength"], "2")
        self.assertEqual(h.candidates("CW"), [["END_FLEET", []]])
        play(h, "END_FLEET")
        for stage in range(3):
            self.assertNotIn(["ASSIGN", ["s", "bay"]], h.candidates("CW"))
            if stage < 2:
                self.assertEqual(h.candidates("CW"), [["ASSIGN", ["s", "HOME"]]])
            rest(h)
        play(h, "ASSIGN", "s", "blue")
        play(h, "END_FLEET")
        self.assertTrue(h.state["done"])
        self.assertEqual(replay(fleet, initial, 0, h.record()).state, h.state)

    def test_debt_and_consecutive_limit(self):
        h = Session(fleet, start(stages=4))
        for _ in range(2):
            play(h, "ASSIGN", "s", "blue")
            play(h, "END_FLEET")
        self.assertEqual(h.state["ships"]["s"]["debt"], 6)
        self.assertNotIn(["ASSIGN", ["s", "bay"]], h.candidates("CW"))
        rest(h)
        self.assertEqual(h.state["ships"]["s"]["debt"], 5)

    def test_transfer_is_not_refit_and_remote_port_limit(self):
        h = Session(fleet, start(stages=2, ships={"s":ship(), "n":ship()}))
        play(h, "ASSIGN", "s", "AWAY")
        self.assertNotIn(["ASSIGN", ["n", "AWAY"]], h.candidates("CW"))
        play(h, "ASSIGN", "n", "bay")
        play(h, "END_FLEET")
        self.assertNotIn(["ASSIGN", ["s", "bay"]], h.candidates("CW"))
        self.assertEqual(h.state["ships"]["s"]["debt"], 0)

    def test_exact_aa_damaged_force_and_sinking(self):
        hits = [dict(stage=1, at="bay", ship="s", kind="air", damage=3),
                dict(stage=2, at="bay", ship="s", kind="coast", damage=12)]
        h = Session(fleet, start(stages=2, hits=hits, ships={"s":ship(heavy=False)}))
        play(h, "ASSIGN", "s", "bay")
        self.assertEqual(fleet.aa(h.state["ships"]["s"]), Fraction(65, 8))
        self.assertNotIn(["BARRAGE", ["s", "hill"]], h.candidates("CW"))
        play(h, "END_FLEET")
        play(h, "ASSIGN", "s", "bay")
        self.assertEqual(fleet.aa(h.state["ships"]["s"]), 0)
        self.assertEqual(h.candidates("CW"), [["END_FLEET", []]])
        play(h, "END_FLEET")

    def test_repair_threshold_and_interruption(self):
        h = Session(fleet, start(stages=7, ships={"s":ship(gun=3)}))
        for _ in range(3):
            rest(h)
        self.assertEqual(h.state["ships"]["s"]["gun"], 4)
        self.assertNotIn(["ASSIGN", ["s", "bay"]], h.candidates("CW"))
        for _ in range(3):
            rest(h)
        self.assertIn(["ASSIGN", ["s", "bay"]], h.candidates("CW"))
        h = Session(fleet, start(stages=2, ships={"s":ship(gun=6)}))
        rest(h)
        play(h, "ASSIGN", "s", "bay")
        self.assertEqual(h.state["ships"]["s"]["progress"], 0)

    def test_rejected_orders_and_invalid_input(self):
        h = Session(fleet, start())
        log = deepcopy(h.record())
        with self.assertRaises(ValueError):
            play(h, "BARRAGE", "s", "hill")
        self.assertEqual(h.record(), log)
        for bad in (dict(gun=True), dict(heavy=1), dict(gun=18), dict(maximum=0)):
            with self.assertRaises(ValueError):
                start(ships={"s":ship(**bad)})
        with self.assertRaises(ValueError):
            start(ships={"s":ship(at="far", sea=1, debt=3)})

    def test_special_attacks(self):
        battery = dict(raw=9, vulnerability=8, emplaced=False, used_land=False)
        self.assertEqual(fleet.coastal_fire([battery, battery | dict(emplaced=True)], 8, 2),
                         Fraction(27, 2))
        with self.assertRaises(ValueError):
            fleet.coastal_fire([battery | dict(used_land=True)], 8, 2)
        self.assertEqual(fleet.chariot(14, dict(first=13, delay=9), campaign=True, used=False), 23)
        with self.assertRaises(ValueError):
            fleet.chariot(14, dict(first=13, delay=9), campaign=True, used=True)

    def test_eligible_aircraft_and_fixed_ship_exception(self):
        for kind in ("bomber", "fighter_bomber", "torpedo"):
            self.assertTrue(fleet.air_attack(kind, "bay", "bay", assigned=True))
            self.assertFalse(fleet.air_attack(kind, "blue", "bay", assigned=True))
            self.assertFalse(fleet.air_attack(kind, "bay", "bay", assigned=False))
        self.assertFalse(fleet.air_attack("fighter", "bay", "bay", assigned=True))
        self.assertEqual(fleet.fixed_fire(8, "port", "blue", ["blue"]), 8)
        for patch in (dict(used_land=True), dict(removed=True)):
            with self.assertRaises(ValueError):
                fleet.fixed_fire(8, "port", "blue", ["blue"], **patch)
        with self.assertRaises(ValueError):
            fleet.fixed_fire(8, "port", "shore", ["blue"])

    def test_remote_slot_swap_and_conditional_exposure(self):
        events = [dict(stage=1, kind="chariot", at="HOME", damage=2, ship="n")]
        initial = start(ships={"s":ship(), "n":ship(at="AWAY")}, hits=events)
        states = []
        for order in [("s","n"), ("n","s")]:
            h = Session(fleet, initial)
            for k in order:
                play(h, "ASSIGN", k, "HOME" if k == "n" else "AWAY")
            play(h, "END_FLEET")
            states.append(h.state)
        self.assertEqual(states[0], states[1])
        self.assertEqual(states[0]["ships"]["n"]["gun"], 6)
        with self.assertRaises(ValueError):
            start(stages=2, ships={"n":ship()}, hits=events + [events[0] | dict(stage=2)])

    def test_remote_full_and_damaged_ship_cannot_escape(self):
        h = Session(fleet, start(ships={"s":ship(), "n":ship(at="AWAY")}))
        play(h, "ASSIGN", "s", "AWAY")
        self.assertEqual(h.candidates("CW"), [["ASSIGN", ["n", "HOME"]]])
        h = Session(fleet, start(ships={"s":ship(), "n":ship(at="AWAY", gun=3)}))
        self.assertNotIn(["ASSIGN", ["s", "AWAY"]], h.candidates("CW"))
        self.assertNotIn(["ASSIGN", ["n", "HOME"]], h.candidates("CW"))
        play(h, "ASSIGN", "n", "AWAY")
        play(h, "ASSIGN", "s", "HOME")
        self.assertEqual(h.state["ships"]["n"]["progress"], 0)
