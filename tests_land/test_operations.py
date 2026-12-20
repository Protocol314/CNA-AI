"""One linked command stream over a small fictitious front."""
from copy import deepcopy
import unittest

from land import atlas, initial, operations as game
from land.kernel import Session, digest, replay, SIDES
from tests_land.test_atlas import cell
from tests_land.test_initial import config
from tests_land.test_terrain import catalog
from tests_land.test_weather import table as weather
from tests_land.test_wear import table as wear, stock
from tests_land.test_victory import config as scoring, stock as log


def board(width=8):
    keys = list("abcdefgh"[:width])
    cells = {k:cell(str(i+1),i,0,limit=11) for i,k in enumerate(keys)}
    reading = dict(cells=cells,edges=[[a,b,"",""] for a in keys for b in keys
                   if abs(keys.index(a)-keys.index(b)) == 1])
    return atlas.build(reading,reading)


def status():
    return dict(toe=10,defense=10,close=1,ready=[3,4,5,12],cpa=20,cohesion=-2,
                transport=None,training=False,morale=2)


def settings(start):
    from tests_land.test_battle_link import rates,tables
    units = start["config"]["pieces"]
    climates = weather() | {"seasons":{"warm":[[1,111]]}}
    climates["weather"] = {"warm":{"normal":[11,33]}}
    geo = start["config"]["board"]["cells"]
    sites = {k:dict(section="C",kind="land",capacity=3,well=1,water=20,fuel=30) for k in geo}
    return dict(counters={k:status() for k in units},
                terrain=catalog() | dict(zoc_stack=0,zoc_strength=3,collapse=-7,break_contact=2,
                    disengage=4,route_stack=8,company_max=4,bonus_limit=7,idle_gain=2,
                    vacate_gain=3,static_cpa=6), cycles=2, reserve_dp=2, reach=4,
                weather=dict(rules=climates,calendar=climates["seasons"],sites=sites),
                combat=dict(tables=tables(),rates=rates(),certified=True),
                transport=dict(lots={},chart=wear(),park=[]),
                outcome=dict(config=scoring(),ledger=log()),
                idle=sorted(game.EMPTY), ratings={"1":{"AX":0,"CW":1}})


def prepare(*, ax="a",cw="f", motor="", settings_fn=settings, seed=1):
    places = {"l":ax,"r":cw}
    plans, catalog, pieces, trucks = {},{},{},{}
    for uid,side in zip(places,SIDES,strict=True):
        loads = {uid:{"heavy":5}} if uid == motor else {}
        trucks[side] = {places[uid]:loads[uid]} if loads else {}
        plans[side] = {"start":dict(at={uid:places[uid]},loads=loads)}
        catalog[uid] = dict(side=side,level="battalion",assigned=None,limit=0)
        pieces[uid] = dict(physical="token"+uid,kind="line",on_route=False,stack=1,
                           motor=uid == motor,combat=True)
    start = initial.opening(**config(board=board(),catalog=catalog,
        entries=[dict(id=k,sites=[v]) for k,v in places.items()],pieces=pieces,plans=plans,
        trucks=trucks))
    deploy = Session(initial,start,seed)
    for side in reversed(SIDES):
        deploy.submit(side,deploy.version,side,"PLACE",["start"])
    spec = settings_fn(start)
    if motor:
        spec["transport"]["lots"][motor] = dict(stock=stock(unit=motor),required=1,allowance="9")
        spec["counters"][motor]["transport"] = 15
    return dict(setup=start,seed=seed,receipt=deploy.record(),spec=spec)


def send(h,actor,op,*args):
    return h.submit(f"q{h.version}",h.version,actor,op,list(args))


def lead(h,first="AX"):
    send(h,"AX","FIRST",first)
    send(h,"AX","DETERMINE")
    send(h,first,"START")


def walk(*destinations):
    return [[k,""] for k in destinations]


def close(h,side):
    send(h,side,"FINISH_MOVES")
    send(h,side,"END")
    send(h,side,"HANDOFF")


class LinkedOperations(unittest.TestCase):
    def test_binding_eliminates_arbitrary_positions_and_controlled_restarts(self):
        c = prepare()
        for patch in (lambda c:c["receipt"]["events"].pop(),
                      lambda c:c["spec"]["idle"].pop(),
                      lambda c:c["spec"]["counters"]["l"].update(at="b"),
                      lambda c:c["spec"]["counters"].pop("r"),
                      lambda c:c["spec"]["terrain"].update(route_stack=4),
                      lambda c:c["spec"]["weather"]["sites"].pop("c"),
                      lambda c:c["spec"]["outcome"]["config"]["network"].update(complete=False)):
            bad = deepcopy(c)
            patch(bad)
            with self.subTest(change=patch), self.assertRaises(ValueError):
                game.opening(**bad)
        start = game.opening(**c)
        session = Session(game,start)
        lead(session)
        with self.assertRaises(ValueError):
            Session(game,session.state)
        forged = deepcopy(start)
        forged["positions"]["r"]["at"] = "e"
        with self.assertRaises(ValueError):
            Session(game,forged)

    def test_single_atomic_move_then_handoff_and_one_joint_close(self):
        start = game.opening(**prepare())
        h = Session(game,start,12)
        self.assertEqual(h.state["node"],"III.A")
        self.assertNotIn("r",h.observe("AX")["positions"])
        lead(h)
        send(h,"AX","MARCH","l",walk("b","c"))
        self.assertEqual(h.state["positions"]["l"]["at"],"c")
        self.assertEqual(h.state["turn"]["units"]["l"]["spent"],"6")
        self.assertFalse(any(op=="MARCH" for op,_ in h.candidates("AX")))
        old = h.record()
        for actor,op,args in (("CW","MARCH",["r",walk("e")]),("AX","MARCH",["l",walk("b")]),
                              ("AX","END",[]),("AX","VICTORY",["CW"])):
            with self.assertRaises(ValueError):
                send(h,actor,op,*args)
        self.assertEqual(h.record(),old)
        close(h,"AX")
        self.assertEqual(h.state["turn"]["units"]["l"]["spent"],"6")
        send(h,"CW","START")
        close(h,"CW")
        self.assertEqual(h.state["status"],"OS_COMPLETE")
        self.assertIsNone(h.state["terminal"])
        self.assertEqual(h.state["turn"]["units"]["l"]["spent"],"0")
        self.assertEqual(h.state["turn"]["units"]["r"]["cohesion"],0)
        self.assertEqual(h.state["turn"]["units"]["l"]["cohesion"],-2)
        self.assertFalse(any(h.candidates(k) for k in SIDES))
        self.assertEqual(replay(game,start,12,h.record()).state,h.state)

    def test_contact_response_and_mandatory_settlement_before_end(self):
        start = game.opening(**prepare(cw="d"))
        h = Session(game,start,19)
        lead(h)
        send(h,"AX","MARCH","l",walk("b","c"))
        self.assertEqual(h.state["node"],"REACT")
        self.assertEqual(h.candidates("AX"),[])
        send(h,"CW","PASS")
        send(h,"AX","FINISH_MOVES")
        self.assertEqual(h.candidates("AX"),[["ASSAULT",["l","r"]]])
        send(h,"AX","ASSAULT","l","r")
        self.assertEqual(h.state["status"],"RUNNING")
        self.assertEqual([h.state["stats"][k]["toe"] for k in "lr"],[8,8])
        self.assertEqual(h.state["turn"]["units"]["l"]["spent"],"11")
        self.assertIn(h.state["turn"]["units"]["r"]["spent"],("3","4"))
        self.assertGreaterEqual(h.record()["cursor"],6)
        self.assertEqual(replay(game,start,19,h.record()).state,h.state)

    def test_break_contact_clears_both_ends_and_avoids_second_surcharge(self):
        c = prepare(ax="b",cw="c")
        for row in c["spec"]["combat"]["tables"]["close"]["columns"]:
            row["engage"] = list(range(2,13))
        h = Session(game,game.opening(**c),19)
        lead(h)
        send(h,"AX","FINISH_MOVES")
        send(h,"AX","ASSAULT","l","r")
        self.assertEqual(h.state["engaged"],["l","r"])
        send(h,"AX","LOCK")
        send(h,"AX","AGAIN")
        send(h,"AX","MARCH","l",walk("a"))
        self.assertEqual(h.state["engaged"],[])
        close(h,"AX")
        send(h,"CW","START")
        send(h,"CW","MARCH","r",walk("d"))
        self.assertEqual(h.state["turn"]["units"]["r"]["spent"],"7")

    def test_weather_and_reserve_restrict_real_paths(self):
        c = prepare()
        h = Session(game,game.opening(**c),4)
        send(h,"AX","FIRST","AX")
        self.assertEqual(h.candidates("AX"),[["DETERMINE",[]]])
        send(h,"AX","DETERMINE")
        send(h,"AX","HOLD","l")
        send(h,"AX","START")
        options = [args for op,args in h.candidates("AX") if op == "MARCH"]
        self.assertEqual(options,[["l",walk("b")]])
        self.assertEqual(h.record()["cursor"],2)

    def test_vehicle_unknown_fields_and_fuel_limits(self):
        c = prepare(motor="l")
        c["spec"]["transport"]["lots"]["l"]["stock"]["proof"] = "private"
        with self.assertRaises(ValueError):
            game.opening(**c)
        c = prepare(motor="l")
        c["spec"]["counters"]["l"]["ready"][3] = 4
        h = Session(game,game.opening(**c))
        lead(h)
        self.assertFalse(any(op == "MARCH" for op,_ in h.candidates("AX")))

    def test_vehicle_stop_pays_once_and_tracks_hull_and_range(self):
        origin = game.opening(**prepare(motor="l"))
        for seed in (1,5,7,8):
            h = Session(game,origin,seed)
            lead(h)
            send(h,"AX","MARCH","l",walk("b"))
            self.assertEqual(h.state["vehicles"]["l"]["allowance"],"4")
            self.assertEqual(h.state["turn"]["units"]["l"]["spent"],"5")
            send(h,"AX","FINISH_MOVES")
            lot = h.state["vehicles"]["l"]["stock"]
            self.assertEqual(lot["bp"],"7")
            self.assertEqual(lot["ready"]+sum(h.state["broken"]["l"].values()),5)
            self.assertEqual(replay(game,origin,seed,h.record()).state,h.state)

    def test_zero_cpa_reaction_and_unresolved_surrender(self):
        c = prepare(cw="d",motor="r")
        c["spec"]["counters"]["r"]["cpa"] = 0
        h = Session(game,game.opening(**c))
        lead(h)
        send(h,"AX","MARCH","l",walk("b","c"))
        self.assertEqual(h.candidates("CW"),[["PASS",[]]])
        c = prepare(cw="d")
        c["spec"]["counters"]["r"]["cohesion"] = -7
        h = Session(game,game.opening(**c))
        lead(h)
        self.assertNotIn(["MARCH",["l",walk("b","c")]],h.candidates("AX"))
        self.assertIn(["MARCH",["l",walk("b")]],h.candidates("AX"))

    def test_motorized_response_interrupts_a_route_without_projected_zone(self):
        c = prepare(cw="d",motor="r")
        c["spec"]["terrain"]["zoc_stack"] = 1
        h = Session(game,game.opening(**c))
        lead(h)
        send(h,"AX","MARCH","l",walk("b","c"))
        self.assertIn(["REACT",["r",walk("e")]],h.candidates("CW"))

    def test_reaction_has_a_distinct_owner_and_budget(self):
        c = prepare(cw="d",motor="r")
        h = Session(game,game.opening(**c))
        lead(h)
        send(h,"AX","MARCH","l",walk("b","c"))
        self.assertIn(["REACT",["r",walk("e")]],h.candidates("CW"))
        send(h,"CW","REACT","r",walk("e"))
        self.assertEqual(h.state["positions"]["r"]["at"],"e")
        self.assertEqual(h.state["vehicles"]["r"]["allowance"],"4")
        send(h,"AX","FINISH_MOVES")
        self.assertEqual(h.state["node"],"REPEAT")

    def test_conflicted_calendar_demands_a_bound_development_choice(self):
        c = prepare()
        settings = c["spec"]["weather"]
        settings["calendar"] = {"wet":[[1,111]]}
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_AV_CONFLICT"):
            game.opening(**c)
        settings["dev_rows"] = {"1":"warm"}
        h = Session(game,game.opening(**c))
        lead(h)
        self.assertEqual(h.state["conditions"]["mode"],"DEV_ROW")
        settings["dev_rows"]["1"] = "missing"
        with self.assertRaises(ValueError):
            game.opening(**c)

    def test_missing_prices_and_incomplete_charts_fail_before_movement(self):
        for key in ("divisor","columns","ratio","loss","prisoners","dp","gaps",
                    "rates","break_contact","disengage"):
            c = prepare(ax="b",cw="c")
            v = c["spec"]
            if key in v["terrain"]:
                v["terrain"].pop(key)
            elif key == "rates":
                v["combat"]["rates"].clear()
            else:
                v["combat"]["tables"]["close"].pop(key)
            with self.subTest(key=key), self.assertRaises(ValueError):
                game.opening(**c)

    def test_bad_corrections_and_captivity_cells(self):
        for patch in (dict(prisoners=[False]*6),dict(prisoners=[101]*6),
                      dict(gaps=[[55,"attack",13,14]]),dict(gaps=[[0,"attack",9,10]]),
                      dict(correction=dict(column=True,printed=12,corrected=13,id="x"))):
            c = prepare()
            c["spec"]["combat"]["tables"]["close"].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                game.opening(**c)

    def test_no_firing_capacity_and_spent_ammunition(self):
        for n in (None,0,2):
            c = prepare(ax="c",cw="d")
            c["spec"]["counters"]["r"]["ready"] = None if n is None else [1,2,n,8]
            h = Session(game,game.opening(**c))
            lead(h)
            send(h,"AX","FINISH_MOVES")
            if not n:
                self.assertEqual(h.state["status"],"BLOCKED")
            else:
                send(h,"AX","ASSAULT","l","r")
                self.assertEqual(h.state["stats"]["r"]["ready"][2],1)

    def test_voluntary_attack_without_projected_zone(self):
        c = prepare(ax="c",cw="d")
        c["spec"]["terrain"]["zoc_stack"] = 1
        h = Session(game,game.opening(**c))
        lead(h)
        self.assertIn(["ATTACK",["l","r"]],h.candidates("AX"))
        send(h,"AX","ATTACK","l","r")
        self.assertEqual(h.candidates("AX"),[["ASSAULT",["l","r"]]])
        send(h,"AX","ASSAULT","l","r")
        self.assertEqual(sum(h.state["losses"].values()),4)

    def test_no_certification_freezes_pending_battle(self):
        c = prepare(ax="c",cw="d")
        c["spec"]["combat"]["certified"] = False
        h = Session(game,game.opening(**c))
        lead(h)
        send(h,"AX","FINISH_MOVES")
        self.assertEqual(h.state["status"],"BLOCKED")
        self.assertIsNone(h.state["terminal"])
        self.assertFalse(any(h.candidates(side) for side in SIDES))
        self.assertEqual(sum(h.state["losses"].values()),0)

    def test_input_aliases_and_private_values(self):
        cfg = prepare()
        start = game.opening(**cfg)
        mark = digest(start)
        cfg["spec"]["counters"]["l"]["toe"] = 1
        self.assertEqual(digest(start),mark)
        h = Session(game,start)
        observation = h.observe("CW")
        for field in ("config","receipt","stats","held","scores","ledger","via"):
            self.assertNotIn(field,observation)
        observation["positions"].clear()
        self.assertIn("r",h.state["positions"])
