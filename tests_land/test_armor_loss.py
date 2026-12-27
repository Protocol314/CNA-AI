"""CV. Synthetic owner allocations with constant damage cells."""
from itertools import product
import unittest

from land import armor_loss as m,engine
from land.kernel import digest
from tests_land.test_fire_lanes import fixture
from tests_land.test_strongpoints import ground


def unit(side,kind="tank",**kw):
    return dict(side=side,kind=kind,at="b" if side=="CW" else "a",toe=4,armor=2,
                anti=6,close=2,bracket=False,arrived=False,haul=0,vuln=0,cost=2)|kw


def duel(hit=3):
    c = fixture()
    c["scene"]["active"] = "CW"
    c["scene"]["assault"] = {"c":"b"}
    for lo,hi,row in c["table"]["rows"]:
        row[:] = [hit]*len(row)
    plans = {"CW":{"fire":{"c":[2,2]}},"AX":{"fire":{"a":[2,2]}}}
    return dict(proof=digest("prepaid"),context=c,edition="COMMON",
                rules=dict(loss_limit=1,boost=3,vulnerable=4),used=0,
                ammo={"CW":5,"AX":7},units={"c":unit("CW"),"a":unit("AX")},plans=plans)


def start(v=None,seed=11):
    v = v or duel()
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),seed)


def submit(h,side,op,*args):
    return h.submit("s"+str(h.version),h.version,side,op,list(args))


def fire(v,first="AX",seed=11):
    h = start(v,seed)
    submit(h,first,"PLAN","fire")
    submit(h,"CW" if first=="AX" else "AX","PLAN","fire")
    return h


def finish(h):
    for k in ("AX","CW"):
        op,args = h.candidates(k)[0]
        submit(h,k,op,*args)
    return h.state


class ArmorLoss(unittest.TestCase):
    def test_same_draw_order_when_seals_reversed(self):
        a,b = (fire(duel(),k) for k in ("CW","AX"))
        self.assertEqual(a.state,b.state)
        self.assertEqual(a.state["ammo"],{"CW":1,"AX":3})
        first,last = a.record()["events"]
        self.assertEqual(first["draws"],[])
        self.assertEqual(sum(d["accepted"] for d in last["draws"]),4)
        self.assertEqual(a.state["phase"],"LOSS")

    def test_hidden_opposing_plans_and_claims(self):
        v = duel()
        v["plans"]["AX"]["wait"] = {"a":[0,0]}
        h,g = start(v),start(v)
        for a,b in ((h,"fire"),(g,"wait")):
            submit(a,"AX","PLAN",b)
        self.assertEqual(h.observe("CW"),g.observe("CW"))
        self.assertNotIn("wait",str(h.observe("CW")))
        self.assertEqual(h.candidates("CW"),g.candidates("CW"))
        submit(h,"CW","PLAN","fire")
        self.assertEqual(len(h.candidates("AX")),3)
        submit(h,"AX","LOSS",{"0a":0,"1a":2})
        self.assertEqual(h.state["units"],v["units"])
        self.assertNotIn("1a",str(h.observe("CW")))
        submit(h,"CW","LOSS",{"0c":2,"1c":0})
        self.assertEqual(h.state["phase"],"DONE")
        self.assertEqual(h.state["close"],{"AX":0,"CW":4})
        self.assertEqual(h.state["wrecks"],{"a":2,"c":2})
        self.assertNotIn("a",h.observe("CW")["wrecks"])

    def test_active_and_passive_original_locations(self):
        v = duel(30)
        s = finish(fire(v))
        self.assertEqual(s["wrecks"],{"a":4,"c":4})
        self.assertEqual([s["units"][k]["toe"] for k in ("a","c")],[0,0])
        self.assertEqual(s["close"],{"CW":0,"AX":0})

    def test_arrival_only_exposure_and_no_return(self):
        v = duel(6)
        v["units"]["a"]["arrived"] = True
        with self.assertRaises(ValueError):
            start(v)
        v["plans"]["AX"]["fire"]["a"] = [0,0]
        h = fire(v)
        self.assertEqual(h.candidates("AX"),[["LOSS",[{"2a":3}]]])
        self.assertEqual(h.state["ammo"]["AX"],7)
        self.assertEqual(finish(h)["wrecks"],{"a":3})

    def test_no_exposure_is_not_absence(self):
        v = duel()
        v["plans"]["AX"]["fire"]["a"] = [0,0]
        h = fire(v)
        self.assertEqual(h.record()["cursor"],0)
        self.assertEqual(h.state["ammo"]["CW"],1)
        self.assertEqual(finish(h)["wrecks"],{})
        v["units"]["a"].update(kind="line",armor=0)
        h = fire(v)
        self.assertEqual((h.state["phase"],h.record()["cursor"]),("UNRESOLVED",0))
        self.assertEqual(h.candidates("CW"),[])

    def test_rear_gun_not_a_loss_sink(self):
        v = duel(40)
        v["units"]["g"] = unit("AX","rear",vuln=2)
        v["plans"]["AX"]["fire"]["g"] = [0,0]
        self.assertEqual(finish(fire(v))["units"]["g"]["toe"],4)
        v["plans"]["AX"]["fire"]["g"] = [1,0]
        with self.assertRaises(ValueError):
            start(v)

    def test_self_propelled_proposal_not_silently_applied(self):
        v = duel(5)
        v["units"]["a"].update(kind="sp",vuln=1)
        v["plans"]["AX"]["fire"]["a"] = [3,0]
        v["ammo"]["AX"] = 9
        h = fire(v)
        self.assertEqual(h.state["phase"],"UNRESOLVED")
        self.assertEqual(h.state["wrecks"],{})
        for edition,lost in (("BODY",1),("ERRATA",3)):
            h = fire(v|dict(edition=edition))
            s = finish(h)
            self.assertEqual(s["units"]["a"]["toe"],4-lost)
            self.assertNotIn("a",s["wrecks"])

    def test_nonfiring_gun_uses_printed_vulnerability(self):
        v = duel(5)
        v["units"]["a"].update(kind="sp",vuln=1)
        v["plans"]["AX"]["fire"]["a"] = [0,3]
        self.assertEqual(finish(fire(v|dict(edition="BODY")))["units"]["a"]["toe"],2)

    def test_halftrack_only_infantry_and_transport(self):
        v = duel(8)
        v["units"]["a"].update(kind="halftrack",haul=2)
        self.assertEqual(fire(v).state["phase"],"UNRESOLVED")
        for edition,n in (("BODY",2),("ERRATA",1)):
            s = finish(fire(v|dict(edition=edition)))
            self.assertEqual(s["units"]["a"]["toe"],4-n)
            self.assertEqual(s["trucks"],{"a":2*n})
            self.assertNotIn("a",s["wrecks"])

    def test_prior_cap_is_shared_across_slots(self):
        v = duel(50)
        v.update(edition="ERRATA",used=1)
        v["rules"]["loss_limit"] = 2
        v["units"]["a"].update(kind="halftrack",haul=1)
        v["units"]["z"] = unit("AX","halftrack",haul=2)
        v["plans"]["AX"]["fire"]["z"] = [0,4]
        h = fire(v)
        self.assertEqual(len(h.candidates("AX")),3)
        for op,args in h.candidates("AX"):
            self.assertEqual(sum(args[0].values()),1)
        self.assertEqual(finish(h)["used"],2)

    def test_halftracks_mixed_with_tanks(self):
        v = duel(5)
        v.update(edition="ERRATA")
        v["units"]["a"].update(kind="halftrack",haul=1)
        v["units"]["z"] = unit("AX","tank",armor=1)
        v["plans"]["AX"]["fire"]["z"] = [0,4]
        for _,args in fire(v).candidates("AX"):
            x = args[0]
            self.assertEqual(x["0a"]+x["1a"],1)
            self.assertEqual(x["1z"],3)

    def test_blocked_origin_excluded_and_fire_combined(self):
        v = duel(15)
        e = v["context"]["scene"]
        e["origins"].append(ground("x"))
        e["assault"]["x"] = "x"
        e["ways"] = {"x":[["ridge"],""]}
        v["units"]["x"] = unit("CW",at="x")
        v["plans"]["CW"]["fire"]["x"] = [0,4]
        s = finish(fire(v))
        self.assertEqual(s["wrecks"],{"a":4,"c":4})
        v["plans"]["CW"]["fire"]["x"] = [1,3]
        v["ammo"]["CW"] = 8
        with self.assertRaises(ValueError):
            start(v)
        e["ways"].clear()
        h = fire(v)
        self.assertEqual(h.state["shots"]["CW"]["raw"],18)
        self.assertEqual(sum(d["accepted"] for d in h.record()["events"][-1]["draws"]),4)

    def test_homogeneous_concentrated_fire(self):
        v = duel(5)
        v["units"]["a"].update(bracket=True)
        self.assertEqual(fire(v).state["phase"],"LOSS")
        v["units"]["t"] = unit("AX")
        v["plans"]["AX"]["fire"]["t"] = [0,0]
        with self.assertRaises(ValueError):
            start(v)

    def test_interpretation_hold_before_or_after_dice(self):
        v = duel()
        e = v["context"]["scene"]
        e["target"] = ground("a","AX",known=False)
        h = fire(v)
        self.assertEqual((h.record()["cursor"],h.state["phase"]),(0,"UNRESOLVED"))
        v = duel()
        v["context"]["scene"]["target"]["fort"] = 2
        h = fire(v)
        self.assertGreater(h.record()["cursor"],0)
        self.assertEqual(h.state["phase"],"UNRESOLVED")
        self.assertEqual(h.state["units"],v["units"])
        self.assertEqual(h.candidates("AX"),[])

    def test_invalid_inputs_and_unused_order(self):
        for field,x in (("edition","custom"),("used",2),("used",False),("proof","?"),
                        ("rules",{}),("ammo",{"AX":2,"CW":9})):
            with self.assertRaises(ValueError):
                start(duel()|{field:x})
        for change in (dict(armor=False),dict(kind="sp"),dict(kind="halftrack",haul=1),
                       dict(arrived=True),dict(haul=1),dict(at="a"),dict(anti=0),dict(cost=-1)):
            v = duel()
            v["units"]["c"].update(change)
            with self.assertRaises(ValueError):
                start(v)
        for plan in ({"c":[3,2]},{"c":[0,0]},{"a":[1,2]},{"c":[True,1]},{}):
            v = duel()
            v["plans"]["CW"]["bad"] = plan
            with self.assertRaises(ValueError):
                start(v)

    def test_replay_is_required_for_pending_claims(self):
        h = fire(duel())
        p = h.checkpoint()
        self.assertEqual(engine.restore(p,expected=digest(p)).state,h.state)
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,11)
        p["record"]["events"][1]["draws"].pop()
        with self.assertRaises(ValueError):
            engine.restore(p,expected=digest(p))

    def test_illegal_loss_does_not_rewind_rng(self):
        h = fire(duel())
        original = h.record()
        for claim in ({},{"0a":3,"1a":1},{"0a":True,"1a":1},{"0c":1,"1c":1}):
            with self.assertRaises(ValueError):
                submit(h,"AX","LOSS",claim)
            self.assertEqual(original,h.record())
        self.assertEqual(finish(h)["phase"],"DONE")

    def test_capped_pool_against_brute_force(self):
        for points,cap,ap,other in product(range(15),range(4),range(1,4),range(1,4)):
            p = {"h":[3,ap],"t":[2,other]}
            need = min(points,min(3,cap)*ap+2*other)
            want = set()
            for a,b in product(range(min(3,cap)+1),range(3)):
                value = ap*a+other*b
                if value>=need and (not a or value-ap<need) and (not b or value-other<need):
                    want.add((a,b))
            got = m.options(points,p,{"h"},cap)
            self.assertEqual({(k["h"],k["t"]) for k in got},want)

    def test_shared_limit_prunes_before_search_cap(self):
        for pairs,expected in ((4,36),(5,55),(6,78)):
            v = duel(18)
            v.update(edition="ERRATA")
            v["rules"]["loss_limit"] = 2
            v["ammo"]["AX"] = 100
            del v["units"]["a"]
            plan = {"z":[0,16]}
            v["units"]["z"] = unit("AX",toe=16,armor=1)
            for i in range(pairs):
                key = "h"+str(i)
                v["units"][key] = unit("AX","halftrack",armor=1,haul=1)
                plan[key] = [2,2]
            v["plans"]["AX"]["fire"] = plan
            h = fire(v)
            self.assertEqual(h.state["phase"],"LOSS")
            claims = h.candidates("AX")
            self.assertEqual(len(claims),expected)
            self.assertTrue(all(row["1z"]==16 and sum(row.values())==18 for op,(row,) in claims))

    def test_owner_can_inspect_own_allocations_before_choice(self):
        v = duel()
        v["plans"]["CW"]["alternative"] = {"c":[0,2]}
        h = start(v)
        self.assertEqual(h.observe("CW")["plans"],v["plans"]["CW"])
        self.assertNotIn("alternative",str(h.observe("AX")))
