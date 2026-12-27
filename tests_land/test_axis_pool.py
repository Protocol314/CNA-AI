"""DG. Synthetic supply windows. Printed production numbers are never test defaults."""
from copy import deepcopy
import unittest

from land import axis_pool as m,engine
from land.kernel import digest


def dates():
    # Begin in the third week of an invented year, not the first.
    return [[1900+(i+2)//48,1+((i+2)//4)%12,1+(i+2)%4] for i in range(111)]


def profiles():
    return {"r":["recon",10,7,[[1,111,2,"H",10]]],
            "i":["infantry",16,9,[[1,2,2,"W",3],[3,5,3,"W",3],[6,111,4,"W",16]]],
            "t":["truck",24,13,[[2,111,4,"W",24]]],
            "g":["gun",9,11,[[2,111,2,"M",9]]],
            "h":["gun",4,17,[[5,111,2,"L",4]]]}


def lot(key="a",model="i",n=1,due=3,os=2):
    return [key,model,n,[due,os]]


def scenario(**patch):
    return dict(proof=digest("pools"),dates=dates(),pools=profiles(),lag=2,
                window="SCHEDULE",lead="FIXED",basis="COMMON",authority="TABLE",
                plans={"1":{"x":[lot()]}},shipping={"3":[13,7]},arrivals={"a":[1,0]})|patch


def start(v):
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),9)


def submit(h,op,*args):
    h.submit("cmd"+str(h.version),h.version,"AX",op,list(args))


def drive(v,choice="x"):
    h=start(v)
    while h.candidates("AX"):
        if h.state["phase"]=="PLAN":
            submit(h,"BOOK",choice)
        else:
            submit(h,"CONFIRM")
    return h


def release(h,policy="COMMON"):
    cp=h.checkpoint()
    return m.release(cp,expected=digest(cp),loss=policy)


def possible(h):
    return ["BOOK",["x"]] in h.candidates("AX")


def offer(gt,rows,**patch):
    return scenario(plans={str(gt):{"x":rows}},arrivals={},shipping={})|patch


def pair(a,b,model="g",n=2,**patch):
    return scenario(plans={str(a):{"x":[lot("a",model,n,a+2)]},
                           str(b):{"x":[lot("b",model,n,b+2)]}},
                    shipping={str(a+2):[80,0],str(b+2):[80,0]},
                    arrivals={"a":[n,0],"b":[n,0]})|patch


def second(v):
    h=start(v)
    submit(h,"BOOK","x")
    while h.state["phase"] in ("SPACE","ARRIVAL"):
        submit(h,"CONFIRM")
    return h


class Calendar(unittest.TestCase):
    def test_initial_reservation_precedes_shipping(self):
        h=start(scenario())
        self.assertEqual(h.state["clock"],[1,1])
        self.assertNotIn("shipping",h.observe("AX"))
        submit(h,"BOOK","x")
        self.assertEqual((h.state["phase"],h.state["clock"]),("SPACE",[2,1]))
        self.assertFalse(h.state["delivered"])
        submit(h,"CONFIRM")
        self.assertEqual((h.state["phase"],h.state["clock"]),("ARRIVAL",[3,2]))
        self.assertEqual(h.state["space"],{"3":[9,4,0]})
        submit(h,"CONFIRM")
        q=release(h)
        self.assertEqual(q["pending"]["a"],["i",1,[3,2],"SEA"])
        self.assertEqual(q["pools"]["i"],["AX","infantry",16,1])
        self.assertFalse(q["ranked"] or q["strict"])

    def test_quota_for_all_three_stages_together(self):
        for total in (2,3,4):
            rows=[lot("a","i",1,3,1),lot("b","i",total-1,3,3)]
            self.assertEqual(possible(start(offer(1,rows))),total==2)
        v=offer(1,[lot("a","i",1,3,1),lot("b","i",1,3,3)],
                arrivals={"a":[1,0],"b":[1,0]},shipping={"3":[20,0]})
        q=release(drive(v))
        self.assertEqual(q["space"],{"3":[18,0,2]})
        self.assertEqual(len(q["pending"]),2)

    def test_cumulative_initial_and_carryover(self):
        self.assertFalse(possible(second(pair(1,2,"i",2))))
        self.assertFalse(possible(second(pair(1,3,"i",2))))
        self.assertTrue(possible(second(pair(1,6,"i",2))))
        self.assertTrue(possible(start(offer(6,[lot(n=4,due=8)]))))

    def test_campaign_ceiling_after_period_reset(self):
        v=pair(5,6,"h",2,shipping={},arrivals={})
        for block in v["plans"].values():
            block["x"][0][3][0]-=2
        v["plans"]["7"]={"x":[lot("c","h",1,7)]}
        h=second(v)
        submit(h,"BOOK","x")
        submit(h,"CONFIRM")
        self.assertFalse(possible(h))
        submit(h,"PASS")
        self.assertEqual(release(h)["pools"]["h"][-1],4)

    def test_half_month_does_not_follow_first_issue(self):
        for a,b,ok in ((1,2,False),(2,3,True),(3,4,False),(4,5,True),
                       (5,6,False),(6,7,True),(46,47,True)):
            self.assertEqual(possible(second(pair(a,b,"r"))),ok)

    def test_month_plan_vs_arrival(self):
        # GT 2 and 3 are in different months. Deliveries GT 4 and 5 are together.
        self.assertTrue(possible(second(pair(2,3,basis="PLAN"))))
        self.assertFalse(possible(second(pair(2,3,basis="ARRIVE"))))
        h=second(pair(2,3))
        submit(h,"BOOK","x")
        self.assertEqual(h.state["reason"],"UNRESOLVED_DG_PERIOD")
        self.assertEqual(set(h.state["orders"]),{"a"})
        self.assertFalse(possible(second(pair(4,5,basis="PLAN"))))
        self.assertTrue(possible(second(pair(4,5,basis="ARRIVE"))))

    def test_first_and_last_dates(self):
        for gt,ok in ((1,False),(2,True),(109,True)):
            self.assertEqual(possible(start(offer(gt,[lot(model="t",due=gt+2)]))),ok)
        self.assertFalse(possible(start(offer(110,[lot(due=111)]))))
        self.assertTrue(possible(start(offer(111,[lot(model="h",due=111)]))))
        with self.assertRaises(ValueError):
            start(offer(110,[lot(due=112)]))

    def test_one_arrival_week_cannot_have_two_period_types(self):
        for a in ("W","M","H"):
            for b in ("W","M","H"):
                if a==b:
                    continue
                v=pair(1,2,"i",2,lead="MINIMUM",basis="ARRIVE")
                v["plans"]["1"]["x"][0][3]=[4,3]
                v["pools"]["i"][3]=[[1,1,2,a,16],[2,111,2,b,16]]
                self.assertFalse(possible(second(v)))
                h=second(v|dict(basis="COMMON"))
                if possible(h):
                    submit(h,"BOOK","x")
                    self.assertEqual(h.state["reason"],"UNRESOLVED_DG_PERIOD")

    def test_delayed_lot_uses_single_tranche_at_the_delivery_date(self):
        v=pair(1,2,"i",2,lead="MINIMUM",basis="ARRIVE")
        v["plans"]["1"]["x"][0][3]=[4,3]
        v["pools"]["i"][3]=[[1,1,2,"W",16],[2,111,4,"W",16]]
        self.assertTrue(possible(second(v)))
        v["pools"]["i"][3][1][2]=3
        self.assertFalse(possible(second(v)))

    def test_no_delivery_window_beyond_final_tranche(self):
        for basis in ("PLAN","ARRIVE","COMMON"):
            v=offer(5,[lot(due=8)],pools={"i":["infantry",4,2,[[1,5,2,"W",4]]]},
                    lead="MINIMUM",basis=basis)
            h=drive(v)
            self.assertEqual(h.state["reason"],"UNRESOLVED_DG_DELIVERY_DATE")
            self.assertFalse(h.state["orders"])
            v["plans"]["5"]["x"][0][3][0]=7
            self.assertTrue(possible(start(v)))

    def test_long_lead_and_conflicting_windows(self):
        for lead in ("FIXED","MINIMUM","COMMON"):
            v=offer(1,[lot(due=4)],lead=lead)
            h=start(v)
            self.assertEqual(possible(h),lead!="FIXED")
            if possible(h):
                submit(h,"BOOK","x")
                self.assertEqual(h.state["reason"],"UNRESOLVED_DG_LEAD" if lead=="COMMON" else "")
        h=drive(scenario(window="COMMON"))
        self.assertEqual(h.state["reason"],"UNRESOLVED_DG_WINDOW")
        self.assertFalse(h.state["orders"])
        self.assertEqual(release(drive(scenario(window="ARRIVAL")))["pending"]["a"][1],1)

    def test_unconfirmed_type_limit_never_implied(self):
        h=drive(scenario(authority="COMMON"))
        self.assertEqual(h.state["reason"],"UNRESOLVED_DG_TYPES")
        self.assertFalse(h.state["orders"])
        with self.assertRaises(ValueError):
            release(h)


class Shipping(unittest.TestCase):
    def test_local_release_avoids_only_sea_capacity(self):
        v=offer(5,[lot("a","h",2,5,2)],window="COMMON")
        with self.assertRaises(ValueError):
            start(v|dict(arrivals={"a":[2,0]}))
        q=release(drive(v))
        self.assertEqual(q["pending"]["a"],["h",2,[5,2],"LOCAL"])
        self.assertFalse(q["space"])
        self.assertFalse(possible(start(offer(4,[lot(model="h",due=4)]))))
        self.assertFalse(possible(start(offer(5,[lot(model="h",due=6)]))))
        self.assertFalse(possible(start(offer(5,[lot(model="h",n=3,due=5)]))))

    def test_combined_order_prioritizes_points_before_other_supplies(self):
        v=offer(6,[lot("f","h",1,6),lot("a","i",2,8),lot("t","t",3,8,1)],
                shipping={"8":[65,30]},arrivals={"t":[3,0],"a":[2,0]})
        q=release(drive(v))
        self.assertEqual(q["space"],{"8":[57,8,0]})
        self.assertEqual(set(q["pending"]),{"a","t","f"})
        self.assertEqual(q["points"],10+14+9+3)
        self.assertEqual(q["pools"]["t"],["AX","truck",24,3])

    def test_shortage_never_silently_drops_reservations(self):
        for shipping,reason in (({},"SPACE"),({"3":[8,100]},"CAPACITY")):
            h=drive(scenario(shipping=shipping))
            self.assertEqual(h.state["reason"],"UNRESOLVED_DG_"+reason)
            self.assertEqual(set(h.state["orders"]),{"a"})
            self.assertFalse(h.state["space"] or h.state["delivered"])
            with self.assertRaises(ValueError):
                release(h)

    def test_unconfirmed_batch_cannot_partially_unload(self):
        h=drive(offer(1,[lot(),lot("b")],shipping={"3":[20,0]},arrivals={"a":[1,0]}))
        self.assertEqual(h.state["reason"],"UNRESOLVED_DG_ARRIVAL")
        self.assertFalse(h.state["delivered"])

    def test_not_every_loss_means_unused(self):
        v=scenario(arrivals={"a":[0,1]})
        h=drive(v)
        q=release(h)
        self.assertEqual(q["lost"],{"a":1})
        self.assertFalse(q["pending"])
        self.assertIsNone(q["points"])
        self.assertEqual(q["reason"],"UNRESOLVED_DG_USAGE")
        self.assertEqual(release(h,"SENT")["points"],38)
        self.assertEqual(release(h,"LANDED")["points"],39)
        self.assertFalse(q["pools"])

    def test_truck_loss_has_no_score_effect(self):
        v=offer(3,[lot(model="t",due=5)],shipping={"5":[40,0]},arrivals={"a":[0,1]})
        q=release(drive(v))
        self.assertEqual(q["points"],39)
        self.assertEqual(q["lost"],{"a":1})
        self.assertEqual(q["pools"]["t"][-1],1)

    def test_skip_does_not_activate_conditional_findings(self):
        h=start(scenario())
        submit(h,"PASS")
        q=release(h)
        self.assertFalse(q["pending"] or q["space"] or q["lost"])
        self.assertEqual(q["points"],39)

    def test_revelation_after_order_and_before_eligible_arrival(self):
        v=pair(2,3,"r",1)
        for phase,order in (("SCHEDULE",["PLAN","SPACE"]),("ARRIVAL",["SPACE","PLAN"])):
            h=start(v|dict(window=phase))
            submit(h,"BOOK","x")
            for stage in order:
                self.assertEqual(h.state["phase"],stage)
                self.assertEqual(h.state["clock"],[3,1])
                if stage=="SPACE":
                    submit(h,"CONFIRM")
                else:
                    submit(h,"BOOK","x")

    def test_later_plans_do_not_bypass_weekly_arrival_limits(self):
        v=pair(1,2,"i",1,lead="MINIMUM",basis="ARRIVE")
        v["plans"]["1"]["x"][0][3]=[4,3]
        v["plans"]["2"]["x"][0][2]=2
        v["arrivals"]["b"]=[2,0]
        self.assertFalse(possible(second(v)))
        self.assertTrue(possible(second(v|dict(basis="PLAN"))))


class Protocol(unittest.TestCase):
    def test_private_capacity_and_forecast(self):
        h=start(scenario())
        j=start(scenario(shipping={"3":[0,0]},arrivals={"a":[0,1]}))
        self.assertEqual(h.observe("AX"),j.observe("AX"))
        self.assertEqual(h.candidates("AX"),j.candidates("AX"))
        seen=h.observe("AX")
        seen["offers"].clear()
        self.assertTrue(h.observe("AX")["offers"])
        submit(h,"BOOK","x")
        self.assertFalse({"offers","pools","stock","orders","arrivals","shipping",
                          "delivered","space","reason"} & h.observe("CW").keys())
        self.assertFalse(h.candidates("CW"))

    def test_wrong_seat_clock_and_values(self):
        h=start(scenario())
        for actor,op,a in (("CW","BOOK",["x"]),("AX","BOOK",["bad"]),("AX","PASS",["x"]),
                           ("AX","CONFIRM",[]),("AX","BOOK",["x",12])):
            expect=h.record()
            with self.assertRaises(ValueError):
                h.submit("bad",0,actor,op,a)
            self.assertEqual(h.record(),expect)
        submit(h,"BOOK","x")
        with self.assertRaises(ValueError):
            h.submit("stale",0,"AX","CONFIRM",[])
        with self.assertRaises(ValueError):
            submit(h,"BOOK","x")

    def test_no_overflow_malformed_or_duplicate_lots(self):
        for patch in (dict(lag=True),dict(basis="ALL"),dict(proof="X"),dict(foo=1),
                      dict(plans={"01":{"x":[lot()]}}),dict(plans={"1":{"x":[lot(),lot()]}}),
                      dict(plans={"1":{"x":[lot()],"y":[lot()]}}),dict(dates=dates()[1:]),
                      dict(plans={"1":{"x":[lot(n=True)]}}),dict(arrivals={"a":[1,1]}),
                      dict(shipping={"3":[-1,1]}),dict(shipping={"3":[0,True]}),
                      dict(plans={"1":{"x":[lot(model="no")]}}),dict(arrivals={"other":[0,1]})):
            with self.assertRaises(ValueError,msg=str(patch)):
                start(scenario(**patch))

    def test_ordered_nonoverlapping_tranches(self):
        for row in ([1,3,2,"W",4],[3,5,2,"W",2],[4,5,2,"W",3],[3,4,2,"X",3],
                    [3,5,1,"L",3],[3,5,2,"W",17]):
            v=scenario()
            v["pools"]["i"][3][1]=row
            with self.assertRaises(ValueError):
                start(v)
        v=scenario()
        v["dates"][49]=v["dates"][50]
        with self.assertRaises(ValueError):
            start(v)

    def test_replay_and_seal(self):
        h=drive(scenario())
        self.assertFalse(h.record()["cursor"])
        cp=h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).record(),h.record())
        for key in ("orders","space","delivered","ledger","clock"):
            with self.assertRaises(ValueError):
                m.validate(h.state|{key:None})
        for key in ("events","cursor","tip","state"):
            bad=deepcopy(cp)
            bad["record"][key]=None
            with self.assertRaises(ValueError):
                m.release(bad,expected=digest(bad))
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,9)
        with self.assertRaises(ValueError):
            submit(h,"PASS")
        self.assertFalse(h.disposition().strict)
