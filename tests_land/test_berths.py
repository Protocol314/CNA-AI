"""Synthetic arrival sites, capacity units and diversion allowances."""
from copy import deepcopy
from itertools import product
import unittest

from land.berths import land, sites


def port(side):
    return dict(side=side, space=12, throughput=19, level=7, efficient=True, open=True)


def lot(**patch):
    return dict(side="AX", kind="reinforcement", special=False, stack=4, load=8,
                battalions=1, companies=0, trucks=5, route=[]) | patch


class BerthsTest(unittest.TestCase):
    def setUp(self):
        self.ports = {"d":port("AX"), "a":port("AX"), "y":port("CW"), "b":port("CW")}
        self.rules = dict(axis_home="d", diversion="a", cw_home="y", cw_special="b",
                          west_clear=True, min_level=7, max_companies=4, max_trucks=5)

    def sites(self, **patch):
        return sites(lot(**patch), self.ports, self.rules)

    def test_diversion_composition_and_combined_vehicle_limit(self):
        for battalions, companies, trucks in product(range(3), range(6), range(7)):
            actual = self.sites(battalions=battalions, companies=companies, trucks=trucks)
            combat = (battalions, companies) == (1, 0) or (battalions == 0 and 1 <= companies <= 4)
            self.assertEqual(actual, ["a", "d"] if combat and trucks <= 5 else ["d"])

    def test_each_diversion_precondition(self):
        for change in [dict(open=False), dict(efficient=False), dict(level=6),
                       dict(space=3), dict(throughput=7), dict(side="CW")]:
            self.ports["a"] = port("AX") | change
            self.assertEqual(self.sites(), ["d"])
        self.ports["a"] = port("AX")
        self.rules["west_clear"] = False
        self.assertEqual(self.sites(), ["d"])

    def test_commonwealth_regular_special_and_return(self):
        self.assertEqual(self.sites(side="CW"), ["y"])
        self.assertEqual(self.sites(side="CW", special=True), ["b"])
        self.assertEqual(self.sites(side="CW", kind="return"), ["b","y"])
        self.assertEqual(self.sites(side="CW", kind="return", route=["y"]), ["y"])
        self.ports["b"]["space"] = 0
        self.assertEqual(self.sites(side="CW", kind="return"), ["y"])
        self.assertFalse(self.sites(side="CW", special=True))

    def test_preapproved_routes_and_host_quantities(self):
        for kind in ("coastal", "stock", "ammunition"):
            self.assertFalse(self.sites(kind=kind))
            self.assertEqual(self.sites(kind=kind, route=["d","b"], stack=0), ["d"])
        self.assertEqual(self.sites(side="CW", kind="stock", special=True,
                                    route=["b","y"]), ["b"])
        self.assertEqual(self.sites(route=["a"]), ["a"])
        self.assertFalse(self.sites(side="CW", route=["a"]))

    def test_first_placement_is_free_and_only_destination_debited(self):
        self.ports["a"].update(space=4, throughput=8)
        shipment = lot(spent="0")
        before = deepcopy((self.ports, shipment, self.rules))
        result = land(self.ports, shipment, "a", self.rules)
        self.assertEqual(result, self.ports | {"a": self.ports["a"] | dict(space=0, throughput=0)})
        with self.assertRaises(ValueError):
            land(result, shipment, "a", self.rules)
        result["d"]["level"] = 0
        self.assertEqual((self.ports, shipment, self.rules), before)
        with self.assertRaises(ValueError):
            land(self.ports, shipment, "b", self.rules)

    def test_designated_exemption_keeps_control_and_stack_checks(self):
        self.ports["d"].update(efficient=False, level=0, throughput=0)
        self.assertEqual(self.sites(load=0, route=["d"]), ["d"])
        self.assertEqual(self.sites(load=0, route=["d"], kind="stock"), ["d"])
        for kind in ("coastal", "ammunition"):
            self.assertFalse(self.sites(load=0, route=["d"], kind=kind))
        self.ports["d"].update(throughput=19)
        self.assertFalse(self.sites(kind="stock", route=["d"]))
        self.ports["d"].update(space=0)
        self.assertFalse(self.sites(load=0, route=["d"]))
        self.ports["d"].update(space=12, open=False)
        self.assertFalse(self.sites(load=0, route=["d"]))

    def test_diversion_can_use_a_separate_handling_cost(self):
        shipment = lot(load=0, diversion_load=12)
        result = land(self.ports, shipment, "a", self.rules)
        self.assertEqual(result["a"]["throughput"], 7)
        self.assertEqual(sites(shipment, result, self.rules), ["d"])
        self.assertEqual(land(self.ports, shipment, "d", self.rules)["d"]["throughput"], 19)
        with self.assertRaises(ValueError):
            self.sites(diversion_load=True)

    def test_reject_malformed_records(self):
        for bad in [dict(route=["d","d"]), dict(route=["unknown"]), dict(kind="attach"),
                    dict(special=1), dict(companies=True), dict(stack=-1), dict(load=False)]:
            with self.assertRaises(ValueError):
                self.sites(**bad)
        for bad in [dict(west_clear=0), dict(min_level=True), dict(max_trucks=-1),
                    dict(diversion="d")]:
            with self.assertRaises(ValueError):
                sites(lot(), self.ports, self.rules | bad)
        self.ports["b"]["efficient"] = 1
        with self.assertRaises(ValueError):
            self.sites()
