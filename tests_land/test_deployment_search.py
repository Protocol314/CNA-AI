"""DX. Compare search against enumeration of complete small boards."""
from copy import deepcopy
from itertools import product
import unittest

from land import deployment_search as m,opening_stacks
from land.kernel import digest
from tests_land.test_opening_stacks import example,independent


A,B,C="A0101","B1232","C2101"


def request(w,locked=None,forbid=None):
    return dict(start=w,locked=locked or [],forbid=forbid or {},proof=digest("inputs"))


def board(n=4,opts=(A,B)):
    w=independent(n)
    g=w["ground"]
    for k in ("sites","first","second"):
        g[k]={t:g[k][t] for t in opts}
    g["menus"]={k:list(opts) for k in w["services"]}
    return w


def solve(x,budget=5000):
    return m.solve(x,expected=digest(x),budget=budget)


def valid(x,r):
    w=deepcopy(x["start"])
    for k,site in r["locations"].items():
        w["army"]["units"][k]["at"]=site
    return opening_stacks.review(w,expected=digest(w))


class Deployment(unittest.TestCase):
    def test_first_choice_by_weight_and_key(self):
        x=request(board())
        r=solve(x)
        self.assertEqual((r["status"],r["cost"],r["moves"]),("FOUND",[1,1],[["0",B]]))
        t=valid(x,r)
        self.assertEqual(t["seal"],r["final"])
        self.assertEqual({s["status"] for s in t["sites"].values()},{"FIT"})
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertFalse(r["activated"])

    def test_no_changes_for_safe_stack(self):
        r=solve(request(board(3)),budget=1)
        self.assertEqual((r["status"],r["cost"],r["moves"]),("FOUND",[0,0],[]))

    def test_unanimous_stop_only(self):
        w=board()
        w["army"]["units"]["0"]["current"]=None
        self.assertEqual(solve(request(w))["cost"],[1,1])

    def test_missing_terrain_is_not_a_free_cell(self):
        w=board()
        w["ground"]["first"][B][0]=None
        r=solve(request(w))
        self.assertEqual(r["status"],"EXHAUSTED")
        self.assertFalse(r["locations"])

    def test_deterministic_cutoff(self):
        x=request(board())
        self.assertEqual((r:=solve(x,1)),solve(x,1))
        self.assertEqual(r["status"],"LIMIT")
        self.assertIsNone(r["cost"])
        self.assertIsNone(r["final"])
        self.assertFalse(r["locations"])

    def test_no_choices(self):
        r=solve(request(board(4,(A,))))
        self.assertEqual(r["status"],"EXHAUSTED")
        self.assertIsNone(r["cost"])
        self.assertEqual(r["locations"],{})

    def test_intersection_not_union(self):
        w=example()
        w["ground"]["menus"]["c1"]=[A,C]
        self.assertEqual(solve(request(w))["status"],"EXHAUSTED")

    def test_nested_trees_are_indivisible(self):
        w=example()
        w["ground"]["menus"]["c1"]=[A,B]
        r=solve(request(w))
        self.assertEqual(r["cost"],[10,1])
        self.assertEqual(set(r["locations"].values()),{B})
        self.assertEqual(r["moves"],[["a",B]])

    def test_no_motion_for_held_fragment_or_receiver(self):
        for hold in ("PART","SPLIT","SPLIT_RECEIVER"):
            w=board()
            w["army"]["units"]["0"]["holds"]=[hold]
            self.assertEqual(solve(request(w))["moves"],[["1",B]])
        w=example()
        w["army"]["units"]["b1"]["holds"]=["PART"]
        self.assertEqual(solve(request(w))["status"],"EXHAUSTED")

    def test_frozen_child_blocks_a_whole_tree(self):
        self.assertEqual(solve(request(example(),["b0"]))["status"],"EXHAUSTED")

    def test_manual_bans_and_fixed_special(self):
        w=board(2)
        self.assertEqual(solve(request(w,forbid={"1":[A]}))["moves"],[["1",B]])
        self.assertEqual(solve(request(w,["1"],{"1":[A]}))["status"],"EXHAUSTED")
        w=example()
        del w["ground"]["menus"]["b"]
        w["special"]={"b":A}
        self.assertEqual(solve(request(w))["status"],"EXHAUSTED")

    def test_avoid_enemy_and_require_secondary_change(self):
        w=board(5,(A,B,C))
        w["army"]["units"]["4"].update(side="CW",at=B)
        for k in "0123":
            w["ground"]["menus"][k]=[A,B]
        w["ground"]["menus"]["4"]=[B,C]
        r=solve(request(w))
        self.assertEqual(r["cost"],[2,2])
        self.assertEqual(r["moves"],[["0",B],["4",C]])

    def test_allied_box_is_illegal(self):
        w=independent(4)
        for u in w["army"]["units"].values():
            u["side"]="CW"
        r=solve(request(w))
        self.assertEqual(r["moves"],[["0","A0506"]])
        for k in "012":
            w["ground"]["menus"][k]=[A,"BOX/START"]
        self.assertEqual(solve(request(w,["3"]))["status"],"EXHAUSTED")

    def test_independent_components(self):
        w=board(4,(A,B,C))
        for k in "012":
            w["ground"]["menus"][k]=[A,B]
        w["army"]["units"]["3"]["at"]=C
        w["ground"]["menus"]["3"]=[C]
        r=solve(request(w,forbid={"0":[A]}))
        self.assertEqual(len(r["components"]),2)
        self.assertEqual(r["moves"],[["0",B]])

    def test_input_provenance_and_state(self):
        w=board()
        x=request(w)
        snapshot=deepcopy(x)
        r=solve(x)
        self.assertEqual(x,snapshot)
        r.pop("seal")
        self.assertEqual(digest(r),solve(x)["seal"])
        with self.assertRaises(ValueError):
            m.solve(x,expected=digest({}),budget=100)
        for bad in (0,-1,False,3.0):
            with self.assertRaises(ValueError):
                solve(x,bad)
        for delta in (dict(locked=["0","0"]),dict(forbid={"0":["unknown"]}),dict(locked=["x"]),
                      dict(forbid={"1":[B,B]}),dict(forbid={"1":B}),dict(extra=True)):
            with self.assertRaises(ValueError):
                solve(x|delta)

    def test_exhaustive_reference(self):
        # All 32 patterns of movable units and all assignments on two sites.
        for mask in range(32):
            w=board(5)
            w["army"]["units"]["2"].update(current=None)
            w["services"]["4"].update(pure=True)
            w["ground"]["first"][A][2]=w["ground"]["second"][A][2]="NONE"
            for i in range(5):
                if mask&(1<<i):
                    w["ground"]["menus"][str(i)]=[A]
            if mask==31:
                w["ground"]["menus"]["4"]=[A,B]
            x=request(w,["4"] if mask==31 else [])
            candidates=[]
            keys=sorted(w["services"])
            options=[w["ground"]["menus"][k] if k not in x["locked"] else [A] for k in keys]
            for assignment in product(*options):
                loc=dict(zip(keys,assignment,strict=True))
                check=valid(x,dict(locations=loc))
                if all(p["status"]=="FIT" for p in check["sites"].values()):
                    moves=[[k,t] for k,t in loc.items() if t!=A]
                    candidates.append(([len(moves)]*2,moves))
            r=solve(x)
            if candidates:
                self.assertEqual((r["cost"],r["moves"]),min(candidates))
            else:
                self.assertEqual(r["status"],"EXHAUSTED")

    def test_company_overage_with_zero_cost(self):
        w=board(4)
        for u in w["army"]["units"].values():
            u.update(kind="company",level="company",grade="company",current=None,maximum=None)
        r=solve(request(w))
        self.assertEqual(r["cost"],[1,1])
        self.assertEqual(r["moves"],[["0",B]])

    def test_tie_break_uses_piece_count_after_physical_count(self):
        w=board(4)
        # An active HQ with one battalion weighs four in this artificial table.
        g=w["ground"]
        g["scale"].update(common=5,mountain=3,city=9)
        for k in ("2","3"):
            w["army"]["units"][k]["at"]=A
        w["army"]["units"]["3"].update(kind="hq",level="brigade",grade="brigade",
                                        current=None,maximum=None,slots=[1])
        w["army"]["units"]["2"].update(attached="3",assigned="3")
        r=solve(request(w))
        self.assertEqual(r["cost"],[2,1])
        self.assertEqual(r["moves"],[["3",B]])
