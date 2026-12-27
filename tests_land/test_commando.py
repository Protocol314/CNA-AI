"""CS. Synthetic calendar, CP, replacement stock and aircraft. No published rates."""
from copy import deepcopy
import unittest

from land import commando as c, engine
from land.kernel import digest


def route(n=1):
    rules = dict(faces=3,sas=[20,20,20],base=9,sea_block=7,sea_cost=2,air_cost=4,
                 supply_duration=2,raid_cost=3,raid_gap=3,escort_cpa=18,
                 replacement_cost=2,training_period=4)
    stages = [dict(target="open",before=0,after=0,supplied=True,escort=None,
                   return_home=False,train=True) for _ in range(n)]
    dates = [[1+i//48,i%48//4+1,i%4+1] for i in range(46,54)]
    return dict(proof=digest("fixture"),rules=rules,dates=dates,first=0,previous=None,
                mode="land",motor=False,distance=0,coastal=False,stages=stages,
                air={"fast":{"u":10,"v":15},"slow":{"u":5}},toe=4,maximum=5,
                reserve=5,trained=0,loss=0,refit=False)


def start(v,seed=7):
    return engine.Engine(c.name,c.opening(v,expected=digest(v)),seed)


def act(g,op="RAID",*a):
    return g.submit("step"+str(g.version),g.version,"CW",op,list(a))


class Commando(unittest.TestCase):
    def test_same_roll_each_make_type(self):
        h = start(route())
        act(h)
        self.assertEqual(h.state["air"],{"fast":{"u":8,"v":12},"slow":{"u":4}})
        self.assertEqual(h.state["phase"],"END")
        self.assertEqual(sum(d["accepted"] for d in h.record()["events"][0]["draws"]),1)
        self.assertEqual(h.candidates("CW"),[])

    def test_rounding_dispute_keeps_all_comparisons(self):
        v = route()
        v["air"] = {"f":{"a":3,"b":2}}
        h = start(v)
        act(h)
        s = h.state
        self.assertEqual(s["phase"],"UNRESOLVED")
        self.assertIsNone(s["air"])
        self.assertEqual([p["f"] for p in s["variants"].values() if p==v["air"]],[v["air"]["f"]])
        self.assertEqual(s["variants"]["NEAREST"]["f"],{"a":2,"b":2})
        self.assertEqual(s["variants"]["UP"]["f"],{"a":2,"b":1})
        self.assertEqual(s["held"],[0])
        self.assertEqual(h.candidates("CW"),[])

    def test_hidden_ambiguity_does_not_change_timing_or_draws(self):
        a,b = route(9),route(9)
        b["air"] = {"secret":{"id":1}}
        g,h = start(a),start(b)
        for i in range(9):
            self.assertEqual(g.observe("CW"),h.observe("CW"))
            self.assertEqual(g.candidates("CW"),h.candidates("CW"))
            self.assertEqual(h.observe("AX"),{"version":i})
            for game in (g,h):
                act(game,"RAID" if i in (0,6) else "PASS")
        self.assertEqual(h.observe("CW"),g.observe("CW"))
        self.assertEqual(h.state["variants"]["UP"]["secret"]["id"],0)
        self.assertEqual(h.state["held"],[0,6])
        self.assertEqual(g.record()["cursor"],h.record()["cursor"])

    def test_one_per_month_and_elapsed_both_required(self):
        h = start(route(7))
        act(h)
        for i in range(1,6):
            self.assertEqual(h.candidates("CW"),[["PASS",[]]])
            act(h,"PASS")
        act(h)
        self.assertEqual(h.state["last"],6)

    def test_previous_month_insufficient_gap(self):
        v = route(2)
        v.update(previous=3,first=6)
        h = start(v)
        self.assertEqual(h.candidates("CW"),[["PASS",[]]])
        act(h,"PASS")
        act(h)
        self.assertEqual(h.state["last"],7)

    def test_last_window_and_same_month_in_other_year(self):
        v = route()
        v.update(dates=[[1+i//48,i%48//4+1,i%4+1] for i in range(111)],
                 first=332,previous=332-144)
        h = start(v)
        self.assertEqual(h.observe("CW")["date"],[111,3])
        act(h)
        self.assertEqual(h.candidates("CW"),[])
        v["stages"] *= 2
        with self.assertRaises(ValueError):
            start(v)

    def test_fractional_history_stays_open_even_after_convergence(self):
        v = route(7)
        v["air"] = {"fleet":{"m":1}}
        v["rules"].update(faces=2,sas=[50,100])
        def trial(seq):
            s = c.opening(v,expected=digest(v))
            for i in range(7):
                c.apply(s,"CW","RAID" if i in (0,6) else "PASS",[],lambda n: next(seq))
            return s
        s = trial(iter([1,2]))
        self.assertEqual(s["phase"],"UNRESOLVED")
        self.assertIsNone(s["air"])
        self.assertTrue(all(a["fleet"]["m"]==0 for a in s["variants"].values()))
        self.assertEqual(trial(iter([2,1]))["phase"],"END")

    def test_unavailable_window_never_rolls(self):
        for target in ("guarded","away"):
            v = route(2)
            v["stages"][0]["target"] = target
            h = start(v)
            with self.assertRaisesRegex(ValueError,"ILLEGAL_ORDER"):
                act(h)
            act(h,"PASS")
            self.assertEqual(h.record()["cursor"],0)
            act(h)

    def test_unknown_air_stock_does_not_gate_legality(self):
        v = route()
        v["air"] = {}
        h = start(v)
        act(h)
        self.assertEqual(h.state["air"],{})
        self.assertEqual(h.state["phase"],"END")

    def test_sea_ceil_and_post_movement(self):
        for d,cost in ((1,2),(7,2),(8,4),(14,4)):
            v = route()
            v.update(mode="sea",coastal=True,distance=d)
            v["stages"][0].update(before=1,after=1)
            h = start(v)
            act(h)
            self.assertEqual(h.state["spent"],cost+5)

    def test_no_free_movement(self):
        v = route()
        v.update(mode="air")
        v["stages"][0].update(before=1,after=2)
        h = start(v)
        self.assertEqual(h.candidates("CW"),[["PASS",[]]])
        act(h,"PASS")
        self.assertEqual(h.state["spent"],7)

    def test_transport_policy(self):
        for kw in (dict(mode="sea",distance=1),dict(mode="air",motor=True),
                   dict(mode="land",distance=2),dict(mode="sea",distance=1,motor=True,coastal=True),
                   dict(mode="air",distance=1),dict(mode="sea",distance=100,coastal=True)):
            v = route()
            v.update(kw)
            with self.assertRaises(ValueError):
                start(v)

    def test_supply_includes_arrival(self):
        for mode in ("air","sea"):
            v = route(3)
            v.update(mode=mode,distance=int(mode=="sea"),coastal=mode=="sea")
            for w in v["stages"][:2]:
                w["supplied"] = False
            h = start(v)
            for expected in (True,True,False):
                self.assertEqual(h.observe("CW")["automatic"],expected)
                act(h,"PASS")
            v["stages"][2]["supplied"] = False
            with self.assertRaisesRegex(ValueError,"SUPPLY"):
                start(v)

    def test_land_no_automatic_supply(self):
        v = route()
        v["stages"][0].update(supplied=False)
        with self.assertRaisesRegex(ValueError,"SUPPLY"):
            start(v)

    def test_new_escort_does_not_reprice_earlier_movement(self):
        v = route()
        v["stages"][0].update(before=7,after=3,escort="alpha")
        h = start(v)
        self.assertEqual(h.candidates("CW"),[["PASS",[]]])
        act(h,"PASS")
        self.assertTrue(h.state["hidden"])
        self.assertEqual(h.state["spent"],10)

    def test_escort_must_continue_until_return(self):
        v = route(3)
        v["stages"][0].update(escort="x",after=11)
        v["stages"][1].update(escort="x",before=12,target="away",return_home=True)
        h = start(v)
        act(h)
        self.assertTrue(h.state["hidden"])
        act(h,"PASS")
        self.assertFalse(h.state["hidden"])
        for replacement in (None,"y"):
            v["stages"][1].update(escort=replacement)
            with self.assertRaisesRegex(ValueError,"ESCORT"):
                start(v)

    def test_reject_unsupported_escort(self):
        v = route(2)
        v["stages"][0].update(escort="one")
        v["stages"][1].update(escort="one")
        with self.assertRaisesRegex(ValueError,"HIDDEN"):
            start(v)
        v["stages"][1]["target"] = "away"
        v["motor"] = True
        with self.assertRaisesRegex(ValueError,"ESCORT"):
            start(v)

    def test_trainees_accounted_after_losses(self):
        v = route(2)
        v.update(trained=2,refit=True,loss=1)
        h = start(v)
        act(h)
        act(h,"PASS")
        self.assertEqual(h.state["phase"],"REFIT")
        self.assertEqual(h.candidates("CW"),[["REFIT",[i]] for i in range(3)])
        act(h,"REFIT",2)
        self.assertEqual((h.state["toe"],h.state["reserve"]),(5,1))
        self.assertEqual(h.candidates("CW"),[])

    def test_training_interrupted(self):
        v = route(3)
        v.update(trained=3,refit=True)
        v["stages"][1]["train"] = False
        h = start(v)
        for _ in range(3):
            act(h,"PASS")
        self.assertEqual(h.state["trained"],1)
        self.assertEqual(h.state["phase"],"END")

    def test_total_loss_precludes_rebuilding(self):
        v = route()
        v.update(loss=4,trained=10,refit=True)
        h = start(v)
        act(h)
        self.assertEqual(h.state["toe"],0)
        self.assertEqual(h.candidates("CW"),[])
        self.assertEqual(h.state["reserve"],5)

    def test_cannot_replace_while_away(self):
        v = route()
        v.update(refit=True,trained=6)
        v["stages"][0].update(escort="x")
        with self.assertRaises(ValueError):
            start(v)

    def test_invalid_clocks(self):
        for patch in (dict(first=True),dict(first=0,previous=0),dict(first=2,previous=True),
                      dict(first=23),dict(first=-1),dict(stages=[]),dict(dates=[[1,1,1]]*2)):
            v = route(2)
            v.update(patch)
            with self.assertRaises(ValueError):
                start(v)

    def test_bad_inputs(self):
        for kw in (dict(air={"a":{}}),dict(air={"a":{"b":True}}),dict(air={" ":{"b":1}}),
                   dict(air={"a":{"b":0}}),dict(trained=True),dict(toe=0),dict(loss=5),
                   dict(proof="bad"),dict(toe=6),dict(mode="drop"),dict(rules=None)):
            v = route()
            v.update(kw)
            with self.assertRaises(ValueError):
                start(v)

    def test_impossible_intermediate_stocks_and_finality(self):
        v = route()
        v["air"] = {"t":{"m":1}}
        h = start(v)
        act(h)
        for bad in (dict(phase="END"),dict(phase="REFIT"),dict(held=[1]),
                    dict(toe=6),dict(reserve=0),dict(hidden=True),dict(source="{}")):
            with self.assertRaises(ValueError):
                c.validate(h.state | bad)
        for impossible in (-1,False,2):
            s = h.state
            s["variants"]["UP"]["t"]["m"] = impossible
            with self.assertRaises(ValueError):
                c.validate(s)

    def test_unused_rate_also_checked(self):
        for invalid in ([0,0,False],[0,0,-1],[3,4,101],[3,4],[]):
            v = route()
            v["rules"]["sas"] = invalid
            with self.assertRaises(ValueError):
                start(v)

    def test_state_and_input_separation(self):
        v = route()
        s = c.opening(v,expected=digest(v))
        v["air"]["fast"]["v"] = 0
        h = engine.Engine(c.name,s,2)
        act(h)
        self.assertEqual(h.state["air"]["fast"]["v"],12)

    def test_shared_input_groups_and_die_bound(self):
        v = route()
        same = {"m":5}
        v["air"] = {"A":same,"B":same}
        s = c.opening(v,expected=digest(v))
        c.apply(s,"CW","RAID",[],lambda faces:1)
        c.validate(s)
        self.assertEqual(s["air"],{"A":{"m":4},"B":{"m":4}})
        for die in (False,True,None,-1,0,4):
            with self.assertRaises(ValueError):
                c.validate(s | dict(die=die))

    def test_manifest_replay_and_unearned_continuation(self):
        v = route(3)
        with self.assertRaises(ValueError):
            c.opening(v,expected=digest("no"))
        g = start(v)
        act(g)
        r = g.checkpoint()
        h = engine.restore(r,expected=digest(r))
        self.assertEqual(g.state,h.state)
        with self.assertRaises(ValueError):
            engine.Engine(c.name,h.state,7)
        f = deepcopy(r)
        f["record"]["events"][0]["draws"][0]["raw"] ^= 1
        with self.assertRaises(ValueError):
            engine.restore(f,expected=digest(f))

    def test_rejected_actions_atomic(self):
        g = start(route())
        initial = g.record()
        for actor,op,a in (("CW","RAID",[1]),("AX","RAID",[]),("CW","REFIT",[1])):
            with self.assertRaises(ValueError):
                g.submit("1",0,actor,op,a)
            self.assertEqual(g.record(),initial)
        self.assertFalse(g.integrated)
        self.assertNotIn(c.name,engine.packages())
        self.assertIn(c.name,engine.packages(review=True))
        self.assertEqual(g.disposition().outcome,"ORDER")
