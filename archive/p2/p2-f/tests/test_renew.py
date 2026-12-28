"""Post-combat contact and repeat target tests on invented counters and thresholds."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/p) for p in ("p2-f","p2-c","p2-b")]
import board
import duty
import points
import renew


def unit(key,side,at,**flags):
    return board.Unit(key,side,at,points.Account(18),**flags)


class RenewTests(unittest.TestCase):
    def setUp(self):
        self.rules = dict(terrain={"clear":[2,3,4,30]},crossing={"ridge":[1,1,1]},
                          zoc_stack=3,zoc_strength=7,route_stack=15,company_max=6,
                          bonus_limit=8,collapse=-14,static_cpa=16,vacate_gain=2,
                          idle_gain=4,repeat_radius=3)
        self.tiles = (board.Tile("home",0,0),board.Tile("near",1,0),
                      board.Tile("other",0,1),board.Tile("far",2,0))
        self.grid = board.Board(self.tiles,())
        self.a = unit("a","AX","home")
        self.b = unit("b","CW","near",defense=7,stack=4)
        self.weak = replace(self.b,stack=1)
        self.g = unit("g","AX","home")

    def contact(self,*units,history=(),side="AX"):
        return renew.contacts(self.grid,board.Segment(units),side,self.rules,participants=history)

    def choices(self,*units,side="AX",eligible=("a",),guns=()):
        return renew.options(self.grid,board.Segment(units),side,self.rules,eligible=eligible,guns=guns)

    def declare(self,units,targets,side="AX",eligible=("a",),guns=()):
        return renew.declare(self.grid,board.Segment(units),side,self.rules,targets,
                             eligible=eligible,guns=guns)

    def test_contact_uses_projection_or_adjacent_assault_survivors(self):
        self.assertEqual(self.contact(self.a,self.b),("a",))
        self.assertEqual(self.contact(self.a,self.weak),())
        history = (("a","b"),)
        self.assertEqual(self.contact(self.a,self.weak,history=history),("a",))
        self.assertEqual(self.contact(self.a,replace(self.b,at="far"),history=history),())
        self.assertEqual(self.contact(self.a,self.b,self.g,history=history),("a","g"))
        self.assertEqual(self.contact(self.a,self.weak,self.g,history=history),("a",))

    def test_no_phantom_contact_and_no_malformed_history(self):
        for history in ([("a","b")],(("b","a"),),(("a","x"),),(("a","b"),)*2,
                        (("a",),),(("a",True),),(("a","a"),)):
            with self.subTest(history=history),self.assertRaises(ValueError):
                self.contact(self.a,self.weak,history=history)
        with self.assertRaises(ValueError):
            self.contact(self.a,self.b,side="ENGINE")

    def test_stationary_pressure_and_waiver(self):
        self.assertEqual(self.choices(self.a,self.b), (("near",),()))
        self.assertEqual(self.choices(self.g,self.b,eligible=(),guns=("g",)),((),()))
        self.assertEqual(self.declare((self.a,self.g,self.b),("near",),guns=("g",)),
                         (duty.Declaration("AX","near","ASSAULT",("a",)),))
        with self.assertRaises(ValueError):
            self.declare((self.a,self.b),())
        with self.assertRaisesRegex(ValueError,"UNRESOLVED"):
            self.choices(self.a,self.b,eligible=())

    def test_surviving_strength_and_optional_same_target(self):
        enemy = replace(self.b,defense=6)
        self.assertEqual(self.choices(self.a,enemy),((),("near",)))
        self.assertEqual(self.declare((self.a,enemy),()),())
        self.assertEqual(self.declare((self.a,enemy),("near",)),
                         (duty.Declaration("AX","near","ASSAULT",("a",)),))
        self.assertEqual(self.choices(self.a,enemy,eligible=()),((),()))
        self.assertEqual(self.choices(self.a,replace(enemy,at="far")),((),()))

    def test_faction_reversal_and_one_declaration_per_hex(self):
        twin = replace(self.weak,key="y",stack=2)
        other = replace(twin,key="x",at="far")
        strong = replace(self.a,stack=4,defense=8)
        for units in ((twin,other,strong),(strong,twin,other)):
            self.assertEqual(self.choices(*units,side="CW",eligible=("x","y")),(("home",),()))
            self.assertEqual(self.declare(units,("home",),"CW",("x","y")),
                             (duty.Declaration("CW","home","ASSAULT",("y",)),))
        split = replace(twin,key="x")
        self.assertEqual(self.declare((self.a,twin,split),("near",)),
                         (duty.Declaration("AX","near","ASSAULT",("a",)),))

    def test_reject_bad_targets_and_false_authority(self):
        for targets in (["near"], ("near","near"),("near",False), ("home",),("other",),("b",)):
            with self.subTest(targets=targets),self.assertRaises(ValueError):
                self.declare((self.a,self.b),targets)
        for eligible in (("a","a"),("b",),["a"],(True,),("unknown",)):
            with self.subTest(eligible=eligible),self.assertRaises(ValueError):
                self.choices(self.a,self.b,eligible=eligible)

    def test_reject_unfinished_movement_and_unsupported_counter(self):
        seg = board.Segment((self.a,self.b))
        for state in (replace(seg,pending=("b",)),replace(seg,current="a"),replace(seg,moved=("a",)),
                      replace(seg,stopped=("a",)),replace(seg,obligations=("ghost",))):
            with self.subTest(state=state),self.assertRaises(ValueError):
                renew.options(self.grid,state,"AX",self.rules,eligible=("a",))
        for bad in (replace(self.a,reserve="I"),replace(self.a,building=True),
                    replace(self.a,account=points.Account(18,-14))):
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,"UNRESOLVED"):
                self.choices(bad,self.b)

    def test_mandatory_shared_actor_needs_separate_assignment(self):
        enemy = replace(self.b,at="other",key="b2")
        with self.assertRaisesRegex(ValueError,"UNRESOLVED"):
            self.choices(self.a,self.b,enemy)

    def test_corrupt_links_are_not_downgraded_to_normal_contact(self):
        a = replace(self.a,engaged=("b",))
        b = replace(self.b,engaged=("a",))
        for units in ((a,self.b),(self.a,b),(replace(a,engaged=("b","b")),b),
                      (a,replace(b,at="far")),(replace(a,engaged=("g",)),self.g,self.b)):
            with self.subTest(units=units):
                with self.assertRaises(ValueError):
                    self.contact(*units)
                with self.assertRaises(ValueError):
                    self.choices(*units)

    def test_engaged_is_neither_contact_nor_an_independent_zone(self):
        a = replace(self.a,engaged=("b",))
        b = replace(self.weak,engaged=("a",))
        pair = (("a","b"),)
        self.assertEqual(self.contact(a,b,history=pair),())
        self.assertEqual(self.choices(a,b),((),("near",)))
        self.assertEqual(self.declare((a,b),()),())
        self.assertEqual(self.declare((a,b),("near",)),
                         (duty.Declaration("AX","near","ASSAULT",("a",)),))
        strong = replace(self.b,engaged=("a",))
        self.assertEqual(self.contact(a,strong,self.g,history=pair),("g",))
        self.assertEqual(self.choices(a,strong),(("near",),()))
        self.assertEqual(a.engaged,("b",))
        self.assertEqual(strong.engaged,("a",))

    def test_last_opponent_must_leave_before_link_clears(self):
        a = replace(self.a,engaged=("b",))
        c = replace(a,key="c")
        b = replace(self.weak,engaged=("a","c"))
        grid = board.Board(self.tiles+(board.Tile("back",-1,0),),())
        rules = self.rules | dict(disengage=5,break_contact=3,nonmotor_max=9)
        position = board.Segment((a,b,c))
        first = board.move(grid,position,"AX","a","back",rules)
        self.assertEqual(first.unit("a").account.spent,7)
        self.assertEqual(first.unit("b").engaged,("c",))
        self.assertEqual(first.unit("a").engaged,())
        second = board.move(grid,first,"AX","c","back",rules)
        self.assertEqual(second.unit("b").engaged,())
        self.assertEqual(second.unit("c").account.spent,7)
        self.assertEqual(position.unit("b").engaged,("a","c"))

    def test_no_reuse_across_optional_targets(self):
        units = (self.a,self.weak,replace(self.weak,at="other",key="c"))
        self.assertEqual(self.choices(*units),((),("near","other")))
        for target in ("near","other"):
            self.assertEqual(self.declare(units,(target,))[0].target,target)
        with self.assertRaisesRegex(ValueError,"UNRESOLVED"):
            self.declare(units,("near","other"))

    def test_disjoint_actors_allow_separate_targets(self):
        actors = (self.a,replace(self.a,key="x",at="far"))
        left = replace(self.b,key="left",at="other")
        grid = board.Board(self.tiles+(board.Tile("edge",3,0),),())
        seg = board.Segment((*actors,left,replace(self.weak,at="edge")))
        orders = renew.declare(grid,seg,"AX",self.rules,("other","edge"),eligible=("x","a"))
        self.assertEqual(orders,(duty.Declaration("AX","edge","ASSAULT",("x",)),
                                 duty.Declaration("AX","other","ASSAULT",("a",))))

    def test_recompute_after_stationary_movement_without_altering_ledger(self):
        seg = board.finish(self.grid,board.Segment((self.a,self.b)),"AX",self.rules)
        before = hash(seg)
        self.assertEqual(seg.obligations,("b",))
        self.assertEqual(renew.options(self.grid,seg,"AX",self.rules,eligible=("a",)),
                         (("near",),()))
        result = renew.declare(self.grid,seg,"AX",self.rules,("near",),eligible=("a",))
        self.assertEqual(result,(duty.Declaration("AX","near","ASSAULT",("a",)),))
        self.assertEqual(hash(seg),before)

    def test_unresolved_terrain_cannot_be_silently_treated_as_clear(self):
        self.grid = board.Board(self.tiles,(board.Link("home","near",obstacle="ridge"),))
        with self.assertRaisesRegex(ValueError,"UNRESOLVED"):
            self.choices(self.a,self.b)
        with self.assertRaisesRegex(ValueError,"UNRESOLVED"):
            self.declare((self.a,self.weak),("near",))
