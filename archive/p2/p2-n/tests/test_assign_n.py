"""Fixed-board integer allocations, locked shares and origin invoices."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/k) for k in ("p2-n","p2-i","p1-r10")]

from assign_n import assignments,declarations,info


def unit(side,at,n):
    return dict(side=side,at=at,toe=n,maximum=n,assault=1,defense=1,lost=0,
                size="battalion",stack=1,engaged=[],captured=0,spent="5",cohesion=0)


class Assign(unittest.TestCase):
    def setUp(self):
        self.u = dict(a=unit("AX","w",6),f=unit("AX","s",4),b=unit("CW","x",3))
        self.r = dict(mandatory=["w"],optional=["s"],origins=dict(w=["x"],s=["x"]),engaged=[])
        self.t = ["w","s"]

    def lock(self,*rows):
        return dict(CW=[[k,t,"CLOSE",n] for k,t,n in rows],
                    AX=[["a","w","CLOSE",6],["f","s","CLOSE",4]])

    def test_all_splits_and_permutations(self):
        before = deepcopy((self.u,self.r))
        self.assertEqual(declarations(self.u,self.r),[["s","w"],["w","s"],["w"]])
        plans = assignments(self.u,self.r,self.t)
        self.assertEqual(plans["CW"],[self.lock(("b","s",i),("b","w",3-i))["CW"] for i in (1,2)])
        self.assertEqual(plans["AX"],[self.lock()["AX"]])
        self.assertEqual(assignments(self.u,self.r,self.t[::-1]),plans)
        self.assertEqual(before,(self.u,self.r))

    def test_indivisible_and_optional_pass(self):
        self.u["b"] = unit("CW","x",1)
        self.assertEqual(declarations(self.u,self.r),[["w"]])
        self.r.update(mandatory=[],optional=["s","w"])
        self.assertEqual(declarations(self.u,self.r),[["s"],["w"],[]])
        self.assertEqual(assignments(self.u,self.r,[]),dict(CW=[[]],AX=[[]]))

    def test_multiple_origins_and_prepaid(self):
        self.u["c"] = unit("CW","u",2)
        self.r["origins"]["w"] = ["u","x"]
        plan = self.lock(("b","s",1),("b","w",2),("c","w",2))
        self.assertIn(plan["CW"],assignments(self.u,self.r,self.t)["CW"])
        first = info(self.u,self.t,plan,0)
        self.assertEqual(first,dict(target="w",attackers=["b","c"],defenders=["a"],
                                   origins=["u","x"],shares=dict(a=6,b=2,c=2),prepaid=[]))
        self.assertEqual(info(self.u,self.t,plan,1)["prepaid"],["b"])
        reverse = info(self.u,self.t[::-1],plan,1)
        self.assertEqual((reverse["origins"],reverse["prepaid"]),(["u","x"],["b"]))

    def test_same_origin_distinct_counters_and_no_alias(self):
        self.u["c"] = unit("CW","x",2)
        plans = assignments(self.u,self.r,self.t)["CW"]
        self.assertEqual(len(plans),10)
        plan = self.lock(("b","s",3),("c","w",2))
        self.assertIn(plan["CW"],plans)
        self.assertEqual(info(self.u,self.t,plan,1)["prepaid"],["b","c"])
        untouched = deepcopy(plans[1:])
        plans[0][0][3] = -1
        self.assertEqual(untouched,plans[1:])

    def test_losses_never_increase_later_share(self):
        plan = self.lock(("b","s",2),("b","w",1))
        for n in (3,2,1):
            self.u["b"].update(toe=n,lost=3-n)
            self.assertEqual(info(self.u,self.t,plan,1)["shares"],dict(b=min(2,n),f=4))
        dead = dict(b=self.u.pop("b")|dict(toe=0,lost=3))
        with self.assertRaises(ValueError):
            info(self.u,self.t,plan,1,removed=dead)

    def test_earlier_death_requires_history(self):
        self.u["c"] = unit("CW","x",1)
        plan = self.lock(("b","s",3),("c","w",1))
        dead = dict(c=self.u.pop("c")|dict(toe=0,lost=1))
        with self.assertRaises(ValueError):
            info(self.u,self.t,plan,1)
        self.assertEqual(info(self.u,self.t,plan,1,removed=dead)["prepaid"],["b"])

    def test_reject_bad_locks_and_targets(self):
        for args in ((("b","s",1),("b","w",1)),(("b","s",2),("b","w",2)),
                     (("b","s",True),("b","w",2)),(("b","s",1),("b","s",2)),
                     (("b","w",1),("b","s",2)),(("a","w",1),("b","s",3))):
            with self.subTest(args=args),self.assertRaises(ValueError):
                info(self.u,self.t,self.lock(*args),0)
        for targets in (["s"],["w","w"],["x"],[True]):
            with self.assertRaises(ValueError):
                assignments(self.u,self.r,targets)
        for patch in (dict(toe=0),dict(toe=True),dict(at="n2"),dict(side="AX")):
            with self.assertRaises(ValueError):
                declarations(self.u|dict(b=self.u["b"]|patch),self.r)

    def test_geometry_and_split_fan(self):
        self.u["f"]["at"] = "e1"
        self.r.update(optional=["e1"],origins=dict(w=["x"],e1=["x"]))
        self.assertEqual(declarations(self.u,self.r),[["w"]])
        self.u["c"] = unit("CW","x",1)
        self.assertEqual(len(assignments(self.u,self.r,["e1","w"])["CW"]),2)
        self.r["origins"]["w"] = ["n1"]
        with self.assertRaises(ValueError):
            declarations(self.u,self.r)

    def test_fail_before_oversized_enumeration(self):
        self.u["b"] = unit("CW","x",10**10)
        with self.assertRaises(ValueError):
            assignments(self.u,self.r,self.t)
        with self.assertRaises(ValueError):
            declarations(self.u,self.r)

    def test_report_and_status(self):
        for patch in (dict(lost=1),dict(captured=1),dict(assault=False),dict(defense=0)):
            with self.assertRaises(ValueError):
                assignments(self.u|dict(b=self.u["b"]|patch),self.r,self.t)
        for patch in (dict(mandatory=[]),dict(optional=["w"]),dict(origins=[])):
            with self.assertRaises(ValueError):
                declarations(self.u,self.r|patch)

    def test_missing_or_malformed_prior_position(self):
        plan = self.lock(("b","s",3),("c","w",1))
        for prior in ({},{"toe":0},None,dict(toe=0,side="CW",at="n2",maximum=1,lost=1)):
            with self.assertRaises(ValueError):
                info(self.u,self.t,plan,1,removed={"c":prior})

    def test_empty_and_forbidden_defender_shares(self):
        plan = self.lock(("b","s",2),("b","w",1))
        for rows in ([],plan["AX"][:1],[["a","s","CLOSE",6],["f","w","CLOSE",4]]):
            with self.assertRaises(ValueError):
                info(self.u,self.t,plan|dict(AX=rows),0)
        for index in (True,-1,2):
            with self.assertRaises(ValueError):
                info(self.u,self.t,plan,index)

    def test_prior_defender_eliminated_and_shared_origin_retained(self):
        plan = self.lock(("b","s",2),("b","w",1))
        dead = dict(a=self.u.pop("a")|dict(toe=0,lost=6,captured=6))
        got = info(self.u,self.t,plan,1,removed=dead)
        self.assertEqual(got,dict(target="s",origins=["x"],attackers=["b"],defenders=["f"],
                                  shares=dict(b=2,f=4),prepaid=["b"]))

    def test_exhaustive_small_integer_products(self):
        for b in range(1,6):
            for c in range(1,5):
                self.u.update(b=unit("CW","x",b),c=unit("CW","x",c))
                plans = assignments(self.u,self.r,self.t)
                self.assertEqual(len(plans["CW"]),(1+b)*(1+c)-2)
                self.assertEqual(len({repr(r) for r in plans["CW"]}),len(plans["CW"]))
                for rows in plans["CW"]:
                    locked = dict(CW=rows,AX=plans["AX"][0])
                    sides = [info(self.u,self.t,locked,i) for i in (0,1)]
                    for k,n in (("b",b),("c",c)):
                        self.assertEqual(sum(row["shares"].get(k,0) for row in sides),n)
