"""EZ. Artificial grids, small screens, reserves and adjacency changes."""
from itertools import combinations
import unittest

from land import opening_contacts as m,sheet_distance
from land.kernel import digest
from tests_land.test_short_column import source,game,to_action,send


def grid():
    return dict(sheets="ABC",pitch=6,rows=9)


def piece(k,side,at,load):
    return dict(side=side,at=at,members=[k],upper=load)


def skirmish():
    return {"a":piece("a","AX","A0303",1),"b":piece("b","CW","A0304",1),
            "c":piece("c","AX","A0403",1),"d":piece("d","CW","A0504",1)}


def trial():
    v=source()
    h=game(v)
    to_action(h,"PORTION")
    action,args=next(r for r in h.candidates("CW") if r[0]=="STEP")
    send(h,action,*args)
    to_action(h)
    return v,h.checkpoint()


class Front(unittest.TestCase):
    def test_lattice(self):
        q=grid()
        sites=sheet_distance.lattice(q)
        for a,b in combinations(list(sites.values()),2):
            x,y=a[-1],b[0]
            roster={"a":piece("a","AX",x,1),"b":piece("b","CW",y,1)}
            adjacent=m._fronts(q,m._sites(roster))
            self.assertEqual(adjacent,[[x,y]] if sheet_distance.distance(q,x,y)==1 else [])

    def test_coincident_alias(self):
        for side in ("CW","AX"):
            rows={"a":piece("a","AX","A0107",1),"b":piece("b",side,"B0101",1)}
            with self.assertRaisesRegex(ValueError,"EZ_ALIAS"):
                m._fronts(grid(),m._sites(rows))

    def test_two_edges_one_unit(self):
        sites=m._sites(skirmish())
        self.assertEqual(m._fronts(grid(),sites),[["A0303","A0304"],["A0403","A0304"],
                                                  ["A0403","A0504"]])

    def test_no_crossing_from_box(self):
        rows=skirmish()
        rows["a"]["at"]="BOX/West"
        self.assertEqual(len(m._fronts(grid(),m._sites(rows))),2)
        rows["b"]["at"]="BOX/Other"
        with self.assertRaises(ValueError):
            m._sites(rows)

    def test_occupied(self):
        rows=skirmish()
        rows["c"]["at"]="A0304"
        with self.assertRaisesRegex(ValueError,"EZ_OCCUPIED"):
            m._sites(rows)

    def test_column_replay(self):
        v,cp=trial()
        result=m.audit(v,cp,expected=digest(cp))
        records=result["records"]
        self.assertEqual([t["event"] for t in records],
                         "START STEP CLOSE ARRIVE CLOSE CLOSE CLOSE CLOSE ARRIVE CLOSE".split())
        self.assertTrue(result["unchanged"])
        self.assertEqual(result["opening"]["pairs"],[])
        self.assertEqual(result["strict"],"UNRESOLVED")
        self.assertFalse(result["activated"])
        self.assertEqual(result.pop("seal"),digest(result))

    def test_report_is_not_a_date_handle(self):
        v,cp=trial()
        rows=m.audit(v,cp,expected=digest(cp))["records"]
        rows[0]["date"][0]=28
        rows[1]["date"][0]=12
        self.assertEqual(v["window"]["start"],[1,1])
        self.assertEqual(rows[2]["date"],[1,1])

    def test_nested_box(self):
        rows=skirmish()
        for at in ("BOX//","BOX/X/Y"):
            rows["a"]["at"]=at
            with self.assertRaisesRegex(ValueError,"EZ_BOX"):
                m._sites(rows)

    def test_order_forged(self):
        v,cp=trial()
        cp["record"]["events"][1]["actor"]="CW"
        with self.assertRaises(ValueError):
            m.audit(v,cp,expected=digest(cp))

    def test_opening_held(self):
        v=source()
        h=game(v)
        cp=h.checkpoint()
        with self.assertRaisesRegex(ValueError,"EW_PARTIAL"):
            m.audit(v,cp,expected=digest(cp))

    def test_opening_strength_is_distinct_from_size(self):
        r=m._review(grid(),skirmish(),{"zoc_stack":1,"zoc_strength":1})
        self.assertEqual(len(r["excluded"]),6)
        self.assertEqual(r["pending"],[])
        self.assertEqual(len(r["fringe"]),4)

    def test_one_direction(self):
        rows=skirmish()
        rows["c"]["upper"]=2
        r=m._review(grid(),rows,{"zoc_stack":1})
        self.assertEqual(r["pending"],[["A0403","A0304"],["A0403","A0504"]])
        self.assertEqual(len(r["excluded"]),4)

    def test_combine_only_same_hex(self):
        rows=skirmish()
        rows["c"]["at"]="A0303"
        r=m._review(grid(),rows,{"zoc_stack":1})
        self.assertEqual(r["pending"],[["A0303","A0304"]])
        self.assertEqual(r["excluded"],[["A0304","A0303"]])
        self.assertEqual(r["fringe"]["A0303"]["members"],["a","c"])

    def test_no_discount_or_double_owner(self):
        t=source()["ticket"]
        q=t["source"]["source"]
        grouped=m._roots(q)
        self.assertEqual(grouped["a"]["members"],["a","b"])
        self.assertEqual(grouped["a"]["upper"],max(q["base"]["roots"]["a"]))
        self.assertNotIn("b",grouped)
        grouped["c"]["members"].append("b")
        with self.assertRaisesRegex(ValueError,"EZ_ROSTER"):
            m._sites(grouped)

    def test_no_implicit_limit(self):
        for policy in ({},{"zoc_stack":True},{"zoc_stack":-1}):
            with self.assertRaisesRegex(ValueError,"EZ_LIMIT"):
                m._review(grid(),skirmish(),policy)

    def test_authenticated_placement(self):
        v=source()["ticket"]
        t=m.snapshot(v)
        reference=m.opening(t,expected=digest(t))
        self.assertEqual(reference["opening"]["pairs"],[])
        self.assertFalse(reference["activated"])
        v["member"]="d"
        v["lift"]=None
        self.assertEqual(m.snapshot(v),t)
        q=t["ready"]
        q["base"]["units"]["c"]["unit"]["at"]="A0101"
        with self.assertRaises(ValueError):
            m.opening(t,expected=digest(t))

    def test_static_stop_and_screen(self):
        for item in ("grid","stacks","ready"):
            t=m.snapshot(source()["ticket"])
            if item=="stacks":
                t["stacks"]["services"]["a"]["pure"]=True
            elif item=="grid":
                t["grid"]["rows"]=3
            else:
                t["ready"]["base"]["stop"]=digest("changed")
            with self.assertRaises(ValueError):
                m.opening(t,expected=digest(t))

    def test_illegal_ownership(self):
        rows=skirmish()
        for x in (-1,True,None,"1"):
            rows["c"]["upper"]=x
            with self.assertRaisesRegex(ValueError,"EZ_ROSTER"):
                m._sites(rows)
        t=source()["ticket"]["source"]["source"]
        t["base"]["units"]["b"]["unit"]["at"]="A0102"
        with self.assertRaisesRegex(ValueError,"EZ_LINK"):
            m._roots(t)
