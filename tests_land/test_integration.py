"""BG. Future dependency windows are structural checks without effects."""
from copy import deepcopy
from dataclasses import FrozenInstanceError
import unittest

from land import integration as ports, operations
from land.kernel import digest


def edge(node,target,*,os=1,gt=1,active="",cycle=0):
    return dict(node=node,target=target,os=os,gt=gt,active=active,cycle=cycle)


def names(rows,**kw):
    return [r["key"] for r in ports.project(rows,**kw)]


class Contracts(unittest.TestCase):
    def test_no_idle_assumption_lacks_an_owner(self):
        self.assertEqual(ports.idle(),operations.EMPTY)
        self.assertEqual(len(ports.PORTS),len({p.key for p in ports.PORTS}))
        for spec in ports.PORTS:
            self.assertTrue(spec.inputs and spec.outputs and spec.locator)
            self.assertTrue(spec.systems and set(spec.systems) <= {"P2","P3","P4"})
            self.assertEqual((spec.writer,spec.status),("ENGINE","UNRESOLVED"))
            with self.assertRaises(FrozenInstanceError):
                spec.status = "ACTIVE"

    def test_tie_does_not_duplicate_strategic_window(self):
        moves = [edge("I","I",os=0),edge("I","II",os=0),edge("II","II.A",os=0)]
        self.assertEqual(names(moves).count("STRATEGIC"),1)
        self.assertEqual(names(moves).count("CONVOY_PLAN"),1)

    def test_coastal_obligation_moves_out_of_weekly_slot(self):
        weekly = [edge("II.A","II.B",os=0),edge("II.B","III",os=0)]
        self.assertNotIn("COAST",names(weekly))
        self.assertIn("COAST",names([edge("III.B","III.C")]))
        follow = [edge("III.H","III.K",active="AX",cycle=1)]
        self.assertIn("TRUCK",names(follow))
        self.assertNotIn("COAST",names(follow))

    def test_tactical_air_once_per_os_never_per_handoff(self):
        for os in range(1,4):
            self.assertEqual(names([edge("III.E.2","III.F",os=os)]).count("TACTICAL"),1)
            self.assertNotIn("TACTICAL",names([edge("HANDOFF","III.F",os=os,active="CW",cycle=2)]))

    def test_final_return_before_final_grade(self):
        seq = [edge("HANDOFF","VI",gt=111,os=3,active="AX",cycle=1),
               edge("VI","LIMIT",gt=111,os=3)]
        self.assertEqual(names(seq)[-2:],["AIR_RETURN","OUTCOME"])
        for os,to in ((1,"IV"),(2,"V")):
            self.assertNotIn("AIR_RETURN",names([edge("HANDOFF",to,active="CW",cycle=2,os=os)]))

    def test_projection_is_replayable_and_non_mutating(self):
        sample = [edge("III.B","III.C"),edge("III.C","III.C.1"),edge("III.C.1","III.C")]
        before = deepcopy(sample)
        first = ports.project(sample)
        self.assertEqual(first,ports.project(before))
        self.assertEqual(sample,before)
        self.assertEqual(len(set(digest(r) for r in first)),len(first))
        self.assertTrue(all("effects" not in r for r in first))
        self.assertTrue({"WATER","ISSUE","SUPPLY","COAST","REORGANIZE"} <= set(names(sample)))

    def test_repeat_visits_have_distinct_keys(self):
        loop = [edge("III.G.1","REACT",active="AX",cycle=1),
                edge("REACT","III.G.1",active="AX",cycle=1)]*2
        rows = ports.project(loop)
        self.assertEqual(sum(r["key"] == "REACTION" for r in rows),2)
        self.assertEqual(len(set(digest(r) for r in rows)),len(rows))

    def test_invalid_clock_or_truncated_turn_cannot_count(self):
        missing = edge("I","II",os=0)
        with self.assertRaises(ValueError):
            ports.project([missing],whole=True)
        for changes in (dict(os=True),dict(gt=112),dict(cycle=-1),dict(gt=0),dict(active="AI"),
                        dict(node="UNKNOWN"),dict(target="REMOVED"),dict(os=1)):
            with self.assertRaises(ValueError):
                ports.project([missing | changes])
        for moves in ([],[missing,missing],[missing,edge("II","II.A",os=0,gt=2)]):
            with self.assertRaises(ValueError):
                ports.project(moves)

    def test_strategic_and_tactical_windows_have_no_live_solver(self):
        for spec in ports.PORTS:
            with self.assertRaisesRegex(ValueError,"UNRESOLVED_BG_"):
                ports.require_live(spec.key)
        with self.assertRaisesRegex(ValueError,"BG_PORT"):
            ports.require_live("FAKE")

def turn():
    """One invented structural turn, without choices or combat data."""
    samples = []
    def path(labels,os,side="",cycle=0):
        nodes = labels.split()
        samples.extend(edge(a,b,os=os,active=side,cycle=cycle)
                       for a,b in zip(nodes,nodes[1:]))
    path("I II II.A II.B III III.A",0)
    for os in range(1,4):
        path("III.A III.B III.C III.C.1 III.C III.C.2 III.C.2.a III.C.2.b III.C "
             "III.C.3 III.C.3.a III.C.3.b III.C III.D III.E III.E.1 III.E.2 III.F",os)
        for who in ("AX","CW"):
            path("III.F III.G III.G.1 REACT III.G.1 III.G.2 III.G.3 III.G.3.a III.G.3.b "
                 "RESOLVE III.G.3.c III.G.3.d III.G.3.e III.G.3.f III.G.4 REPEAT III.H",os,who,1)
            path(("III.H III.J " if who=="CW" else "III.H ")+"III.K III.K.1 III.K.2 III.L HANDOFF",os,who,1)
            path("HANDOFF "+("III.F" if who=="AX" else ("IV","V","VI")[os-1]),os,who,1)
        path(("IV III.A","V III.A","VI I")[os-1],os)
    return samples


class WholeTurn(unittest.TestCase):
    def test_crossing_the_three_operations(self):
        full = ports.project(turn(),whole=True)
        self.assertEqual({r["key"] for r in full},{p.key for p in ports.PORTS})
        self.assertEqual([r["os"] for r in full if r["key"]=="TACTICAL"],[1,2,3])
        self.assertEqual([r["responder"] for r in full if r["key"]=="REACTION"],["CW","AX"]*3)

    def test_bad_cycle_even_with_equal_totals(self):
        moves = turn()
        next(r for r in moves if r["node"]=="III.G.2")["cycle"] = 99
        with self.assertRaises(ValueError):
            ports.project(moves,whole=True)

    def test_swapping_the_same_window_across_both_actors(self):
        moves = turn()
        for r in moves:
            if r["node"]=="III.G.3.a":
                r["active"] = "CW" if r["active"]=="AX" else "AX"
        with self.assertRaises(ValueError):
            ports.project(moves,whole=True)

    def test_projection_choices_are_optional_and_bound_to_receipt(self):
        from land import engine,campaign,replay_stage
        from tests_land.test_campaign import setup,stage
        game = engine.Engine(campaign.name,campaign.opening(**setup()),11)
        for _ in range(3):
            stage(game)
        bundle = game.checkpoint()
        old = replay_stage.review(bundle,expected=digest(bundle))
        fresh = replay_stage.review(bundle,expected=digest(bundle),with_path=True)
        path = fresh.pop("path")
        self.assertEqual(fresh,old)
        self.assertEqual(path[:5],bundle["start"]["via"])
        self.assertEqual(path[-2:],["END_OS","NEXT"])
        with self.assertRaises(ValueError):
            replay_stage.review(bundle,expected="0"*64,with_path=True)
