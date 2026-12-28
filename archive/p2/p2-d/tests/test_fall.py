"""Before-assault decisions on an invented nonmotor map."""
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import sys
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE),str(BASE.parent/"p2-b")]
import board
from points import Account
import fallback


class RetreatTests(unittest.TestCase):
    def setUp(self):
        self.grid = board.Board(tuple(board.Tile(f"h{i}",i,0) for i in range(9)),())
        self.a = board.Unit("a","AX","h0",Account(16),stack=3,defense=18)
        self.b = board.Unit("b","CW","h1",Account(8))
        self.s = board.Segment((self.a,self.b))
        self.rules = dict(terrain={"clear":[3,4,7,6]},crossing={},zoc_stack=2,zoc_strength=12,
                          company_max=7,route_stack=5,break_contact=1,disengage=3,bonus_limit=9,
                          collapse=-20,idle_gain=2,vacate_gain=1,static_cpa=12,
                          voluntary_factor="3/2",nonmotor_max=10)
        self.cap = 5

    def go(self,paths,seg=None,**kw):
        return fallback.move(self.grid,seg or self.s,"CW",paths,self.rules,self.cap,**kw)

    def test_contact_once(self):
        new,rows = self.go((("b",("h2","h3")),))
        self.assertEqual(new.unit("b").account.spent,7)
        self.assertEqual(new.unit("b").voluntary,7)
        self.assertEqual([r["cp"] for r in rows],["4","3"])
        self.assertFalse(self.b.account.spent)

    def test_engagement_clears_both(self):
        seg = board.Segment((replace(self.a,engaged=("b",)),replace(self.b,engaged=("a",))))
        nxt,_ = self.go((("b",("h2",)),),seg)
        self.assertEqual(nxt.unit("b").account.spent,6)
        self.assertTrue(all(not u.engaged for u in nxt.units))

    def test_non_adjacent_cap_includes_expensive_first_hex(self):
        seg = self.s.update(replace(self.b,at="h4"))
        with self.assertRaises(ValueError):
            self.go((("b",("h5","h6")),),seg)
        self.rules["terrain"]["clear"][0] = 7
        new,_ = self.go((("b",("h5",)),),seg)
        self.assertEqual(new.unit("b").account.spent,7)

    def test_zoc_stops_and_cannot_cross(self):
        seg = board.Segment((self.a,self.b,replace(self.a,key="a2",at="h3")))
        with self.assertRaises(ValueError):
            self.go((("b",("h2",)),),seg)
        seg = seg.update(replace(self.b,at="h5"))
        new,_ = self.go((("b",("h4",)),),seg)
        self.assertEqual(new.unit("b").at,"h4")
        with self.assertRaises(ValueError):
            self.go((("b",("h4","h5")),),seg)

    def test_no_stale_or_ineligible(self):
        for unit in (replace(self.b,motor=True),replace(self.b,attached=True),
                     replace(self.b,account=Account(8,-20)), replace(self.b,building=True)):
            with self.assertRaises(ValueError):
                self.go((("b",("h2",)),),self.s.update(unit))
        with self.assertRaises(ValueError):
            self.go((("b",("h2",)),),pinned=("b",))
        for paths in ((),(("a",("h1",)),),(("b",()),),(("b",("h4",)),),
                      (("b",("h2","h1")),),(("b",("h2",)),("b",("h3",)))):
            with self.assertRaises(ValueError):
                self.go(paths)

    def test_multiple_moves_are_atomic(self):
        start = board.Segment((self.a,self.b,replace(self.b,key="b2")))
        with self.assertRaises(ValueError):
            self.go((("b",("h2",)),("b2",("h6",))),start)
        self.assertEqual(start.unit("b"),self.b)
        nxt,_ = self.go((("b",("h2",)),("b2",("h2",))),start)
        self.assertEqual([u.at for u in nxt.units],["h0","h2","h2"])

    def test_prior_voluntary_and_fractional_cost(self):
        self.rules["terrain"]["clear"][0] = "3/2"
        b = replace(self.b,account=Account(8,spent=Fraction(2)),voluntary=Fraction(2))
        new,_ = self.go((("b",("h2",)),),self.s.update(b))
        self.assertEqual(new.unit("b").account.spent,Fraction(9,2))
