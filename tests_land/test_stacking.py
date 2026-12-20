"""AI local footprints. All capacities and sizes here are invented."""
from copy import deepcopy
from itertools import product
import unittest

from land.stacking import check, roots


def counter(n, **fields):
    return dict(stack=n, at="hex", side="CW", kind="line", combat=True, motor=False,
                on_route=False, parent="", size="battalion") | fields


def calc(roster, limit=12, route=7, companies=2, **flags):
    return check(roster, "hex", limit, route, companies, **flags)


class Stacking(unittest.TestCase):
    def test_nested_parents_and_headquarters(self):
        units = dict(r=counter(4, kind="hq", combat=False, size="division"),
                     child=counter(3, kind="hq", combat=False, parent="r"),
                     column=counter(6, parent="child"),
                     friendly=counter(1), distant=counter(9, at="z"))
        self.assertEqual(roots(units, "hex"), ["friendly", "r"])
        self.assertEqual(calc(units, 5)["stack"], 5)
        units["column"]["combat"] = False
        self.assertEqual(calc(units, 1)["stack"], 1)
        units["column"]["parent"] = ""
        self.assertEqual(calc(units)["stack"], 7)

    def test_formation_integrity(self):
        for changes in ({"at": "z"}, {"side": "AX"}, {"parent": "lost"},
                        {"parent": "a"}, {"stack": True}, {"on_route": 1}):
            with self.subTest(change=changes), self.assertRaises(ValueError):
                roots({"a":counter(1, parent="b") | changes, "b":counter(3)}, "hex")
        with self.assertRaises(ValueError):
            roots(dict(x=counter(1, parent="y"), y=counter(1, parent="x")), "hex")
        with self.assertRaises(ValueError):
            calc(dict(a=counter(1), b=counter(1, side="AX")))

    def test_convoy_and_road_transit(self):
        units = dict(truck=counter(6, kind="convoy", combat=False, on_route=True, motor=True),
                     road=counter(2, on_route=True), foot=counter(3))
        with self.assertRaisesRegex(ValueError, "ILLEGAL_"):
            calc(units, transit=True)
        units["road"]["on_route"] = False
        snapshot = deepcopy(units)
        self.assertEqual(calc(units, 5)["road"], 6)
        self.assertEqual(calc(units, 4, transit=True)["stack"], 5)
        with self.assertRaisesRegex(ValueError, "ILLEGAL_"):
            calc(units, 4, transit=True, forced=True)
        self.assertEqual(units, snapshot)

    def test_companies_and_batteries(self):
        units = dict(c=counter(0, size="company"), b=counter(0, size="battery"),
                     z=counter(0, size="company", parent="hq"), hq=counter(2, kind="hq"))
        self.assertEqual(calc(units)["companies"], 2)
        with self.assertRaisesRegex(ValueError, "ILLEGAL_"):
            calc(units, companies=1)
        self.assertEqual(calc(units, companies=1, city=True)["companies"], 2)
        self.assertEqual(calc(units, companies=0, transit=True)["companies"], 2)

    def test_specials(self):
        units = dict(g=counter(2, garrison="hex"), z=counter(3, zero_cpa=True),
                     a=counter(2, kind="aa"), b=counter(2, kind="aa"),
                     plane=counter(3, kind="air"), info=counter(1, kind="marker"))
        self.assertEqual(calc(units)["stack"], 4)
        self.assertEqual(calc(units, air_slots=1)["stack"], 2)
        self.assertEqual(calc(units, city=True)["stack"], 0)
        units["z"]["motor"] = True
        units["g"]["garrison"] = "z"
        self.assertEqual(calc(units, city=True)["stack"], 5)

    def test_independent_envelope(self):
        for a, b, cap, transit, forced, motor in product(range(4), range(4), range(7),
                                                        (True, False), (True, False), (True, False)):
            rows = dict(a=counter(a, on_route=True, motor=motor), b=counter(b, on_route=True))
            legal = ((transit and not forced) or a+b <= cap) and (not motor or a+b <= 4)
            if legal:
                self.assertEqual(calc(rows, cap, 4, transit=transit, forced=forced)["stack"], a+b)
            else:
                with self.assertRaisesRegex(ValueError, "ILLEGAL_"):
                    calc(rows, cap, 4, transit=transit, forced=forced)
