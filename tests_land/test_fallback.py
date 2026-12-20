"""Fabricated costs, ordinary infantry, abstract clear corridor."""
from copy import deepcopy
import unittest

from land import engine, fallback
from land.kernel import digest
from tests_land.test_operations import close, lead, prepare, send, walk


def front(required=1,**options):
    cfg = prepare(ax="c",cw="d")
    cfg["spec"]["terrain"]["zoc_stack"] = 1
    table = cfg["spec"]["combat"]["tables"]["close"]
    for row in table["columns"]:
        if required:
            row["retreat"][required-1] = list(range(2,13))
    return dict(config=cfg,sinks={"CW":["h"],"AX":["a"]}) | options


def begin(c=None,first="AX"):
    start = fallback.opening(**(front() if c is None else c))
    h = engine.Engine(fallback.name,start,0)
    lead(h,first)
    a,d = ("l","r") if first=="AX" else ("r","l")
    send(h,first,"ATTACK",a,d)
    send(h,first,"ASSAULT",a,d)
    return h


def reload(h):
    cp = h.checkpoint()
    return engine.restore(cp,expected=digest(cp))


class FallbackTests(unittest.TestCase):
    def test_block_without_certified_direction_and_retain_roll(self):
        h = begin(front(sinks={}))
        self.assertEqual(h.state["reason"],"UNRESOLVED_BT_SUPPLY")
        self.assertEqual(h.state["failed_duel"]["result"]["retreat"],1)
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.state["losses"],{"l":0,"r":0})
        self.assertEqual(h.record()["cursor"],6)
        self.assertEqual(h.state,reload(h).state)

    def test_defender_alone_chooses_on_the_same_clock(self):
        h = begin()
        self.assertEqual(h.candidates("AX"),[])
        self.assertIn(["FALL_BACK",[["e"]]],h.candidates("CW"))
        self.assertIn(["FALL_BACK",[[]]],h.candidates("CW"))
        self.assertEqual(h.state["node"],"III.G.3.f")
        self.assertEqual(h.observe("CW")["required"],1)
        self.assertEqual(h.observe("AX")["required"],None)
        self.assertNotIn("sinks",h.observe("CW"))
        self.assertEqual(h.state["losses"],{"l":0,"r":0})
        self.assertEqual(h.state,reload(h).state)

    def test_no_fake_destinations_or_replayed_turns(self):
        h = begin()
        cp = h.checkpoint()
        for who,path in (("AX",["e"]),("CW",["c"]),("CW",["e","f"]),("CW",["f"])):
            with self.assertRaises(ValueError):
                send(h,who,"FALL_BACK",path)
        with self.assertRaises(ValueError):
            send(h,"AX","ASSAULT","l","r")
        self.assertEqual(cp,h.checkpoint())
        with self.assertRaises(ValueError):
            engine.Engine(fallback.name,h.state,0)

    def test_exact_charges_losses_and_direct_recovery_once(self):
        h = begin()
        send(h,"CW","FALL_BACK",["e"])
        s = h.state
        self.assertEqual(s["positions"]["r"]["at"],"e")
        self.assertEqual(s["losses"],dict(l=2,r=2))
        self.assertEqual(s["turn"]["units"]["r"]["spent"],"7")
        self.assertEqual(s["turn"]["units"]["l"]["spent"],"5")
        self.assertEqual(s["turn"]["units"]["l"]["cohesion"],1)
        self.assertEqual(s["stats"]["l"]["ready"][2],4)
        self.assertEqual(s["vacated"],["d"])
        self.assertEqual(h.record()["cursor"],6)
        self.assertEqual(h.state,reload(h).state)
        with self.assertRaises(ValueError):
            send(h,"CW","FALL_BACK",["e"])

    def test_reoccupation_consumes_special_entry(self):
        h = begin()
        send(h,"CW","FALL_BACK",["e"])
        send(h,"AX","LOCK")
        send(h,"AX","AGAIN")
        send(h,"AX","MARCH","l",walk("d"))
        self.assertEqual(h.state["vacated"],[])
        self.assertEqual(h.state["turn"]["units"]["l"]["cohesion"],1)
        self.assertEqual(h.state,reload(h).state)

    def test_retained_spend_and_second_handoff(self):
        h = begin()
        send(h,"CW","FALL_BACK",["e"])
        for op in ("LOCK","END","HANDOFF"):
            send(h,"AX",op)
        self.assertEqual(h.state["vacated"],[])
        self.assertEqual(h.state["turn"]["units"]["r"]["spent"],"7")
        send(h,"CW","START")
        close(h,"CW")
        self.assertEqual(h.state["status"],"OS_COMPLETE")
        self.assertFalse(h.disposition().strict)
        self.assertEqual(h.state["turn"]["units"]["r"]["spent"],"0")
        self.assertEqual(h.state,reload(h).state)

    def test_refusal_with_aggregate_rounding_and_no_vacancy(self):
        c = front()
        c["config"]["spec"]["counters"]["r"]["toe"] = 11
        h = begin(c)
        send(h,"CW","FALL_BACK",[])
        s = h.state
        self.assertEqual(s["losses"]["r"],5)
        self.assertEqual(s["turn"]["units"]["r"]["cohesion"],-4)
        self.assertEqual(s["turn"]["units"]["r"]["spent"],"4")
        self.assertEqual(s["turn"]["units"]["l"]["cohesion"],-2)
        self.assertEqual(s["vacated"],[])

    def test_partial_path_and_unsupported_size_not_silently_lost(self):
        h = begin(front(2))
        self.assertIn(["FALL_BACK",[["e","f"]]],h.candidates("CW"))
        self.assertIn(["FALL_BACK",[["e"]]],h.candidates("CW"))
        copy = reload(h)
        send(h,"CW","FALL_BACK",["e"])
        self.assertEqual(h.state["losses"]["r"],4)
        self.assertEqual(h.state["positions"]["r"]["at"],"e")
        send(copy,"CW","FALL_BACK",[])
        self.assertEqual(copy.state["reason"],"UNRESOLVED_BC_SIZE")
        self.assertEqual(copy.state["losses"],dict(l=0,r=0))
        self.assertEqual(copy.state["turn"]["units"]["r"]["spent"],"0")

    def test_three_steps_and_cp_overage(self):
        c = front(3)
        c["config"]["spec"]["counters"]["r"]["cpa"] = 11
        h = begin(c)
        send(h,"CW","FALL_BACK",["e","f","g"])
        row = h.state["turn"]["units"]["r"]
        self.assertEqual((row["spent"],row["cohesion"]),("13",-4))
        self.assertEqual(h.state,reload(h).state)

    def test_reversed_sides_and_nearest_destination(self):
        h = begin(front(2,sinks={"AX":["a","b"]}),"CW")
        self.assertEqual(h.candidates("AX"),[["FALL_BACK",[[]]],["FALL_BACK",[["b"]]]])
        send(h,"AX","FALL_BACK",["b"])
        self.assertEqual(h.state["positions"]["l"]["at"],"b")
        self.assertEqual(h.state["losses"],dict(l=4,r=2))

    def test_nonretreat_default_remains_playable(self):
        h = begin(front(0,sinks={}))
        self.assertEqual(h.state["node"],"III.G.4")
        self.assertEqual(h.state["losses"],{"l":2,"r":2})
        self.assertEqual(h.state,reload(h).state)

    def test_invalid_supply_or_tampered_opening(self):
        for sinks in ({"AX":[]},{"CW":["a","a"]},{"CW":["z"]},{"Y":["b"]}):
            with self.assertRaises(ValueError):
                fallback.opening(**front(sinks=sinks))
        start = deepcopy(fallback.opening(**front()))
        start["sinks"]["CW"] = ["a"]
        with self.assertRaises(ValueError):
            engine.Engine(fallback.name,start,0)


    def test_separate_chart_reader_enforces_actual_distance(self):
        from land import replay_duel
        h = begin(front(2))
        before = h.state
        dice = [1+v["raw"]%v["faces"] for v in h.record()["events"][-1]["draws"] if v["accepted"]]
        resolve = lambda **kw: replay_duel.resolve(before,"l","r",dice,**kw)
        self.assertEqual(resolve()["reason"],"UNRESOLVED_BC_RETREAT")
        for n in (False,3,-1):
            with self.assertRaises(ValueError):
                resolve(steps=n)
        for path in ([],["e"],["e","f"]):
            trial = reload(h)
            send(trial,"CW","FALL_BACK",path)
            x = resolve(steps=len(path))
            self.assertEqual(x["reason"],trial.state["reason"])
            if not x["reason"]:
                self.assertEqual(x["report"],trial.state["battle"])
                self.assertEqual(x["losses"],trial.state["losses"])


    def test_intermediate_automatic_claim_cannot_be_overrun(self):
        c = front()
        v = c["config"]["spec"]["outcome"]["config"]
        v["rules"]["first"] = 1
        n = v["network"]
        n["truck"] = [e for e in n["truck"] if e[0] != "b"]
        h = begin(c)
        send(h,"CW","FALL_BACK",["e"])
        send(h,"AX","LOCK")
        send(h,"AX","AGAIN")
        with self.assertRaises(ValueError):
            send(h,"AX","MARCH","l",walk("b","a"))
        send(h,"AX","MARCH","l",walk("b"))
        self.assertEqual(h.state["terminal"]["winner"],"CW")

    def test_no_direction_across_unconnected_sheets_or_missing_links(self):
        from land import atlas,initial
        from land.kernel import Session
        for sheet in ("S","T"):
            c = front()
            cfg = c["config"]
            raw = deepcopy(cfg["setup"]["config"])
            n = raw["board"]
            cells = n["cells"]
            cells["h"]["sheet"] = sheet
            reading = dict(cells=cells,edges=[e for e in n["edges"] if "h" not in e[:2]])
            raw["board"] = atlas.build(reading,reading,isolated=True)
            window = raw.pop("window")
            cfg["setup"] = initial.opening(**raw,initiative=window["initiative"],
                                           provenance=window["provenance"])
            game = Session(initial,cfg["setup"],cfg["seed"])
            for side in ("CW","AX"):
                send(game,side,"PLACE","start")
            cfg["receipt"] = game.record()
            h = begin(c)
            self.assertEqual(h.state["reason"],"UNRESOLVED_BT_SUPPLY")
