"""CW. Fictional mobile repair teams, costs and repair entries."""
from copy import deepcopy
import unittest

from land import engine,wreckage as w
from land.kernel import digest
from tests_land.test_armor_loss import duel,fire,finish


def entry(os=1,**kw):
    return dict(os=os,side="CW",mode="ENTRY",start="m",at="a",protected=False,blocked=[])|kw


def shop(os=2,side="CW",**kw):
    return dict(os=os,side=side,mode="SHOP",blocked=[],zoc=[],storms=[],spent={})|kw


def stores(side="CW",mode="MAJOR"):
    return dict(owner=side,mode=mode,stores=12,fuel=15)


def scene():
    rates = dict(faces=3,minor=1,tow=5,mobile=8,cpa=12,quota=2,reach=2,fuel=3,stores=4,
                 chart=dict(DE="RR-J",IT="RJJJ",CW="R--J",all="R-JJ",field="R---"))
    return dict(proof=digest("window"),minor="HOLD",relocation="PRINTED",
                network=[["m","a",3],["a","b",4],["b","c",2],["c","a",3],["c","m",8]],
                markers={"u":dict(at="a",owner="AX",nation="DE",model="old",qty=3)},
                rules=rates,teams={},sites={"c":stores()},windows=[entry(),shop()])


def start(v,seed=1):
    return engine.Engine(w.name,w.opening(v,expected=digest(v)),seed)


def act(h,op,*args,side="CW"):
    h.submit("x"+str(h.version),h.version,side,op,list(args))


def captured(v=None):
    h = start(v or scene())
    act(h,"TAKE",["b","c"])
    return h


def field(side="CW",nation="CW",qty=1):
    v = scene()
    v["markers"]["u"].update(owner=side,nation=nation,qty=qty)
    v["sites"]["a"] = stores(side,"FIELD")
    v["sites"]["c"] = stores(side)
    v["teams"] = {"t":dict(side=side,at="a",towed=0,worked=0)}
    v["windows"] = [shop(1,side,spent={"t":0})]
    return v


class WreckageTests(unittest.TestCase):
    def test_no_secondary_move_after_failed_field_repair(self):
        v = field()
        v["windows"].append(entry(side="AX"))
        h = start(v,0)
        act(h,"END_TOW")
        act(h,"BOOK","u",1,"t")
        act(h,"RESOLVE")
        self.assertEqual(h.state["attempts"][0]["result"],"-")
        self.assertEqual(h.candidates("AX"),[["SCRAP",[]],["TAKE",[[]]]])
        act(h,"TAKE",[],side="AX")
        self.assertEqual(h.state["markers"]["u"]["owner"],"AX")

    def test_entry_cannot_claim_a_blocked_destination(self):
        with self.assertRaisesRegex(ValueError,"CW_CONTACT"):
            start(scene()|dict(windows=[entry(blocked=["a"])]))

    def test_manifest_and_event_history_constrain_mutable_state(self):
        h = captured()
        for changes in (dict(at="outside"),dict(owner="AX"),dict(at="b")):
            s = deepcopy(h.state)
            s["markers"]["u"].update(changes)
            with self.assertRaises(ValueError):
                w.validate(s)
        s = deepcopy(h.state)
        s["touched"]["u"] = 0
        with self.assertRaises(ValueError):
            w.validate(s)
        h = start(field())
        act(h,"TOW","u",["b","c"],"t")
        s = deepcopy(h.state)
        s["teams"]["t"]["towed"] = 0
        with self.assertRaises(ValueError):
            w.validate(s)

    def test_local_stocks_and_own_reservations(self):
        h = captured()
        act(h,"END_TOW")
        act(h,"BOOK","u",2,None)
        self.assertEqual(h.observe("CW")["book"],{"u":[2,None]})
        self.assertEqual(h.observe("CW")["sites"]["c"]["fuel"],9)
        self.assertNotIn("book",h.observe("AX"))
        self.assertNotIn("sites",h.observe("AX"))

    def test_contradictory_completed_commands_fail_validation(self):
        h = start(field())
        act(h,"END_TOW")
        act(h,"BOOK","u",1,"t")
        act(h,"RESOLVE")
        s = h.state
        s["attempts"][0]["team"] = None
        s["teams"]["t"]["worked"] = 0
        with self.assertRaises(ValueError):
            w.validate(s)
        h = captured()
        s = h.state
        s["captures"][0]["path"] = ["b"]
        s["markers"]["u"]["at"] = "b"
        with self.assertRaises(ValueError):
            w.validate(s)
        s = h.state
        s["captures"].clear()
        s["markers"]["u"].update(owner="AX",at="a")
        s["touched"]["u"] = 0
        with self.assertRaises(ValueError):
            w.validate(s)

    def test_submitting_first_move_cannot_skip_later_route_limit(self):
        v = field()
        v["rules"].update(tow=15,mobile=20,cpa=25)
        v["markers"]["v"] = v["markers"]["u"]|dict(at="from")
        v["network"] = [["a","c",1]]
        previous = ["from"]
        for i in range(12):
            level = ["x"+str(i),"y"+str(i)]
            v["network"].extend([x,y,1] for x in previous for y in level)
            previous = level
        v["network"].extend([x,"c",1] for x in previous)
        h = start(v)
        with self.assertRaisesRegex(ValueError,"AE_ROUTE_LIMIT"):
            h.candidates("CW")
        with self.assertRaisesRegex(ValueError,"AE_ROUTE_LIMIT"):
            act(h,"TOW","u",["c"],None)
        self.assertEqual(h.version,0)

    def test_must_enter_not_merely_adjacent(self):
        v = scene()
        v["windows"][0].update(start="a",at="b")
        h = start(v)
        self.assertEqual(h.candidates("CW"),[["PASS",[]]])
        act(h,"PASS")
        self.assertEqual(h.state["markers"]["u"]["owner"],"AX")

    def test_protection_and_compulsory_choice(self):
        v = scene()
        self.assertEqual(start(v).candidates("CW"),[["SCRAP",[]],["TAKE",[[]]],["TAKE",[["b","c"]]]])
        v["windows"][0]["protected"] = True
        self.assertEqual(start(v).candidates("CW"),[["PASS",[]]])

    def test_routes_exclude_forbidden_hexes(self):
        v = scene()
        v["windows"][0]["blocked"] = ["c"]
        self.assertEqual(start(v).candidates("CW"),[["SCRAP",[]],["TAKE",[[]]]])
        v["relocation"] = "SHORT"
        self.assertIn(["TAKE",[["b"]]],start(v).candidates("CW"))
        v["windows"][0]["blocked"] = ["b"]
        self.assertEqual(len(start(v).candidates("CW")),2)

    def test_disposal_terminal_for_each_hull(self):
        h = start(scene())
        act(h,"SCRAP")
        act(h,"END_TOW")
        act(h,"RESOLVE")
        self.assertEqual(h.state["markers"]["u"]["qty"],0)
        self.assertEqual(h.state["discarded"],{"u":3})
        self.assertEqual(h.record()["cursor"],0)
        self.assertEqual(h.candidates("CW"),[])

    def test_same_stage_contact_does_not_grant_repair(self):
        v = scene()
        v["windows"][1]["os"] = 1
        h = captured(v)
        act(h,"END_TOW")
        self.assertEqual(h.candidates("CW"),[["RESOLVE",[]]])

    def test_pay_all_attempts_before_first_die(self):
        h = captured()
        act(h,"END_TOW")
        act(h,"BOOK","u",2,None)
        self.assertEqual(h.record()["cursor"],0)
        self.assertEqual((h.state["sites"]["c"]["stores"],h.state["sites"]["c"]["fuel"]),(4,9))
        self.assertEqual(h.candidates("CW"),[["RESOLVE",[]]])
        act(h,"RESOLVE")
        self.assertEqual(sum(d["accepted"] for d in h.record()["events"][-1]["draws"]),2)
        self.assertEqual(h.state["phase"],"DONE")

    def test_all_results_and_no_refund(self):
        seen = set()
        for seed in range(18):
            h = start(scene(),seed)
            act(h,"TAKE",["b","c"])
            act(h,"END_TOW")
            act(h,"BOOK","u",1,None)
            act(h,"RESOLVE")
            s = h.state
            code = s["attempts"][0]["result"]
            seen.add(code)
            self.assertEqual(s["sites"]["c"]["stores"],8)
            self.assertEqual(s["markers"]["u"]["qty"],2+int(code=="-"))
            self.assertEqual(s["discarded"].get("u",0),int(code=="J"))
            self.assertEqual(len(s["released"]),int(code=="R"))
            if code=="R":
                lot, = s["released"]
                self.assertEqual((lot["nation"],lot["model"],lot["owner"]),("DE","old","CW"))
                self.assertTrue(lot["needs_fuel"])
                self.assertFalse(lot["needs_training"])
        self.assertEqual(seen,{"R","-","J"})

    def test_paid_quantity_cannot_exceed_on_hand(self):
        v = scene()
        v["sites"]["c"]["fuel"] = 4
        h = captured(v)
        act(h,"END_TOW")
        self.assertNotIn(["BOOK",["u",2,None]],h.candidates("CW"))
        p = h.record()
        with self.assertRaises(ValueError):
            act(h,"BOOK","u",2,None)
        self.assertEqual(h.record(),p)

    def test_exception_for_major_facility(self):
        for key in ("storms","zoc","blocked"):
            v = scene()
            v["windows"][1][key] = ["c"]
            h = captured(v)
            act(h,"END_TOW")
            self.assertEqual(len(h.candidates("CW"))>1,key!="blocked")

    def test_minor_assumption_isolated(self):
        v = scene()
        v["sites"]["c"]["mode"] = "TEMP"
        h = captured(v)
        act(h,"END_TOW")
        self.assertEqual(h.candidates("CW"),[["RESOLVE",[]]])
        v["minor"] = "PLUS"
        h = captured(v)
        act(h,"END_TOW")
        act(h,"BOOK","u",1,None)
        act(h,"RESOLVE")
        result, = h.state["attempts"]
        self.assertEqual(result["index"],result["die"]+1)

    def test_later_attempt_for_unrepaired_point(self):
        v = scene()
        v["windows"].append(shop(3))
        h = captured(v)
        for _ in range(2):
            act(h,"END_TOW")
            act(h,"BOOK","u",1,None)
            act(h,"RESOLVE")
        self.assertEqual([a["os"] for a in h.state["attempts"]],[2,3])
        self.assertEqual(h.state["sites"]["c"]["stores"],4)

    def test_tow_prefix_then_arrival_then_repair(self):
        v = scene()
        v["windows"] += [shop(3),shop(4)]
        h = start(v)
        act(h,"TAKE",[])
        for path in (["b"],["c"]):
            self.assertEqual(h.candidates("CW"),[["TOW",["u",path,None]],["END_TOW",[]]])
            act(h,"TOW","u",path,None)
            self.assertEqual(h.candidates("CW"),[["END_TOW",[]]])
            act(h,"END_TOW")
            self.assertEqual(h.candidates("CW"),[["RESOLVE",[]]])
            act(h,"RESOLVE")
        act(h,"END_TOW")
        self.assertIn(["BOOK",["u",3,None]],h.candidates("CW"))
        self.assertEqual([a["cost"] for a in h.state["tows"]],[4,2])

    def test_commonwealth_and_german_field_eligibility(self):
        for side,nation,ok in (("AX","DE",True),("AX","IT",False),("AX","CW",False),
                               ("CW","CW",True),("CW","DE",False)):
            h = start(field(side,nation))
            act(h,"END_TOW",side=side)
            self.assertEqual(["BOOK",["u",1,"t"]] in h.candidates(side),ok)

    def test_mobile_capacity_and_prior_excess(self):
        for n in (1,2,3):
            v = field(qty=n)
            v["windows"][0]["spent"]["t"] = 13
            h = start(v)
            self.assertEqual(["TOW",["u",["b","c"],"t"]] in h.candidates("CW"),n<=2)
            act(h,"END_TOW")
            self.assertEqual(h.candidates("CW"),[["RESOLVE",[]]])

    def test_no_mobile_field_attempt_in_tow_turn(self):
        v = field()
        v["teams"]["t"]["towed"] = 1
        h = start(v)
        act(h,"END_TOW")
        self.assertEqual(h.candidates("CW"),[["RESOLVE",[]]])
        v["teams"]["t"].update(towed=0,worked=1)
        h = start(v)
        self.assertNotIn(["TOW",["u",["b","c"],"t"]],h.candidates("CW"))

    def test_mobile_travels_with_towed_marker(self):
        h = start(field())
        act(h,"TOW","u",["b","c"],"t")
        s = h.state
        self.assertEqual(s["markers"]["u"]["at"],"c")
        self.assertEqual(s["teams"]["t"]["at"],"c")
        self.assertEqual(s["teams"]["t"]["towed"],1)
        self.assertEqual(s["sites"]["a"]["fuel"],15)

    def test_same_os_recapture_cannot_chain_movement(self):
        v = scene()
        v["windows"] = [entry(),entry(start="b",at="c",side="AX")]
        h = captured(v)
        self.assertEqual(h.candidates("AX"),[["SCRAP",[]],["TAKE",[[]]]])
        act(h,"TAKE",[],side="AX")
        self.assertEqual(h.state["markers"]["u"]["owner"],"AX")
        self.assertEqual(h.state["markers"]["u"]["at"],"c")

    def test_malformed_positions_and_chart(self):
        for edits in (dict(windows=[shop(),shop()]),dict(windows=[shop(3),entry(2)]),
                      dict(windows=[shop(334)]),dict(relocation="free"),
                      dict(windows=[entry(start="c",at="b")]),dict(markers={})):
            with self.assertRaises(ValueError):
                start(scene()|edits)
        for k,value in (("all","R-"),("IT","RXXJ"),("field","RJJ-")):
            v = scene()
            v["rules"]["chart"][k] = value
            with self.assertRaises(ValueError):
                start(v)

    def test_irreversible_prepaid_orders_and_checkpoint(self):
        h = captured()
        self.assertEqual(h.candidates("AX"),[])
        act(h,"END_TOW")
        act(h,"BOOK","u",1,None)
        self.assertNotIn("sites",h.observe("AX"))
        cp = h.checkpoint()
        g = engine.restore(cp,expected=digest(cp))
        with self.assertRaises(ValueError):
            engine.Engine(w.name,h.state,1)
        for game in (g,h):
            act(game,"RESOLVE")
        self.assertEqual(g.state,h.state)
        self.assertEqual(g.record(),h.record())

    def test_from_battle_exact_counts_and_provenance(self):
        battle = fire(duel(99))
        finish(battle)
        cp = battle.checkpoint()
        v = scene()
        del v["markers"]
        info = {"a":["IT","K"],"c":["CW","L"]}
        h = w.from_battle(cp,info,v,expected=digest([cp,info,v]))
        self.assertEqual(set(h.state["markers"]),{"a","c"})
        for key,marker in h.state["markers"].items():
            self.assertEqual(marker["qty"],4)
            self.assertEqual(marker["at"],battle.state["units"][key]["at"])
        with self.assertRaises(ValueError):
            w.from_battle(cp,{},v,expected=digest([cp,{},v]))
        x = deepcopy(cp)
        x["record"]["events"].pop()
        with self.assertRaises(ValueError):
            w.from_battle(x,info,v,expected=digest([x,info,v]))

    def test_battle_not_final(self):
        cp = fire(duel()).checkpoint()
        v = scene()
        del v["markers"]
        with self.assertRaises(ValueError):
            w.from_battle(cp,{},v,expected=digest([cp,{},v]))
