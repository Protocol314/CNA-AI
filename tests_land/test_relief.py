from copy import deepcopy
import unittest

from land import relief
from land.kernel import digest
from tests_land.test_victory import config,unit


def snapshot(supply=0,truck=3):
    c = config()
    for edge in c["network"]["truck"]:
        edge[2] = truck
    return dict(config=c,tariffs=[["g","h",supply]])


def trial(gt=1,cost=0,truck=3):
    frame = snapshot(cost,truck)
    cells = {k:unit(k) for k in "abc"}
    stages = [[dict(network="n",units=deepcopy(cells))] for _ in range(3)]
    return dict(gt=gt,proof=digest("events"),complete=True,nets={"n":frame},
                stages=stages,close=deepcopy(stages[-1][-1]))


def examine(v):
    return relief.review(v,expected=digest(v))


class ReliefTests(unittest.TestCase):
    def test_reachable_witness_with_alternate_base(self):
        s = snapshot(7)
        n = s["config"]["network"]
        n["supply"].extend([["g","f"],["f","h"]])
        s["tariffs"].extend([["g","f",1],["f","h",2]])
        q = relief.costs(s)
        self.assertEqual(q["truck"]["a"],3)
        self.assertEqual(q["known"]["a"],6)
        self.assertEqual(q["lower"]["a"],6)

    def test_best_dump_can_change(self):
        s = snapshot(10)
        n = s["config"]["network"]
        n["dumps"].append("f")
        n["supply"].append(["g","f"])
        n["truck"].append(["a","f",5])
        s["tariffs"].append(["g","f",1])
        q = relief.costs(s)
        self.assertEqual(q["truck"]["a"],3)
        self.assertEqual(q["known"]["a"],6)

    def test_reversed_supply_is_not_usable(self):
        s = snapshot()
        s["config"]["network"]["supply"] = [["h","g"]]
        s["tariffs"] = [["h","g",3]]
        self.assertEqual(relief.costs(s)["known"],{})

    def test_unknown_is_not_a_free_connection(self):
        s = snapshot(None)
        c = relief.costs(s)
        self.assertEqual(c["lower"]["a"],3)
        self.assertNotIn("a",c["known"])
        self.assertEqual(examine(trial(cost=None))["status"],"UNRESOLVED")

    def test_complete_gt_may_not_cross_turn(self):
        t = trial()
        self.assertEqual(examine(t)["status"],"AX")
        t["stages"][0].insert(0,dict(network="n",units={}))
        self.assertEqual(examine(t)["status"],"CONTINUE")

    def test_reoccupied_after_one_gap(self):
        t = trial()
        t["stages"][1].append(dict(network="n",units={"x":unit("a")}))
        r = examine(t)
        self.assertEqual(r["status"],"CONTINUE")
        self.assertFalse(r["held"])

    def test_simultaneous_replacement(self):
        t = trial()
        v = t["stages"][1][0]["units"]
        v["new"] = v.pop("a")
        self.assertEqual(examine(t)["status"],"AX")

    def test_threshold_inclusive_and_ambiguous_outcome(self):
        self.assertEqual(examine(trial(cost=4))["status"],"AX")
        r = examine(trial(cost=5))
        self.assertEqual(r["status"],"UNRESOLVED")
        self.assertEqual(r["at"],[1,3,1])
        self.assertEqual(examine(trial(3,1))["status"],"AX")
        self.assertEqual(examine(trial(3,2))["status"],"UNRESOLVED")

    def test_first_claim_is_absorbing(self):
        v = trial(3,0,4)
        v["stages"][0].append(dict(network="n",units={}))
        r = examine(v)
        self.assertEqual(r["status"],"CW")
        self.assertEqual(r["at"],[3,1,1])
        self.assertFalse(r["approved"])

    def test_tie_at_final_change_never_grants(self):
        v = trial(3,0,3)
        v["nets"]["m"] = snapshot(0,5)
        v["close"]["network"] = "m"
        r = examine(v)
        self.assertEqual(r["status"],"UNRESOLVED")
        self.assertEqual(r["reason"],"SIMULTANEOUS")

    def test_os3_opening_or_last_change_is_still_pre_close(self):
        v = trial(3,0,3)
        v["nets"]["m"] = snapshot(0,5)
        v["close"]["network"] = "m"
        v["stages"][2][-1]["network"] = "m"
        for _ in range(2):
            r = examine(v)
            self.assertEqual((r["at"],r["status"]),([3,3,0],"CW"))
            v["stages"][2].append(deepcopy(v["close"]))
        del v["close"]
        with self.assertRaises(ValueError):
            examine(v)

    def test_uncertain_price_irrelevant_if_bound_already_exceeded(self):
        self.assertEqual(examine(trial(3,None,9))["status"],"CW")

    def test_incomplete_history_cannot_establish_occupation(self):
        for patch in (dict(complete=False),dict(stages=[[],[],[]]),dict(gt=112)):
            with self.assertRaises(ValueError):
                examine(trial()|patch)

    def test_bad_or_extraneous_tariffs(self):
        for rows in ([],[["h","g",1]],[["g","h",False]],[["g","h",0],["g","h",1]]):
            with self.assertRaises(ValueError):
                relief.costs(snapshot()|dict(tariffs=rows))

    def test_cannot_move_goal_or_change_scale(self):
        for k,x in (("goals",[["a"],["b"]]),("scale",3)):
            v = trial()
            v["nets"]["two"] = snapshot()
            v["nets"]["two"]["config"][k] = x
            v["stages"][1][0]["network"] = "two"
            with self.assertRaises(ValueError):
                examine(v)

    def test_post_terminal_corruption_and_wrong_seal(self):
        v = trial(3,0,8)
        with self.assertRaises(ValueError):
            relief.review(v,expected=digest({}))
        v["close"]["units"]["a"]["site"] = "nowhere"
        with self.assertRaises(ValueError):
            examine(v)


    def test_cyclic_networks_against_separate_distance_matrices(self):
        from random import Random
        rng = Random(276531)
        for _ in range(64):
            s = snapshot()
            n = s["config"]["network"]
            keys = n["sites"]
            n["bases"] = rng.sample(keys,rng.randint(0,3))
            n["dumps"] = rng.sample(keys,rng.randint(0,4))
            n["supply"] = [[i,j] for i in keys for j in keys if i != j and rng.randrange(5) == 0]
            s["tariffs"] = [[i,j,rng.choice([None,0,3,10**30])] for i,j in n["supply"]]
            n["truck"] = [[i,j,rng.randrange(4)] for i in keys for j in keys
                          if i != j and rng.randrange(5) == 0]

            def matrix(edges):
                m = {(k,k):0 for k in keys}
                m.update({(i,j):p for i,j,p in edges})
                for k in keys:
                    for i in keys:
                        for j in keys:
                            if (i,k) in m and (k,j) in m:
                                length = m[i,k]+m[k,j]
                                m[i,j] = min(m.get((i,j),length),length)
                return m

            q = relief.costs(s)
            road = matrix(n["truck"])
            for mode in q:
                m = matrix([(i,j,0 if mode == "truck" or w is None else w)
                            for i,j,w in s["tariffs"] if w is not None or mode != "known"])
                expected = {}
                for i in keys:
                    via = [road[i,d]+m[b,d] for d in n["dumps"] for b in n["bases"]
                           if (i,d) in road and (b,d) in m]
                    if via:
                        expected[i] = min(via)
                self.assertEqual(q[mode],expected)

    def test_air_and_coast_cannot_replace_ground_or_deny_claim(self):
        for k in ("air","coastal","support"):
            t = trial(3)
            for changes in t["stages"]:
                for item in changes:
                    for u in item["units"].values():
                        u["kind"] = k
            r = examine(t)
            self.assertEqual((r["held"],r["status"]),(k=="support","CW"))

    def test_identical_outcome_with_different_best_eligible_costs(self):
        s = snapshot(None)
        n = s["config"]["network"]
        n["supply"].extend([["g","f"],["f","h"]])
        s["tariffs"].extend([["g","f",2],["f","h",1]])
        t = trial()
        t["nets"]["n"] = s
        self.assertEqual(examine(t)["status"],"AX")


    def test_site_inventory_and_allegiance_stay_bound(self):
        t = trial()
        t["stages"][1][0]["units"]["a"]["side"] = "CW"
        with self.assertRaises(ValueError):
            examine(t)
        v = trial()
        v["nets"]["m"] = snapshot()
        n = v["nets"]["m"]["config"]["network"]
        n["sites"].reverse()
        v["stages"][2][-1]["network"] = "m"
        self.assertEqual(examine(v)["status"],"AX")
        n["sites"].append("extra")
        with self.assertRaises(ValueError):
            examine(v)
