"""EL. Miniature artificial grids, physical aliases and triangle readings."""
from copy import deepcopy
import unittest

from land import sheet_distance as m,site_orders
from land.kernel import digest


G=dict(sheets="ABC",rows=7,pitch=4)


def packet():
    table=[["A0101"],["A0102",1],["B0101",4,3],["B0201",5,4,1]]
    return dict(grid=deepcopy(G),readers=[digest(1),digest(2)],first=table,second=deepcopy(table),
                variants={"B0101":"C0101"})


def check(v):
    return m.reconcile(v,expected=digest(v))


class Lattice(unittest.TestCase):
    def test_alias(self):
        self.assertEqual(m.position(G,"A0105"),m.position(G,"B0101"))
        self.assertEqual(m.distance(G,"A0305","B0301"),0)
        self.assertEqual(m.distance(G,"A0304","B0302"),2)
        self.assertEqual(m.distance(G,"A0204","B0201"),1)

    def test_stagger(self):
        for a,b in (("A0101","A0201"),("A0302","A0201"),("A0302","A0202"),
                    ("A0305","A0204"),("A0305","B0201")):
            self.assertEqual(m.distance(G,a,b),1)

    def test_dimension(self):
        x=m.lattice(G)
        self.assertEqual(len(x),88)
        self.assertEqual(sum(map(len,x.values())),96)
        self.assertEqual(sum(len(r)>1 for r in x.values()),8)

    def test_independent_flood(self):
        points=[k for group in m.lattice(G).values() for k in group]
        for a in points:
            row=m.proximity(G,[a])
            self.assertEqual(set(row),set(points))
            for b in points:
                self.assertEqual(row[b],m.distance(G,a,b))
                if a[0]==b[0]:
                    self.assertEqual(row[b],site_orders.distance(a,b))

    def test_both_edges(self):
        origins=["A0101","C0705"]
        costs=m.proximity(G,origins)
        self.assertEqual(costs,{k:min(m.distance(G,o,k) for o in origins) for k in costs})

    def test_exclusion_and_alias(self):
        choices=["A0304","A0305","B0301","B0302","B0303"]
        self.assertEqual(m.outside(G,["B0301"],choices,1),["B0303"])
        self.assertEqual(m.outside(G,["B0301","A0305"],choices,0),["A0304","B0302","B0303"])

    def test_grid(self):
        for g in (None,G|dict(sheets="ABAC"),G|dict(sheets="AC"),G|dict(sheets=""),
                  G|dict(rows=0),G|dict(pitch=True),G|dict(rows=61),G|dict(pitch=34),
                  G|dict(free=False)):
            with self.assertRaisesRegex(ValueError,"EL_GRID"):
                m.position(g,"A0101")

    def test_coordinates(self):
        for k in ("D0101","B0300","A0004","A0205","C0706","A0801",
                  "A010","A0101-","",False,3,None):
            with self.assertRaises(ValueError):
                m.position(G,k)

    def test_mask_inputs(self):
        for args in (([],[],0),(["B0101"]*2,[],1),(["A0101"],["A0102"]*2,1),
                     (["A0101"],["A0205"],1),(["A0101"],[],True),(["A0101"],[],-1)):
            with self.assertRaises(ValueError):
                m.outside(G,*args)

    def test_single_row(self):
        g=dict(sheets="DE",rows=1,pitch=1)
        self.assertEqual(m.proximity(g,["D0101"]),{"D0101":0,"D0102":1,"E0101":1,"E0102":2})

    def test_public_review(self):
        v=packet()
        r=check(v)
        self.assertEqual(len(r["pairs"]),6)
        self.assertEqual(r["differences"],0)
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertFalse(r["passage"])
        self.assertEqual(r["variants"]["B0101"]["comparison"][0],["A0101",4,4,8])
        v["grid"]["rows"]-=1
        self.assertEqual(r["grid"],G)

    def test_preserve_dispute(self):
        v=packet()
        for key in ("first","second"):
            v[key][1][1]=4
        r=check(v)
        self.assertEqual(r["differences"],1)
        self.assertEqual(r["pairs"][0],["A0102","A0101",4,1])

    def test_readers(self):
        v=packet()
        for u in (dict(second=v["first"]),dict(readers=[digest(5)]*2),
                  dict(second=[*v["second"][:3],v["first"][3]])):
            with self.assertRaises(ValueError):
                check(v|u)
        v["first"][1][1]=3
        with self.assertRaisesRegex(ValueError,"EL_TWO_READINGS"):
            check(v)

    def test_pin(self):
        v=packet()
        pin=digest(v)
        v["variants"].clear()
        with self.assertRaisesRegex(ValueError,"EL_PIN"):
            m.reconcile(v,expected=pin)

    def test_variant(self):
        for k,t in (("A0101","A0105"),("B0101","A0101"),("C0201","A0201")):
            with self.assertRaises(ValueError):
                check(packet()|dict(variants={k:t}))

    def test_alias_between_alternatives_is_explicit(self):
        v=packet()
        v["variants"]={"A0101":"B0305","A0102":"C0301"}
        r=check(v)
        self.assertEqual(r["shared"],[["A0101","A0102"]])
        self.assertEqual(check(packet())["shared"],[])

    def test_index_shape(self):
        for i,row in ((0,["A0101",1]),(1,["A0101",1]),(2,["A0105",1]),
                      (2,["A0102",1,1]),(3,["A0105",1,1,1]),(1,["A0201",True])):
            v=packet()
            for key in ("first","second"):
                v[key][i]=row.copy()
            with self.assertRaises(ValueError):
                check(v)
