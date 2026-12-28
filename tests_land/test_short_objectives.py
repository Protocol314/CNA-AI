"""EX. Synthetic end positions and independent counts of required locations."""
from copy import deepcopy
from itertools import product
import unittest

from land import short_objectives as m
from land.kernel import SIDES,digest
from tests_land.test_short_column import source,game,to_action


def layout():
    areas={k:["A0"+str(n)+"01"] for n,k in enumerate("abcdefg",1)}
    areas["a"].append("A0102")
    goals=[]
    for side,targets in (("AX",("bc","de","ag")),("CW",("bf","df","g"))):
        for level,target in zip(("TACTICAL","DECISIVE","STRATEGIC"),targets,strict=True):
            n=1 if side=="AX" and level=="STRATEGIC" else len(target)
            route="one" if side=="CW" else "two" if level=="STRATEGIC" else "three"
            goals.append(dict(side=side,level=level,areas=list(target),need=n,route=route))
    return dict(areas=areas,goals=goals,passage=["b","A0201","A0202"],
                routes={"one":["a"],"two":["B"],"three":["g"]})


def inputs():
    a=layout()
    return dict(first=a,second=deepcopy(a),readers=[digest("a"),digest("b")],
                grid=dict(sheets="ABC",rows=60,pitch=33))


def table():
    v=inputs()
    return m.chart(v,expected=digest(v))


def count(pieces,style="TEXT"):
    t=table()
    return m.bound(t,pieces,expected=t["seal"],style=style)


def piece(k,at,side="CW"):
    return {k:dict(at=at,side=side)}


class Control(unittest.TestCase):
    def test_only_necessary(self):
        x=count(piece("a","A0701"))
        self.assertEqual(x["possible"],[["CW","STRATEGIC"]])
        self.assertEqual(x["status"],"NEEDS_PROOF")
        self.assertIsNone(x["winner"])
        self.assertFalse(x["activated"])

    def test_no_ladder_is_not_a_draw(self):
        x=count(piece("a","C0802"))
        self.assertEqual(x["possible"],[])
        self.assertEqual(x["status"],"NO_POSITION")
        self.assertIsNone(x["winner"])
        self.assertEqual(len(x["checks"]),6)

    def test_distinct_locations(self):
        p=piece("p","A0201")|piece("q","A0201")
        self.assertFalse(count(p)["possible"])
        p.update(piece("r","A0601"))
        self.assertEqual(count(p)["possible"],[["CW","TACTICAL"]])

    def test_single_hex_of_city_and_enemy(self):
        p=piece("p","A0102","AX")|piece("q","A0101")
        self.assertEqual(count(p)["possible"],[["AX","STRATEGIC"]])
        p["q"]["at"]="A0102"
        with self.assertRaises(ValueError):
            count(p)

    def test_alternative_cells(self):
        for pattern in ("TEXT","EITHER","BOTH"):
            for x,y in product((False,True),repeat=2):
                p=piece("m","A0601")
                if x:
                    p.update(piece("n","A0201"))
                if y:
                    p.update(piece("v","A0202"))
                want={"TEXT":x,"EITHER":x or y,"BOTH":x and y}[pattern]
                self.assertEqual(bool(count(p,pattern)["possible"]),want)

    def test_each_side_independently(self):
        p=piece("p","A0101","AX")|piece("t","A0701")
        self.assertEqual(count(p)["possible"],[["AX","STRATEGIC"],["CW","STRATEGIC"]])
        self.assertIsNone(count(p)["winner"])

    def test_off_map_and_overlapping_edge(self):
        self.assertEqual(count(piece("p","BOX/TEST"))["possible"],[])
        v=inputs()
        for x in ("first","second"):
            v[x]["areas"]["g"]=["B0101"]
        t=m.chart(v,expected=digest(v))
        p=piece("n","A0134")
        x=m.bound(t,p,expected=t["seal"],style="TEXT")
        self.assertEqual(x["possible"],[["CW","STRATEGIC"]])
        p.update(piece("t","B0101","AX"))
        with self.assertRaises(ValueError):
            m.bound(t,p,expected=t["seal"],style="TEXT")

    def test_chart_dates_and_evidence(self):
        for key in ("reader","direction","alias","duplicate","route","pass","overlap"):
            v=inputs()
            if key=="reader":
                v["second"]=v["first"]
            elif key=="direction":
                v["second"]["goals"][0]["side"]="CW"
            else:
                for y in (v["first"],v["second"]):
                    if key=="alias":
                        y["areas"].update(f=["A0134"],g=["B0101"])
                    elif key=="duplicate":
                        y["goals"][0]["areas"]=["b","b"]
                    elif key=="route":
                        del y["routes"]["three"]
                    elif key=="pass":
                        y["passage"][1]="A0601"
                    else:
                        y["passage"][2]="A0601"
            with self.subTest(key=key),self.assertRaises(ValueError):
                m.chart(v,expected=digest(v))

    def test_cannot_inject_outcome_or_supply(self):
        for p in ({},piece("a","Z0101"),piece("a","A0101","X"),piece("a","BOX/"),
                  dict(x=dict(at="A0701",side="CW",supply=True))):
            with self.assertRaises(ValueError):
                count(p)
        t=table()
        pin=t["seal"]
        t["goals"].pop()
        with self.assertRaises(ValueError):
            m.bound(t,piece("a","A0701"),expected=pin,style="TEXT")

    def test_replay_required_and_roster_covered(self):
        v=source()
        h=game(v)
        control=inputs()
        control["grid"]=v["entry"]["grid"]
        t=m.chart(control,expected=digest(control))
        cp=h.checkpoint()
        with self.assertRaises(ValueError):
            m.review(t,v,cp,expected=digest([t,v,cp]))
        to_action(h)
        cp=h.checkpoint()
        r=m.review(t,v,cp,expected=digest([t,v,cp]))
        self.assertEqual(r["observed"],11)
        self.assertEqual(set(r["styles"]),{"TEXT","EITHER","BOTH"})
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertIsNone(r["winner"])
        cp["record"]["events"][-1]["after"]=digest("bad")
        with self.assertRaises(ValueError):
            m.review(t,v,cp,expected=digest([t,v,cp]))

    def test_resealed_bad_table(self):
        for mutate in ("passage","areas"):
            t=table()
            if mutate=="passage":
                t["passage"][0]="missing"
            else:
                t["areas"]["a"]=1
            del t["seal"]
            t["seal"]=digest(t)
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):
                m.bound(t,piece("n","B0101"),expected=t["seal"],style="TEXT")
        source_data=source()
        h=game(source_data)
        to_action(h)
        cp=h.checkpoint()
        for k in ("grid","seal"):
            t=table()
            del t[k]
            with self.subTest(k=k),self.assertRaises(ValueError):
                m.review(t,source_data,cp,expected=digest([t,source_data,cp]))

    def test_source_name_cannot_also_name_a_sheet(self):
        v=inputs()
        for record in (v["first"],v["second"]):
            record["areas"]["B"]=record["areas"].pop("c")
            record["goals"][0]["areas"]=["b","B"]
        with self.assertRaises(ValueError):
            m.chart(v,expected=digest(v))

    def test_candidates_stable_but_requirement_changes(self):
        v=source()
        h=game(v)
        to_action(h)
        cp=h.checkpoint()
        c=inputs()
        c["grid"]=v["entry"]["grid"]
        for record in (c["first"],c["second"]):
            record["areas"]["b"]=["B1010"]
            record["passage"]=["b","B1010","B1011"]
            record["areas"]["a"]=["A0901","A0902"]
        t=m.chart(c,expected=digest(c))
        r=m.review(t,v,cp,expected=digest([t,v,cp]))
        self.assertTrue(r["stable"])
        self.assertFalse(r["same_deficits"])

    def test_all_small_joint_presence(self):
        for mask in range(64):
            p=piece("x","C0901")
            for i,at in enumerate(("A0201","A0202","A0301","A0401","A0501","A0101")):
                if mask>>i&1:
                    p.update(piece(str(i),at,"AX"))
            s=count(p,"BOTH")
            matches={level for side,level in s["possible"] if side=="AX"}
            self.assertEqual("TACTICAL" in matches,(mask&7)==7)
            self.assertEqual("DECISIVE" in matches,(mask&24)==24)
            self.assertEqual("STRATEGIC" in matches,bool(mask&32))
