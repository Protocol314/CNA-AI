"""DH. Synthetic dice tables, bounded choices and two destination towns."""
from copy import deepcopy
import unittest
from land import cw_pool as m,engine
from land.kernel import digest
from tests_land.test_axis_pool import dates


def route(**patch):
    return dict(city="west",trucks=0,west={},order=[1,2,3],priority=[0,1,2])|patch


def base(**patch):
    return dict(proof=digest("DH"),dates=dates(),cities=["west","east"],lag=4,months=1,
                truck=[[1,6,[[4,3,3] for _ in range(6)]],[7,107,[[1,2,4] for _ in range(6)]]],
                inf=[[3,10,[4]*11],[11,107,[5]*11]],share=30,
                fixed={"q":[7,2,"M",1,107],"z":[10,3,"H",3,107],"h":[1,None,"W",1,107]},
                plans={"3":{"x":{"q":2}}},order=["light","medium","heavy","infantry"],
                routes={"r":route()},extra={},basis="PLAN",dash="COMMON")|patch


def start(v,seed=4):
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),seed)


def send(h,op,*a):
    return h.submit("act"+str(h.version),h.version,"CW",op,list(a))


def release(h):
    cp=h.checkpoint()
    return m.release(cp,expected=digest(cp))


def drive(v,seed=4):
    h=start(v,seed)
    while h.candidates("CW"):
        send(h,*dict(PLAN=("ORDER","x"),DIVIDE=("SPLIT","r"),ARRIVE=("CONFIRM",),
                     BLOCK=("HOLD",))[h.state["phase"]])
    return h


def totals(h):
    return {k:sum(n for os,site,model,n in h.state["delivered"]["7"] if model==k)
            for k in ("light","medium","heavy","infantry","q")}


def windows(*weeks,k="q",n=2,**patch):
    return base(plans={str(g):{"x":{k:n}} for g in weeks},**patch)


def next_order(v):
    h=start(v)
    send(h,"ORDER","x")
    send(h,"SPLIT","r")
    while h.state["phase"]=="ARRIVE":
        send(h,"CONFIRM")
    return ["ORDER",["x"]] in h.candidates("CW")


class Production(unittest.TestCase):
    def test_advance_and_arrival(self):
        h=start(base())
        self.assertEqual(h.state["gt"],3)
        send(h,"ORDER","x")
        self.assertEqual(h.state["phase"],"DIVIDE")
        self.assertFalse(h.state["delivered"])
        self.assertEqual(len(h.state["ledger"][0][-1]),5)
        send(h,"SPLIT","r")
        self.assertEqual(h.state["gt"],7)
        self.assertFalse(h.state["delivered"])
        send(h,"CONFIRM")
        self.assertEqual(totals(h),dict(light=4,medium=3,heavy=3,infantry=4,q=2))
        self.assertEqual(h.state["phase"],"DONE")
        q=release(h)
        self.assertEqual(q["points"],16)
        self.assertEqual(q["pools"]["q"],["CW","equipment",7,2])
        self.assertFalse(q["ranked"] or q["strict"])

    def test_three_independent_rolls_before_infantry(self):
        h=drive(windows(1))
        self.assertEqual(len(h.state["ledger"][0][-1]),3)
        self.assertFalse(any(k=="infantry" for _,_,k,_ in h.state["delivered"]["5"]))
        self.assertEqual(h.state["gt"],5)

    def test_die_order_follows_sealed_sequence(self):
        v=base(order=["infantry","heavy","light","medium"])
        v["truck"][0][2]=[[n,2*n,3*n] for n in range(1,7)]
        v["inf"][0][2]=list(range(2,13))
        h=drive(v,11)
        a,b,c,d,e=h.state["ledger"][0][-1]
        self.assertEqual(totals(h),dict(light=d,medium=2*e,heavy=3*c,infantry=a+b,q=2))
        self.assertEqual(h.record()["cursor"],len(h.record()["events"][0]["draws"]))

    def test_corrected_or_arrival_date_profiles(self):
        self.assertEqual(totals(drive(base(basis="ARRIVE")))["heavy"],4)
        h=drive(base(basis="COMMON"))
        self.assertEqual(h.state["reason"],"UNRESOLVED_DH_DATE")
        self.assertFalse(h.state["delivered"] or h.state["used"])
        self.assertEqual(len(h.state["ledger"][0][-1]),5)
        with self.assertRaises(ValueError):
            release(h)

    def test_common_needs_same_outcome_not_same_row(self):
        v=base(basis="COMMON")
        v["truck"][1][2]=deepcopy(v["truck"][0][2])
        self.assertEqual(drive(v).state["phase"],"DONE")
        h=drive(windows(1,basis="COMMON"))
        self.assertEqual(h.state["reason"],"UNRESOLVED_DH_DRAW")
        self.assertEqual(h.record()["cursor"],0)

    def test_uncovered_arrival_at_end_is_not_zero(self):
        h=drive(windows(107,basis="ARRIVE"))
        self.assertEqual(h.state["reason"],"UNRESOLVED_DH_TABLE")
        self.assertEqual(h.record()["cursor"],0)
        self.assertEqual(drive(windows(107)).state["gt"],111)
        with self.assertRaises(ValueError):
            start(windows(108))

    def test_none_is_an_observed_result(self):
        v=base()
        v["inf"][0][2]=[0]*11
        h=drive(v)
        self.assertEqual(len(h.state["ledger"][0][-1]),5)
        self.assertEqual(totals(h)["infantry"],0)

    def test_months_use_real_week_labels(self):
        for a,b,ok in ((1,2,False),(2,3,True),(4,5,False),(6,7,True),(46,47,True)):
            self.assertEqual(next_order(windows(a,b)),ok)
        self.assertFalse(next_order(windows(3,4,k="z")))
        self.assertTrue(next_order(windows(4,5,k="z")))
        self.assertFalse(next_order(windows(5,6,k="z")))

    def test_exhausted_campaign_total(self):
        h=start(windows(1,3,7,11))
        for _ in range(3):
            while h.state["phase"]=="ARRIVE":
                send(h,"CONFIRM")
            send(h,"ORDER","x")
            send(h,"SPLIT","r")
        while h.state["phase"]=="ARRIVE":
            send(h,"CONFIRM")
        self.assertEqual(h.candidates("CW"),[["ORDER",[]]])
        send(h,"ORDER")
        self.assertEqual(h.state["used"]["q"],6)

    def test_dash_is_not_free_extra_capacity(self):
        h=drive(windows(3,k="h",n=1))
        self.assertEqual(h.state["reason"],"UNRESOLVED_DH_RATE")
        self.assertFalse(h.record()["cursor"])
        self.assertEqual(release(drive(windows(3,k="h",n=1,dash="TOTAL")))["points"],17)
        self.assertNotIn(["ORDER",["x"]],start(windows(3,k="h",n=2,dash="TOTAL")).candidates("CW"))

    def test_first_and_last_planning_weeks(self):
        for gt,want in ((1,False),(2,True),(3,True),(4,False)):
            v=windows(gt)
            v["fixed"]["q"][3:]=[2,3]
            self.assertEqual(["ORDER",["x"]] in start(v).candidates("CW"),want)


class Allocation(unittest.TestCase):
    def test_sealed_manifest_may_concentrate_types_after_production(self):
        rows=[[1,"west","infantry",4],[1,"east","q",1],[2,"east","light",4],
              [2,"east","q",1],[3,"west","heavy",3],[3,"east","medium",3]]
        offers={"r":dict(manifest=rows),"lost":dict(manifest=rows[:-1]),
                "bad":dict(manifest=rows+[[1,"east","q",2]])}
        h=start(base(routes=offers))
        send(h,"ORDER","x")
        self.assertEqual(h.candidates("CW"),[["SPLIT",["r"]]])
        self.assertEqual(h.observe("CW")["routes"],{"r":sorted(rows)})
        with self.assertRaises(ValueError):
            send(h,"SPLIT","lost")
        send(h,"SPLIT","r")
        send(h,"CONFIRM")
        self.assertEqual(release(h)["arrivals"],{"7":sorted(rows)})
        for row in ([1,"east","z",False],[1,"west","unknown",2],[0,"east","q",2],
                    [3,"elsewhere","q",1],[1,"east",[]],None):
            with self.assertRaises(ValueError):
                start(base(routes={"r":{"manifest":[row]}}))

    def test_combined_balancing_and_destination(self):
        h=drive(base(routes={"r":route(city="east",trucks=3,west={"q":1},order=[3,2,1])}))
        items=h.state["delivered"]["7"]
        self.assertEqual([sum(n for os,c,k,n in items if os==p) for p in (1,2,3)],[5,5,6])
        self.assertEqual({c for _,c,k,n in items if k=="infantry"},{"east"})
        self.assertEqual(sum(n for _,c,k,n in items if c=="west"),4)

    def test_exact_fraction_across_all_truck_classes(self):
        h=start(base(share=29,routes={"min":route(trucks=2),"up":route(trucks=3),
                                     "auto":route(trucks="MAX",priority=[2,1,0])}))
        send(h,"ORDER","x")
        self.assertEqual(h.candidates("CW"),[["SPLIT",["auto"]],["SPLIT",["min"]]])
        send(h,"SPLIT","auto")
        send(h,"CONFIRM")
        self.assertEqual(sum(n for _,c,k,n in h.state["delivered"]["7"]
                             if c=="west" and k=="heavy"),2)

    def test_unknown_allocation_holds_without_an_extra_draw(self):
        for spec in (route(trucks=4),route(west={"q":3}),route(west={"h":1})):
            h=start(base(routes={"r":spec}))
            send(h,"ORDER","x")
            before=h.record()["cursor"]
            self.assertEqual(h.candidates("CW"),[["HOLD",[]]])
            send(h,"HOLD")
            self.assertEqual(h.state["reason"],"UNRESOLVED_DH_ALLOCATION")
            self.assertEqual(h.record()["cursor"],before)
            self.assertFalse(h.state["delivered"])

    def test_extra_schedule_does_not_count_as_production(self):
        v=base(extra={"e":[7,3,"west",{"q":14,"h":1}]})
        h=drive(v)
        q=release(h)
        self.assertEqual(q["points"],16)
        self.assertEqual(q["extra"],v["extra"])
        self.assertEqual(totals(h)["q"],2)
        self.assertEqual(q["pools"]["h"][-1],0)

    def test_separate_weeks_and_same_week_boundaries(self):
        h=drive(windows(3,7,extra={"first":[1,1,"east",{"z":2}],
                                  "last":[111,3,"west",{"q":1}]}))
        self.assertEqual(h.state["gt"],111)
        self.assertEqual(list(h.state["extra"]),["first","last"])
        self.assertEqual(len(h.state["delivered"]),2)
        self.assertEqual(h.state["ledger"][3][1],"ORDER")

    def test_direct_manifest_validation_mixed_types_allowed(self):
        v=base()
        counts={"light":2,"infantry":2,"q":2}
        entries=[[1,"west","infantry",2],[2,"east","light",2],[3,"east","q",2]]
        m.check_allocation(v,counts,entries)
        for pos,col,val in ((0,3,3),(2,0,1),(1,1,"west"),(1,3,True),(2,2,"z")):
            copy=deepcopy(entries)
            copy[pos][col]=val
            with self.assertRaises(ValueError):
                m.check_allocation(v,counts,copy)
        with self.assertRaises(ValueError):
            m.check_allocation(v,counts,[[1,"west","infantry",1],[1,"east","infantry",1],
                                         *entries[1:]])


class Security(unittest.TestCase):
    def test_equal_results_never_authenticate_a_roll(self):
        h=drive(base())
        cp=h.checkpoint()
        # Every face has the same production, so only replay can authenticate it.
        draw=cp["record"]["events"][0]["draws"][0]
        draw["raw"]=(draw["raw"]+1)%252
        with self.assertRaisesRegex(ValueError,"REPLAY_DIVERGENCE"):
            m.release(cp,expected=digest(cp))
        for dice in ([1]*4,[1]*6,[0]*5,[True]*5,[7]*5):
            s=h.state
            s["ledger"][0][3]=dice
            with self.assertRaises(ValueError):
                m.validate(s)

    def test_forecast_hidden_until_roll_and_private_after(self):
        h=start(base())
        before=h.record()
        for actor,op,args in (("AX","ORDER",["x"]),("CW","ORDER",["y"]),
                              ("CW","SPLIT",["r"]),("CW","ORDER",["x",3])):
            with self.assertRaises(ValueError):
                h.submit("bad",0,actor,op,args)
            self.assertEqual(h.record(),before)
        self.assertFalse(h.observe("CW").get("current"))
        send(h,"ORDER","x")
        self.assertEqual(h.observe("AX"),{"version":1})
        self.assertFalse(h.candidates("AX"))
        h.observe("CW")["current"].clear()
        self.assertTrue(h.observe("CW")["current"])
        with self.assertRaises(ValueError):
            send(h,"ORDER","x")

    def test_seed_and_record_tampering(self):
        h=drive(base())
        cp=h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).state,h.state)
        for k in ("ledger","delivered","used","gt","phase","extra"):
            with self.assertRaises(ValueError):
                m.validate(h.state|{k:None})
        for key in ("events","state","cursor","tip","root"):
            bad=deepcopy(cp)
            bad["record"][key]=False
            with self.assertRaises(ValueError):
                m.release(bad,expected=digest(bad))
        with self.assertRaises(ValueError):
            m.release(cp,expected="bad")
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,4)
        self.assertFalse(h.disposition().ranked)

    def test_invalid_manifest(self):
        for patch in (dict(lag=3),dict(months=True),dict(dash="ALLOW"),dict(share=101),
                      dict(order=["light"]*4),dict(cities=["west","west"]),dict(proof=""),
                      dict(extra={"x":[4,0,"west",{"q":2}]}),dict(plans={"3":{"x":{"z":True}}}),
                      dict(routes={"a":route(trucks=True)}),dict(routes={"a":route(order=[1,1,3])}),
                      dict(routes={"a":route(priority=[False,1,2])}),dict(inf=[[1,107,[3]*10]]),
                      dict(plans={"3":{"x":{"infantry":1}}}),dict(routes={"a":route(city="bad")})):
            with self.assertRaises(ValueError,msg=str(patch)):
                start(base(**patch))

    def test_noncontiguous_and_malformed_bands(self):
        for key in ("inf","truck"):
            for column,value in enumerate((8,106,[])):
                v=base()
                v[key][-1][column]=value
                with self.assertRaises(ValueError):
                    start(v)
