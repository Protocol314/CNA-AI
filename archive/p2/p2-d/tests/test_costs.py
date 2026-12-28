"""Invented rates and board, independent of the private CP reading."""
from dataclasses import FrozenInstanceError, replace
from fractions import Fraction as F
from pathlib import Path
import sys
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE), str(BASE.parent / "p2-b")]
try:
    import board
    import costs
    from points import Account
finally:
    del sys.path[:2]


def rates():
    return dict(attack=9, under_barrage=6, probe=4, defend=7, defend_probe=4,
                threshold=-9, reduced=3, probe_worse_than=-8, refund=4)


def unit(k, side, loc, cpa=14, **flags):
    return board.Unit(k, side, loc, Account(cpa), **flags)


class CostTests(unittest.TestCase):
    def setUp(self):
        self.params = rates()
        self.rules = dict(bonus_limit=8, static_cpa=11, collapse=-20, idle_gain=3, vacate_gain=4)
        self.segment = board.Segment((
            unit("a", "AX", "left"), unit("b", "CW", "right"),
            unit("a2", "AX", "left", cpa=7, combat=False),
            unit("b2", "CW", "right", cpa=5),
            unit("g", "AX", "bay"), unit("d", "CW", "rear")
        ))
        self.full = costs.Fact("ASSAULT", "left", "right")
        self.probe = costs.Fact("PROBE", "left", "right")
        self.anti = costs.Fact("ANTI", "left", "right")
        self.hold = costs.Fact("HOLD_OFF", "bay", "right")
        self.back = costs.Fact("BARRAGE", "right", "left")

    def quote(self, *facts, seg=None, before=None, side="AX"):
        rows = costs.quote(seg or self.segment, side, facts, self.params, before=before)
        self.assertIs(type(rows),tuple)
        self.assertEqual([r.unit for r in rows],sorted({r.unit for r in rows}))
        return {r.unit:r.cp for r in rows}

    def settle(self, *facts, seg=None, before=None):
        return costs.settle(seg or self.segment,"AX",facts,self.params,self.rules,before=before)

    def test_full_uses_final_differential(self):
        for diff, expected in ((-10,3),(-9,3),(-8,7),(0,7),(None,None)):
            row = replace(self.full,differential=diff)
            self.assertEqual(self.quote(row), {"a":9,"a2":9,"b":expected,"b2":expected})

    def test_probe_boundary_and_barrage_override(self):
        for diff, expected in ((-9,0),(-8,4),(3,4),(None,None)):
            row = replace(self.probe,differential=diff)
            self.assertEqual(self.quote(row), {"a":4,"a2":4,"b":expected,"b2":expected})
            own = costs.Fact("BARRAGE","left","right")
            self.assertEqual(self.quote(own,row), {"a":9,"a2":9,"b":7,"b2":7})

    def test_defending_barrage_and_holding_off(self):
        self.assertEqual(self.quote(self.back),{"a":6,"a2":6,"b":7,"b2":7})
        self.assertEqual(self.quote(self.hold),{"g":9,"b":7,"b2":7})
        self.assertEqual(self.quote(self.full,self.hold),{"a":9,"a2":9,"g":9,"b":7,"b2":7})
        self.assertEqual(self.quote(replace(self.full,differential=-13),self.back),
                         {"a":9,"a2":9,"b":7,"b2":7})

    def test_shared_hex_caps_and_new_round(self):
        other = costs.Fact("ANTI","bay","right")
        events = (self.anti,other,self.back)
        self.assertEqual(self.quote(*events),self.quote(*reversed(events)))
        self.assertEqual(self.quote(*events),{"a":9,"a2":9,"g":9,"b":7,"b2":7})
        one = self.settle(*events)
        two = self.settle(*events,seg=one)
        self.assertEqual(one.unit("a2").account, Account(7,-2,F(9)))
        self.assertEqual(two.unit("a2").account, Account(7,-11,F(18)))
        self.assertEqual(self.segment.unit("a2").account, Account(7))
        self.assertEqual(two.unit("d"),self.segment.unit("d"))

    def test_before_and_after_occupants(self):
        moved = self.segment.update(replace(self.segment.unit("d"),at="right"))
        self.assertEqual(self.quote(self.back,seg=moved,before=self.segment),
                         {"a":6,"a2":6,"b":7,"b2":7})
        self.assertEqual(self.quote(self.full,seg=moved,before=self.segment),
                         {"a":9,"a2":9,"b":None,"b2":None,"d":None})
        self.assertEqual(self.quote(self.back,replace(self.full,differential=-9),
                                    seg=moved,before=self.segment),
                         {"a":9,"a2":9,"b":7,"b2":7,"d":3})

    def test_retreat_keeps_early_cost_and_occupants(self):
        moved = self.segment.update(replace(self.segment.unit("b"), at="rear",
                                            account=Account(14, spent=F(6))))
        charged = self.settle(self.hold, seg=moved, before=self.segment)
        self.assertEqual(charged.unit("b").account.spent, 13)
        self.assertEqual(charged.unit("b2").account.spent, 7)
        self.assertEqual(charged.unit("g").account.spent, 9)
        self.assertEqual(charged.unit("d").account.spent, 0)
        self.assertEqual(moved.unit("b").account.spent, 6)

    def test_disputed_barrage_and_probe_combinations_block(self):
        normal = costs.Fact("BARRAGE", "bay", "right")
        self.assertEqual(self.quote(normal), {"g":9, "b":None, "b2":None})
        self.assertEqual(self.quote(self.back, replace(self.probe, differential=-9)),
                         {"a":None, "a2":None, "b":7, "b2":7})
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            self.settle(normal)

    def test_side_reversal_and_zero_cpa(self):
        f = costs.Fact("ASSAULT","right","left",0)
        self.assertEqual(self.quote(f,side="CW"),{"a":7,"a2":7,"b":9,"b2":9})
        zero = self.segment.update(replace(self.segment.unit("a2"),account=Account(0,spent=F(3))))
        charged = self.settle(self.anti,seg=zero)
        self.assertEqual(charged.unit("a2").account,Account(0,-1,F(12)))

    def test_unknowns_do_not_partially_post(self):
        snapshot = self.segment
        for f in (self.full,self.probe):
            with self.assertRaisesRegex(ValueError,"UNRESOLVED"):
                self.settle(f)
            self.assertEqual(snapshot,self.segment)
        half = self.segment.update(replace(self.segment.unit("b2"),account=Account(5,spent=F(1,2))))
        with self.assertRaisesRegex(ValueError,"UNRESOLVED"):
            self.settle(self.anti,seg=half)
        self.assertFalse(half.unit("a").account.spent)

    def test_bad_facts_and_certification(self):
        self.assertEqual(self.quote(),{})
        self.assertEqual(self.settle(),self.segment)
        for fields in (("OTHER","left","right"),("ASSAULT","left","right",True),
                       ("HOLD_OFF","left","right",1),("ANTI","left","left"),
                       ("ASSAULT","left","missing"),("PROBE","right","left"),
                       ("BARRAGE","bay","left"),("HOLD_OFF","right","left")):
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                self.quote(costs.Fact(*fields))
        with self.assertRaises(FrozenInstanceError):
            self.anti.target = "bay"
        with self.assertRaises(ValueError):
            self.quote(self.full,side="ENGINE")
        with self.assertRaises(ValueError):
            self.quote(self.full,self.probe)
        with self.assertRaises(ValueError):
            self.quote(self.full,replace(self.full,origin="bay",differential=1))

    def test_malformed_sources(self):
        for bad in ({"attack":True},{"refund":0},{"defend_probe":None},{"threshold":"-9"}):
            with self.assertRaises(ValueError):
                costs.quote(self.segment,"AX",(self.anti,),self.params|bad)
        with self.assertRaises(ValueError):
            costs.quote(self.segment,"AX",[self.anti],self.params)
        changed = self.segment.update(replace(self.segment.unit("b"),side="AX"))
        with self.assertRaises(ValueError):
            self.quote(self.anti,before=changed)
