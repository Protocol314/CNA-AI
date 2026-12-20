"""Invented crew strengths, work periods and construction footprints."""
from copy import deepcopy
import unittest

from land.engineers import authorize


def team(role="engineer", level="company", **fields):
    return dict(role=role, level=level, steps=7, at="yard", side="CW") | fields


class EngineerTests(unittest.TestCase):
    def setUp(self):
        self.site = dict(at="yard", terrain="clear", control=None, mine=False, fort=0,
                         road="gap", rail="gap", facility=False, dump=False, railhead=True)
        self.rules = dict(infantry=7, road_span=5, rail_span=6, rail_team=4, fort_limit=5,
                          durations=dict(mine=4, dummy=4, fort=6, road=5, rail=8,
                                         rail_joint=5, rail_repair=4, facility=7,
                                         facility_repair=6, dismantle=3, dump=2))
        self.engineer = team()
        self.hq = team("hq", "hq")
        self.infantry = team("infantry", "battalion")

    def quote(self, kind, *crew, **site):
        roster = {f"u{i}": u for i,u in enumerate(crew)}
        return authorize(roster, self.site | site, kind, self.rules)

    def reject(self, kind, *crew, **site):
        with self.assertRaises(ValueError):
            self.quote(kind, *crew, **site)

    def test_mines_dummy_and_specialists(self):
        for kind in ("mine", "dummy"):
            self.assertEqual(self.quote(kind, self.hq, terrain="gravel"),
                             dict(duration=4, footprint=1))
            self.quote(kind, team(side="AX"), terrain="sand")
            for disputed in ("rough", "salt"):
                with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                    self.quote(kind, self.engineer, terrain=disputed)
            self.reject(kind, self.hq | dict(side="AX"))
            self.reject(kind, self.engineer, mine=True)
            self.reject(kind, self.engineer, terrain="city")
            self.reject(kind, self.engineer, control="AX")
            self.reject(kind, team("rail"))
            self.reject(kind, team("road"))

    def test_exact_fort_crew_and_repair_exception(self):
        crew = [self.hq, self.infantry]
        self.assertEqual(self.quote("fort", *crew), dict(duration=6, footprint=1))
        for terrain in ("city", "mountain", "salt", "desert", "delta"):
            self.reject("fort", *crew, terrain=terrain)
        self.reject("fort", self.hq)
        self.reject("fort", *crew, self.engineer)
        self.reject("fort", self.hq, team("infantry"))
        self.reject("fort", self.hq, self.infantry | dict(steps=6))
        self.reject("fort", *crew, control="AX")
        self.reject("fort", *crew, fort=5)
        self.quote("fort", *crew, terrain="city", control="AX", fort=2, fort_original=4)
        self.reject("fort", *crew, terrain="city", fort=4, fort_original=4)

    def test_road_roles_and_footprints(self):
        for condition in ("gap", "damaged"):
            for small in (self.hq, self.engineer, self.infantry, team("road")):
                self.assertEqual(self.quote("road", small, road=condition)["footprint"], 1)
            for full in ([team(level="battalion")], [self.hq, self.infantry],
                         [team("road", "battalion")], [self.engineer, self.infantry]):
                self.assertEqual(self.quote("road", *full, road=condition)["footprint"], 5)
        for condition in ("none", "intact"):
            self.reject("road", self.hq, road=condition)
        self.reject("road", team("infantry"))
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            self.quote("road", self.engineer, team("infantry"))
        self.reject("road", team("rail"))
        self.reject("road", team(level="battalion"), self.infantry)
        self.reject("road", self.hq, control="AX")

    def test_railhead_build_and_distinct_repair(self):
        crew = [team("rail") for _ in range(4)]
        self.assertEqual(self.quote("rail", crew[0]), dict(duration=8, footprint=1))
        self.assertEqual(self.quote("rail", *crew), dict(duration=5, footprint=1))
        self.reject("rail", *crew[:2])
        self.reject("rail", crew[0], railhead=False)
        self.reject("rail", team("rail", side="AX"))
        self.reject("rail", self.engineer)
        self.reject("rail", crew[0], occupied="AX")
        for single in (self.engineer, self.hq, crew[0], team(side="AX")):
            self.assertEqual(self.quote("rail", single, rail="damaged", railhead=False),
                             dict(duration=4, footprint=6))
        self.reject("rail", self.engineer, rail="intact")
        self.reject("rail", team("road"), rail="damaged")
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            self.quote("rail", self.hq | dict(side="AX"), rail="damaged")
        del self.rules["durations"]["rail_repair"]
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            self.quote("rail", self.engineer, rail="damaged")

    def test_facilities_and_dump(self):
        self.quote("facility", self.hq, terrain="village")
        self.quote("facility", self.hq, terrain="town")
        self.reject("facility", self.engineer, terrain="city", control="AX")
        self.reject("facility", self.engineer, terrain="clear")
        self.reject("facility", self.engineer, terrain="city", facility=True)
        repair = dict(terrain="city", facility=True, facility_major=True, facility_damaged=True)
        self.reject("facility", self.engineer, **repair)
        self.assertEqual(self.quote("facility", self.engineer, **repair, city_restored=True,
                                    control="AX")["duration"], 6)
        self.reject("dismantle", self.engineer, **repair)
        self.quote("dismantle", self.hq, terrain="village", facility=True, control="AX")
        self.reject("dismantle", self.hq)
        self.quote("dump", self.infantry)
        self.reject("dump", self.infantry, dump=True)

    def test_validation_and_no_mutation(self):
        state = deepcopy((self.site, self.engineer, self.rules))
        self.quote("road", self.engineer)
        self.assertEqual(state, (self.site, self.engineer, self.rules))
        self.reject("bridge", self.engineer)
        self.reject("mine")
        self.reject("fort", self.hq, self.infantry | dict(side="AX"))
        for change in (dict(steps=True), dict(steps=0), dict(at="other"), dict(level="hq")):
            self.reject("road", self.engineer | change)
        for change in (dict(road="new"), dict(mine=0), dict(fort=False), dict(control="unknown")):
            self.reject("road", self.engineer, **change)
        self.rules["road_span"] = True
        self.reject("road", self.engineer)
