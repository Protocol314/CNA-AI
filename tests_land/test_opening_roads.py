"""ES. Synthetic internal hexes and tariffs, independent of private map content."""
from copy import deepcopy
from fractions import Fraction
import unittest

from land import opening_roads as m
from land.kernel import digest


def rules():
    return dict(terrain=dict(clear=[4,3,2,7],rough=[6,9,8,5]),road=[2,1,1],
                crossing={},track_factor="1/3",sand_factor=3,dev_d10=True,
                desert_excluded=[],salt_allowed=[])


def fields():
    cells={"B1010":["clear",False,False],"B1011":["rough",True,True],
           "B1110":["clear",False,False],"B1111":["clear",False,True]}
    edges=[["B1010","B1011","unfinished"],["B1010","B1110",""],
           ["B1010","B1111","track"],["B1011","B1111","road"],["B1110","B1111",""]]
    return dict(cells=cells,edges=edges)


def agreement():
    a=fields()
    b=deepcopy(a)
    b["edges"]=[[y,x,r] for x,y,r in reversed(b["edges"])]
    return dict(first=a,second=b,proof=[digest("first"),digest("independent")],
                date=[1,1],rules=rules())


def build(v):
    return m.compile_area(v,expected=digest(v))


def query(v=None,start="B1010",sky="normal",avoid=()):
    area=build(v or agreement())
    return m.paths(area,start,sky,list(avoid),expected=area["seal"])


class Ground(unittest.TestCase):
    def test_read_both_directions(self):
        q=build(agreement())
        self.assertEqual(len(q["board"]["edges"]),10)
        self.assertEqual(q["unbuilt"],[["B1010","B1011"]])
        self.assertIn(["B1011","B1010","","track"],q["board"]["edges"])
        self.assertFalse(q["activated"])
        self.assertEqual(q["strict"],"UNRESOLVED")

    def test_missing_blank_border(self):
        v=agreement()
        for group in ("first","second"):
            v[group]["edges"]=[row for row in v[group]["edges"] if row[-1]]
        with self.assertRaisesRegex(ValueError,"ES_INCOMPLETE"):
            build(v)

    def test_non_adjacent(self):
        v=agreement()
        for group in ("first","second"):
            v[group]["edges"].append(["B1011","B1110","track"])
        with self.assertRaises(ValueError):
            build(v)

    def test_duplicate(self):
        v=agreement()
        v["first"]["edges"].append(["B1011","B1010","unfinished"])
        with self.assertRaises(ValueError):
            build(v)

    def test_one_scanner(self):
        v=agreement()
        v["proof"][0]=v["proof"][1]
        with self.assertRaises(ValueError):
            build(v)

    def test_disagreement(self):
        for slot,replacement in (("edge","track"),(0,"clear"),(2,False)):
            v=agreement()
            if slot=="edge":
                v["first"]["edges"][0][2]=replacement
            else:
                v["first"]["cells"]["B1011"][slot]=replacement
            with self.assertRaises(ValueError):
                build(v)

    def test_coastal_ambiguity_preserved(self):
        v=agreement()
        v["first"]["cells"]["B1011"][1]=False
        a=build(v)
        self.assertEqual(a["coast"],[])
        self.assertEqual(a["held"],["B1011"])
        self.assertEqual(query(v)["paths"],query()["paths"])

    def test_scope(self):
        for extra in (dict(date=[1,2]),dict(date=[True,1]),dict(profile="FULL"),
                      dict(date=[0,0]),dict(proof=["x","y"])):
            with self.assertRaises(ValueError):
                build(agreement()|extra)

    def test_unsupported(self):
        for change in ("city","swamp","lake","sea","UNKNOWN"):
            v=agreement()
            for name in ("first","second"):
                v[name]["cells"]["B1011"][0]=change
            with self.assertRaises(ValueError):
                build(v)

    def test_sealed_input(self):
        v=agreement()
        pin=digest(v)
        v["rules"]["terrain"]["clear"][3]=4
        with self.assertRaises(ValueError):
            m.compile_area(v,expected=pin)
        a=build(v)
        pin=a["seal"]
        a["board"]["edges"].pop()
        with self.assertRaises(ValueError):
            m.paths(a,"B1010","normal",[],expected=pin)

    def test_movement_cost(self):
        p=query()["paths"]
        self.assertEqual(p["B1010"],dict(cp="0",steps=[]))
        self.assertEqual(p["B1011"],dict(cp="2",steps=[["B1011","track"]]))
        self.assertEqual(p["B1111"]["cp"],"4/3")
        self.assertEqual(p["B1110"]["cp"],"4")
        self.assertEqual(query(start="B1011")["paths"]["B1010"]["cp"],"4/3")

    def test_avoid_and_reroute(self):
        v=agreement()
        for name in ("first","second"):
            for row in v[name]["edges"]:
                if row[-1]=="unfinished":
                    row[-1]=""
        p=query(v)["paths"]["B1011"]
        self.assertEqual(p,dict(cp="10/3",steps=[["B1111","track"],["B1011","road"]]))
        p=query(v,avoid=["B1111"])["paths"]
        self.assertEqual(p["B1011"],dict(cp="6",steps=[["B1011",""]]))
        self.assertNotIn("B1111",p)

    def test_unreachable(self):
        r=query(start="B1011",avoid=["B1010","B1111"])
        self.assertNotIn("B1110",r["paths"])
        self.assertEqual(r["unreachable"],["B1110"])

    def test_bad_start(self):
        for a,b in (("B0001",[]),("B1011",["B1011"]),("B1111",["B1110"]*2),
                    ("B1111",["A1011"])):
            with self.assertRaises(ValueError):
                query(start=a,avoid=b)
        with self.assertRaises(ValueError):
            query(sky="dry")

    def test_weather(self):
        for site,row in query()["paths"].items():
            self.assertEqual(Fraction(query(sky="sand")["paths"][site]["cp"]),
                             3*Fraction(row["cp"]))
            self.assertEqual(query(sky="hot")["paths"][site],row)
        self.assertEqual(query(start="B1011",sky="rain")["paths"]["B1111"]["cp"],"4/3")

    def test_no_route_teleport(self):
        a=build(agreement())
        for x,y,w in (("B1010","B1011","road"),("B1110","B1010","track"),
                      ("B1110","B1011","road"),("B1110","B1010","rail")):
            with self.assertRaises(ValueError):
                m.leg(a,x,y,w,"normal",expected=a["seal"])

    def test_ordinary_ground_still_available(self):
        a=build(agreement())
        self.assertEqual(m.leg(a,"B1010","B1011","","normal",expected=a["seal"]),Fraction(6))

    def test_shared_cell_or_edge(self):
        for target in ("cells","edges","hex","pair"):
            v=agreement()
            a,b=v["first"],v["second"]
            if target=="hex":
                b["cells"]["B1011"]=a["cells"]["B1011"]
            elif target=="pair":
                b["edges"][-1]=a["edges"][0]
            else:
                b[target]=a[target]
            with self.assertRaises(ValueError):
                build(v)

    def test_resealed_contradiction(self):
        for change in ("promote","missing","cost","relocate","forget"):
            q=build(agreement())
            b=q["board"]
            if change=="promote":
                for row in b["edges"]:
                    if set(row[:2])=={"B1010","B1011"}:
                        row[3]="road"
            elif change=="missing":
                b["edges"]=[row for row in b["edges"] if row[3]]
            elif change=="cost":
                b["cells"]["B1011"]["limit"]+=1
            elif change=="relocate":
                q["coast"]=["B2222"]
            else:
                q["unbuilt"]=[]
            for item in (b,q):
                item.pop("seal")
                item["seal"]=digest(item)
            with self.subTest(change=change),self.assertRaises(ValueError):
                m.paths(q,"B1010","normal",[],expected=q["seal"])

    def test_oversize_cost(self):
        v=agreement()
        v["rules"]["track_factor"]="1e-40000"
        with self.assertRaises(ValueError):
            build(v)

    def test_stable_tie_breaks(self):
        v=agreement()
        q=query(v)
        for k in ("first","second"):
            v[k]["edges"].reverse()
            v[k]["cells"]=dict(reversed(list(v[k]["cells"].items())))
        self.assertEqual(query(v)["paths"],q["paths"])
