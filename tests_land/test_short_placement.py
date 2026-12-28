"""EV. Artificial cities, detached units and simultaneous entry groups."""
from copy import deepcopy
from itertools import product
import unittest

from land import opening_stacks,short_placement as m
from land.kernel import digest
from tests_land.test_opening_ready import seal
from tests_land.test_opening_stacks import independent


def stamp(v):
    b=v["base"]
    b["stop"]=opening_stacks.review(v["stacks"],expected=digest(v["stacks"]))["seal"]
    seal(b)
    v["entries"]["manifest"]=b["seal"]
    seal(v["entries"])


def batch():
    w=independent(1)
    units=w["army"]["units"]
    units["0"]["side"]="CW"
    city=["A0101","A0506","B1232"]
    for t in ("first","second"):
        for at in city:
            w["ground"][t][at]=["CITY",False,"NONE"]
    base=dict(units={k:dict(unit=deepcopy(u)) for k,u in units.items()},
              parents=dict(history=digest("history")),depots={"CW":{"unlimited":{"H":city}}},
              deferred=["later"],omitted={},date=[1,1],strict="UNRESOLVED",activated=False)
    army={}
    for k in "abcdefg":
        when=[1,2] if k in "abcd" else [1,3]
        head=k in "ae"
        army[k]=dict(at=when,hq=head,level="brigade" if head else "battalion",
                     grade="brigade" if head else "battalion",side="CW",notes=[],
                     face="f"+k,stack=4 if head else 2)
    table=seal(dict(initial=["0"],units=army,calendar=[[],list("abcd"),list("efg")],
                    trucks=[[0,0,0],[0,0,0],[3,2,0]],history=digest("history"),
                    pending=["later"],future=["new"],window=digest("calendar"),
                    strict="UNRESOLVED",activated=False))
    parents={k:None for k in army}
    parents.update(b="a",c="a",f="e",g="e")
    v=dict(first=parents,second=deepcopy(parents),city="H",entries=table,base=base,
           stacks=w,grid=dict(sheets="ABC",rows=60,pitch=33),readers=[digest("x"),digest("y")])
    stamp(v)
    return v


def plan(v,style="JOIN",limit=30000):
    return m.plan(v,expected=digest(v),style=style,budget=limit)


class Placement(unittest.TestCase):
    def test_independent_product(self):
        v=batch()
        for style in ("JOIN","SEPARATE"):
            x=plan(v,style)
            sites=sorted(x["free"])
            paths=[]
            for i,j,k in product(range(3),repeat=3):
                use=[4*(i==n)+2*(j==n)+4*(k==n) for n in range(3)]
                if i!=j and all(a<=b for a,b in zip(use,(7,9,9))):
                    paths.append([sites[i],sites[j],sites[k]])
            self.assertEqual(x["paths"],len(paths))
            self.assertEqual([row["at"] for group in x["waves"] for row in group],min(paths))
            self.assertFalse(x["activated"])
            self.assertEqual(x["strict"],"UNRESOLVED")

    def test_single_hq_no_weight_and_no_double_count(self):
        v=batch()
        for k in "fg":
            for field in ("first","second"):
                v[field][k]=None
        x=plan(v)
        self.assertEqual(x["waves"][1][0]["attached"],list("bc"))
        self.assertEqual(x["waves"][1][0]["reserve"],4)
        self.assertEqual(x["waves"][2][0]["reserve"],0)
        self.assertEqual(x["waves"][2][0]["landing"],0)
        self.assertEqual(len({g["at"] for g in x["waves"][2]}),3)

    def test_reduced_load_changes_room(self):
        v=batch()
        for k in ("b","f"):
            v["entries"]["units"][k].update(level="company",grade="company",stack=0)
        stamp(v)
        a,b=plan(v),plan(v,"SEPARATE")
        self.assertNotEqual(a["seal"],b["seal"])
        self.assertEqual(b["waves"][1][0]["reserve"],2)
        self.assertFalse(b["waves"][1][0]["attached"])
        self.assertEqual(b["trucks"][-1],[3,2,0])
        self.assertGreaterEqual(b["paths"],a["paths"])

    def test_prior_wave_assignment_does_not_attach(self):
        v=batch()
        for f in ("first","second"):
            v[f].update(f="a",g="a")
        r=plan(v)["waves"][-1]
        self.assertEqual(len(r),2)
        self.assertEqual(r[1]["members"],["f","g"])
        self.assertEqual(r[1]["attached"],[])

    def test_unknown_directive_cannot_become_a_parent(self):
        v=batch()
        v["entries"]["units"]["d"]["notes"]=["UNRESOLVED"]
        stamp(v)
        with self.assertRaises(ValueError):
            plan(v)
        v["first"]["d"]=v["second"]["d"]="?"
        self.assertEqual(plan(v)["held"],["d"])

    def test_separation_or_hold(self):
        v=batch()
        v["base"]["depots"]["CW"]["unlimited"]["H"]=["A0101"]
        stamp(v)
        x=plan(v)
        self.assertEqual((x["status"],x["paths"],x["waves"]),("HELD",0,[]))

    def test_budget_does_not_certify_exhaustion(self):
        v=batch()
        r=plan(v,limit=1)
        self.assertEqual((r["status"],r["paths"],r["waves"]),("LIMIT",None,[]))
        with self.assertRaises(ValueError):
            plan(v,limit=True)

    def test_schema_pins(self):
        for key in ("first","second"):
            v=batch()
            v[key]["b"]=None
            with self.assertRaises(ValueError):
                plan(v)
        v=batch()
        v["first"]=v["second"]
        with self.assertRaises(ValueError):
            plan(v)
        v=batch()
        pin=digest(v)
        v["city"]="missing"
        with self.assertRaises(ValueError):
            m.plan(v,expected=pin,style="JOIN",budget=50)

    def test_earlier_hq_and_wrong_rank(self):
        for k,p in (("b","e"),("a","a"),("c","d"),("d","0"),("a","e"),("a","x")):
            v=batch()
            v["first"][k]=v["second"][k]=p
            with self.subTest(k=k,p=p),self.assertRaises(ValueError):
                plan(v)

    def test_clock_and_demand(self):
        for key,bad in (("at",[1,3]),("at",[True,2]),("side","AX"),("stack",True),
                        ("stack",3),("face","f0"),("face","fb"),("hq",True)):
            v=batch()
            v["entries"]["units"]["d"][key]=bad
            stamp(v)
            with self.subTest(key=key),self.assertRaises(ValueError):
                plan(v)

    def test_missing_duplicate_or_premature(self):
        for ids in (["a"],list("aabcd"),list("abcde"),list("abdc")):
            v=batch()
            v["entries"]["calendar"][1]=ids
            stamp(v)
            with self.assertRaises(ValueError):
                plan(v)

    def test_wrong_city_and_enemy(self):
        for bad in ("noncity","occupied","duplicate","no_port","unknown"):
            v=batch()
            if bad=="occupied":
                v["stacks"]["army"]["units"]["0"]["side"]="AX"
                v["base"]["units"]["0"]["unit"]["side"]="AX"
            elif bad=="noncity":
                v["stacks"]["ground"]["second"]["A0506"][0]="COMMON"
            elif bad=="no_port":
                v["city"]="else"
            else:
                v["base"]["depots"]["CW"]["unlimited"]["H"].append(
                       "A0101" if bad=="duplicate" else "A0105")
            stamp(v)
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                plan(v)

    def test_history_and_receipt(self):
        for key in ("history","seal"):
            v=batch()
            v["entries"][key]=digest("other")
            if key=="history":
                seal(v["entries"])
            with self.assertRaises(ValueError):
                plan(v)

    def test_mixed_populations(self):
        for k in ("b","later","0","new"):
            v=batch()
            v["entries"]["future"].append(k)
            stamp(v)
            with self.subTest(k=k),self.assertRaises(ValueError):
                plan(v)
        v=batch()
        v["base"]["deferred"]=v["entries"]["pending"]=["b"]
        stamp(v)
        with self.assertRaises(ValueError):
            plan(v)

    def test_nonland_identity_across_waves(self):
        v=batch()
        w=v["stacks"]
        w["nonland"]["b"]=dict(kind="SHIP",physical="ship",evidence=digest("ship"))
        v["base"]["omitted"]=deepcopy(w["nonland"])
        w["omitted"].append("b")
        w["ground"]["menus"]["b"]=["B1232"]
        stamp(v)
        with self.assertRaises(ValueError):
            plan(v)

    def test_prior_and_date(self):
        for key in ("hash","time","history","held"):
            v=batch()
            if key=="hash":
                v["entries"]["history"]=v["base"]["parents"]["history"]=None
            elif key=="time":
                v["base"]["date"]=[2,2]
            elif key=="history":
                v["base"]["date"]=[True,1]
            else:
                v["base"]["deferred"]=[]
            stamp(v)
            with self.subTest(bad=key),self.assertRaises(ValueError):
                plan(v)

    def test_result_is_private_copy(self):
        v=batch()
        before=digest(v)
        x=plan(v)
        x["trucks"][-1][0]=0
        x["waves"][-1][0]["members"].append("x")
        self.assertEqual(before,digest(v))
        self.assertEqual(before,plan(v)["proof"])
