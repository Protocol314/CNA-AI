"""BV. Synthetic one-front garrison, new arrivals and loss sharing."""
from copy import deepcopy
import unittest

from land import atlas, engine, initial, rearguard
from land.kernel import SIDES, Session
from tests_land.test_initial import config as deploy
from tests_land.test_operations import board, settings, lead, send
from tests_land.test_fallback import reload


def force(places="e",first="AX",*,required=1,optional=False,capacity=11,names="rst"):
    other = "CW" if first == "AX" else "AX"
    cells = dict(zip(names,places)) | {"l":"c"}
    catalog,pieces,plans = {},{},{}
    for side in SIDES:
        sites = {k:v for k,v in cells.items() if (side == first) == (k == "l")}
        plans[side] = {"home":dict(at=sites,loads={})}
        for k in sites:
            catalog[k] = dict(side=side,level="battalion",assigned=None,limit=0)
            pieces[k] = dict(physical="piece"+k,kind="line",on_route=False,stack=1,
                             motor=False,combat=True)
    grid = board()
    for cell in grid["cells"].values():
        cell["limit"] = capacity
    data = dict(cells=grid["cells"],edges=grid["edges"])
    c = deploy(board=atlas.build(data,data),catalog=catalog,pieces=pieces,plans=plans,trucks={s:{} for s in SIDES},
               entries=[dict(id=k,sites=[v]) for k,v in cells.items()])
    source = initial.opening(**c)
    g = Session(initial,source,3)
    for side in SIDES:
        send(g,side,"PLACE","home")
    spec = settings(source)
    spec["terrain"]["terrain"]["clear"][3] = capacity
    table = spec["combat"]["tables"]["close"]
    table.update(no_defense_retreat=required,no_defense_dp=1,refused_percent=13)
    for row in table["columns"]:
        if required:
            row["retreat"][required-1] = list(range(2,13))
    if optional:
        spec["terrain"]["zoc_stack"] = 4
    return dict(config=dict(setup=source,seed=3,spec=spec,receipt=g.record()),
                sinks={other:["h"],first:["a"]},reach=3,cap=9,radius=2)


def start(c=None,first="AX",*,seed=0):
    x = force(first=first) if c is None else c
    h = engine.Engine(rearguard.name,rearguard.opening(**x),seed)
    lead(h,first)
    send(h,first,"FINISH_MOVES")
    return h


def contest(c=None,first="AX",*,seed=0):
    h = start(c,first,seed=seed)
    other = "CW" if first == "AX" else "AX"
    for uid,u in sorted(h.state["positions"].items()):
        if u["side"] == other and u["at"] != "d":
            send(h,other,"RETIRE",uid,list(reversed("def"[:ord(u["at"])-ord("d")])))
    send(h,other,"STAY")
    send(h,first,"COMMIT","l","d")
    send(h,first,"ASSAULT","l","d")
    return h


class ArrivalTests(unittest.TestCase):
    def test_occupied_arrival_cannot_be_declined_if_mandatory(self):
        h = start()
        send(h,"CW","RETIRE","r",["d"])
        send(h,"CW","STAY")
        self.assertEqual(h.state["node"],"III.G.3.d")
        self.assertEqual(h.candidates("AX"),[["COMMIT",["l","d"]]])
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.state,reload(h).state)

    def test_optional_new_target_can_be_declined(self):
        h = start(force(optional=True))
        send(h,"CW","RETIRE","r",["d"])
        send(h,"CW","STAY")
        self.assertIn(["COMMIT",["l","d"]],h.candidates("AX"))
        send(h,"AX","DECLINE")
        self.assertEqual(h.state["node"],"REPEAT")
        self.assertEqual(h.record()["cursor"],2)

    def test_automatic_no_roll_no_free_defense(self):
        h = contest()
        self.assertTrue(h.state["contest"]["automatic"])
        self.assertIsNone(h.state["contest"]["differential"])
        self.assertEqual(h.record()["cursor"],2)
        send(h,"CW","ROUTES",{"r":["e"]})
        self.assertEqual(h.state["losses"],dict(l=0,r=0))
        send(h,"CW","CASUALTIES",{})
        s = h.state
        self.assertEqual(s["positions"]["r"]["at"],"e")
        self.assertEqual(s["turn"]["units"]["r"]["spent"],"10")
        self.assertEqual(s["turn"]["units"]["l"]["spent"],"5")
        self.assertEqual(s["turn"]["units"]["l"]["cohesion"],1)
        self.assertEqual(s["turn"]["units"]["r"]["cohesion"],-3)
        self.assertEqual(s["stats"]["r"]["ready"][2],5)
        self.assertEqual(s["stats"]["l"]["ready"][2],4)
        self.assertEqual(h.record()["cursor"],2)
        self.assertEqual(s,reload(h).state)

    def test_refused_distance_no_second_penalty_or_recovery(self):
        h = contest(force(required=2))
        send(h,"CW","ROUTES",{"r":[]})
        self.assertEqual(h.candidates("CW"),[["CASUALTIES",[{"r":2}]]])
        send(h,"CW","CASUALTIES",{"r":2})
        self.assertEqual(h.state["turn"]["units"]["r"]["cohesion"],-3)
        self.assertEqual(h.state["turn"]["units"]["l"]["cohesion"],-2)
        self.assertEqual(h.state["contact"],[["l","r"]])
        self.assertNotIn("d",h.state["vacated"])

    def test_mixed_loss_pool_does_not_add_the_arrivals_strength(self):
        h = contest(force("ed"))
        q = h.state["contest"]
        self.assertFalse(q["automatic"])
        self.assertEqual(q["differential"]["raw_d"],10)
        self.assertEqual(h.record()["cursor"],6)
        send(h,"CW","ROUTES",{"s":["e"],"r":["e"]})
        for loss in ({"s":4},{"r":4},{"r":3,"s":1}):
            self.assertIn(["CASUALTIES",[loss]],h.candidates("CW"))
        send(h,"CW","CASUALTIES",{"r":4})
        s = h.state
        self.assertEqual(s["losses"],dict(l=2,r=4,s=0))
        self.assertEqual(s["stats"]["s"]["ready"][2],4)
        self.assertEqual(s["stats"]["r"]["ready"][2],5)
        self.assertEqual(s,reload(h).state)

    def test_two_arrivals_take_independent_paths_and_no_double_vacancy(self):
        c = force("ef",required=2)
        h = contest(c)
        send(h,"CW","ROUTES",{"r":["e","f"],"s":[]})
        self.assertEqual(h.candidates("CW"),[["CASUALTIES",[{"s":2}]]])
        send(h,"CW","CASUALTIES",{"s":2})
        s = h.state
        self.assertEqual([s["positions"][k]["at"] for k in "rs"],["f","d"])
        self.assertEqual(s["turn"]["units"]["l"]["cohesion"],-2)
        self.assertEqual(s["vacated"],[])
        self.assertEqual(s["contact"],[["l","s"]])

    def test_reversed_side_owns_the_losses(self):
        h = contest(force(first="CW"),"CW")
        self.assertFalse(h.candidates("CW"))
        send(h,"AX","ROUTES",{"r":["e"]})
        send(h,"AX","CASUALTIES",{})
        self.assertEqual(h.state["participated"],["CW"])
        self.assertFalse(h.disposition().strict)
        self.assertEqual(h.state,reload(h).state)

    def test_wrong_plan_or_malformed_claim_cannot_change_any_balance(self):
        h = contest(force("ed"))
        cp = h.checkpoint()
        for plan in ({"r":[]},{"r":[],"s":["f"]},{"r":[],"s":[],"l":[]}):
            with self.assertRaises(ValueError):
                send(h,"CW","ROUTES",plan)
        self.assertEqual(h.checkpoint(),cp)
        send(h,"CW","ROUTES",{"s":["e"],"r":["e"]})
        cp = h.checkpoint()
        for claim in ({"l":4},{"r":True,"s":3},{"s":2},{"s":0,"r":4}):
            with self.assertRaises(ValueError):
                send(h,"CW","CASUALTIES",claim)
        self.assertEqual(h.checkpoint(),cp)

    def test_unsupported_loss_blocks_all_costs_after_selection(self):
        c = force(required=3)
        c["config"]["spec"]["combat"]["tables"]["close"]["refused_percent"] = 23
        h = contest(c)
        before = h.state
        send(h,"CW","ROUTES",{"r":[]})
        send(h,"CW","CASUALTIES",{"r":6})
        self.assertEqual(h.state["reason"],"UNRESOLVED_BC_SIZE")
        for field in ("turn","stats","losses","positions"):
            self.assertEqual(h.state[field],before[field])

    def test_mixed_no_retreat_and_new_obligation(self):
        h = contest(force("ed",required=0))
        send(h,"CW","CASUALTIES",{"s":2,"r":2})
        self.assertEqual(h.state["contact"],[["l","r"],["l","s"]])
        self.assertEqual(h.state["node"],"III.G.4")
        self.assertEqual(h.state,reload(h).state)

    def test_equal_cutoff_preserves_owner_ties(self):
        moves = {"x":1,"y":1,"z":0}
        choices = list(rearguard.allocations({"x":5,"y":5,"z":5},0,moves,10,False))
        self.assertCountEqual(choices,[{"x":1},{"y":1}])

    def test_round_aggregate_and_distinguish_ceiling(self):
        toe = dict(x=7,y=8)
        missed = dict(x=0,y=1)
        for up,expected in ((False,3),(True,4)):
            rows = list(rearguard.allocations(toe,15,missed,13,up))
            self.assertTrue(rows)
            self.assertTrue(all(sum(v.values()) == expected and v.get("y",0)>=1 for v in rows))
        with self.assertRaises(ValueError):
            list(rearguard.allocations(toe,80,missed,21,False))

    def test_unauthorized_restarts_and_costs(self):
        h = contest()
        with self.assertRaises(ValueError):
            engine.Engine(rearguard.name,h.state,0)
        bad = deepcopy(force())
        bad["config"]["spec"]["combat"]["tables"]["close"]["no_defense_dp"] = False
        with self.assertRaises(ValueError):
            rearguard.opening(**bad)

    def test_unencodable_encounter_ids_fail_before_deployment_handoff(self):
        bad = force("ed",names=("r","한"*16))
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_BV_ID"):
            rearguard.opening(**bad)

    def test_shared_transit_is_checked_jointly_before_first_debit(self):
        h = start(force("efe",required=2,capacity=2))
        for k,path in (("r",["d"]),("s",["e","d"])):
            send(h,"CW","RETIRE",k,path)
        send(h,"CW","STAY")
        send(h,"AX","COMMIT","l","d")
        send(h,"AX","ASSAULT","l","d")
        self.assertIn(["ROUTES",[{"r":["e","f"],"s":[]}]],h.candidates("CW"))
        prior = h.checkpoint()
        with self.assertRaises(ValueError):
            send(h,"CW","ROUTES",{"r":["e","f"],"s":["e","f"]})
        self.assertEqual(h.checkpoint(),prior)


    def test_second_cycle_reopens_a_single_stack_without_new_arrivals(self):
        h = contest(force("ed",required=0))
        send(h,"CW","CASUALTIES",{"r":2,"s":2})
        for op in ("LOCK","AGAIN","FINISH_MOVES"):
            send(h,"AX",op)
        send(h,"CW","STAY")
        self.assertEqual(h.candidates("AX"),[["COMMIT",["l","d"]]])
        send(h,"AX","COMMIT","l","d")
        self.assertEqual(h.state["contest"]["contributors"],["r","s"])
        send(h,"AX","ASSAULT","l","d")
        self.assertEqual(h.state["contest"]["differential"]["raw_d"],16)
        send(h,"CW","CASUALTIES",{"r":2,"s":1})
        self.assertEqual(h.state["losses"],dict(l=4,r=4,s=3))
        self.assertEqual(len(h.state["arrival_log"]),2)
        self.assertEqual(h.state,reload(h).state)
