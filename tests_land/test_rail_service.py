"""DJ. Artificial west-east corridors, construction and private follow-up evidence."""
import unittest
from land import engine,rail_service as m
from land.kernel import digest
from tests_land.test_axis_pool import dates
from tests_land import test_infrastructure as co


def rider(at="a",n=1,**kw):
    return dict(at=at,start=at,sp=n,cpa=7,spent="0",training=False,working=False,pin=False,
                cohesion=0,side="CW")|kw


def case(**kw):
    people = {"u":rider(n=2),"v":rider("c",2),"w":rider("e",2)}
    return dict(proof=digest("domain"),dates=dates(),date=[3,1],outage=[4,3],line=list("abcde"),
                track=dict.fromkeys("abcde","intact"),origin="START",works=None,route="ACTIVE",
                hostile=[],zones=[],combat=[],limits={p:[0,6] for p in "abcde"},
                riders=people,after=dict.fromkeys(people,"0"),offers={"x":{"u":"c","v":"e","w":"a"}},
                rules=dict(bonus_limit=9,collapse=-20,idle_gain=4,vacate_gain=2,static_cpa=8),
                cap=3,capacity="PEAK",recovery="COMMON")|kw


def one(row=None,**kw):
    return case(riders={"u":row or rider()},after={"u":"0"},offers={"x":{"u":"d"}})|kw


def start(v):
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),10)


def send(h,op,*a):
    return h.submit("t"+str(h.version),h.version,"CW",op,list(a))


def finish(v):
    h=start(v)
    send(h,"RUN","x")
    if h.state["phase"]=="CHECK":
        send(h,"CLOSE")
    return h


def release(h):
    cp=h.checkpoint()
    return m.release(cp,expected=digest(cp))


def can(v):
    return ["RUN",["x"]] in start(v).candidates("CW")


def linked(cp,at="c",dest="a",**patch):
    line=list("dbac")
    return one(rider(at),offers={"x":{"u":dest}},line=line,date=[9,1],outage=[9,2],
               limits={k:[0,4] for k in line},works=cp,
               track=dict(d="gap",b="gap",a="intact",c="intact"))|patch


def built():
    x=co.track()
    x["basis"]="CHART"
    x["rules"]["variants"]["CHART"]["rail"][0]=1
    h=co.launch(x)
    co.step(h)
    return h.checkpoint()


class DirectionTests(unittest.TestCase):
    def test_two_directions_and_midway_relay(self):
        h=finish(case())
        r=release(h)
        self.assertEqual(r["positions"],dict(u="c",v="e",w="a"))
        self.assertEqual(r["loads"],dict(E=[2]*4,W=[2]*4))
        self.assertEqual(r["date"],[3,1])
        self.assertFalse(r["strict"] or r["ranked"])
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.record()["cursor"],0)
        self.assertFalse(h.disposition().strict)

    def test_aggregate_capacity_dispute_blocks_before_transport(self):
        self.assertFalse(can(case(capacity="TOTAL")))
        h=finish(case(capacity="COMMON"))
        self.assertEqual(h.state["reasons"],["UNRESOLVED_DJ_THROUGH"])
        self.assertFalse(h.state["trips"])
        with self.assertRaises(ValueError):
            release(h)
        self.assertTrue(can(case(capacity="COMMON",cap=4)))
        self.assertEqual(finish(case(capacity="COMMON",cap=4)).state["phase"],"DONE")

    def test_directional_capacity_is_not_shared(self):
        v=case(cap=2,offers={"x":{"u":"e","w":"a"}})
        self.assertTrue(can(v))
        v["offers"]["x"]["v"]="d"
        self.assertFalse(can(v))

    def test_terminal_swap_uses_final_station_occupancy(self):
        p=case(limits={k:[1,3] for k in "abcde"})
        self.assertTrue(can(p))
        p["offers"]={"x":{"v":"a"}}
        self.assertFalse(can(p))
        p["limits"]["a"][1]+=2
        self.assertTrue(can(p))

    def test_cut_excludes_the_west_even_without_crossing(self):
        self.assertTrue(can(one(hostile=["e"])))
        self.assertFalse(can(one(hostile=["e"],combat=["e"])))
        self.assertTrue(can(one(rider("c"),hostile=["b"],combat=["b"])))
        self.assertFalse(can(one(rider("e"),zones=["e"])))

    def test_gaps_damage_hostile_zoc_and_historical_route(self):
        for k in "abcd":
            for key in ("hostile","zones"):
                if key=="hostile" and k=="a":
                    with self.assertRaises(ValueError):
                        start(one(hostile=[k]))
                else:
                    self.assertFalse(can(one(**{key:[k]})))
            for status in ("damaged","gap"):
                v=one()
                v["track"][k]=status
                self.assertFalse(can(v))
        self.assertFalse(can(one(route="HISTORICAL")))

    def test_one_through_train_cannot_skip_an_empty_broken_leg(self):
        for block in (dict(zones=["c"]),dict(hostile=["c"])):
            p=case(offers={"x":{"u":"b","w":"d"}},**block)
            del p["riders"]["v"],p["after"]["v"]
            self.assertTrue(can(p))
            p["riders"]["w"]=rider("d")
            p["offers"]["x"]["w"]="e"
            self.assertFalse(can(p))

    def test_loss_of_one_os_per_calendar_month(self):
        self.assertFalse(can(one(outage=[3,1])))
        self.assertTrue(can(one(date=[3,2],outage=[3,1])))
        self.assertEqual(finish(one(outage=None)).state["reasons"],["UNRESOLVED_DJ_WATER"])
        with self.assertRaisesRegex(ValueError,"DJ_MONTH"):
            start(one(outage=[2,1]))


class Conduct(unittest.TestCase):
    def test_origin_cp_eligibility_and_parent_tasks(self):
        for patch in (dict(start="b"),dict(spent="1/2"),dict(spent="1"),dict(training=True),
                      dict(working=True),dict(pin=True),dict(cohesion=-20)):
            self.assertFalse(can(one(rider(**patch))))
        self.assertTrue(can(one(rider(cohesion=-19))))
        self.assertFalse(can(one(rider(n=4))))

    def test_reorganization_depends_on_actual_result(self):
        for level in (-9,-2,0,4):
            v=one(rider(cohesion=level))
            h=finish(v)
            if level>=0:
                self.assertEqual(release(h)["cohesion"],{"u":level})
            else:
                self.assertEqual(h.state["phase"],"UNRESOLVED")
                self.assertEqual(h.state["reasons"],["UNRESOLVED_DJ_RECOVERY"])
            for policy,n in (("BODY",min(level+4,0) if level<0 else level),("SEP",level)):
                self.assertEqual(release(finish(v|dict(recovery=policy)))["cohesion"],{"u":n})

    def test_later_spending_must_be_checked_and_stays_secret(self):
        a=start(one())
        for value in (None,"1/3","2"):
            h=start(one(after={"u":value}))
            self.assertEqual(h.observe("CW"),a.observe("CW"))
            self.assertEqual(h.candidates("CW"),a.candidates("CW"))
            send(h,"RUN","x")
            self.assertEqual(h.observe("AX"),{"version":1})
            with self.assertRaises(ValueError):
                send(h,"RUN","x")
            send(h,"CLOSE")
            self.assertEqual(h.state["reasons"],["UNRESOLVED_DJ_LATER"])
            with self.assertRaises(ValueError):
                release(h)

    def test_nonrider_not_recovered_or_billed(self):
        v=case(offers={"x":{"v":"b"}})
        v["after"]["w"]=None
        v["riders"]["u"]["cohesion"]=-3
        r=release(finish(v))
        self.assertEqual(r["cohesion"],{"v":0})
        self.assertEqual(r["positions"],dict(u="a",v="b",w="e"))

    def test_pass_does_not_make_an_unresolved_trip(self):
        h=start(one(rider(cohesion=-3),outage=None))
        send(h,"PASS")
        self.assertEqual(release(h)["cohesion"],{})
        self.assertFalse(h.candidates("CW"))


class Commissioning(unittest.TestCase):
    def test_shared_worker_must_survive_and_match_the_linked_window(self):
        def board(cp,at="a"):
            return linked(cp,origin="OPEN",riders={"i":rider(at)},after={"i":"0"},
                          offers={"x":{"i":"a" if at=="c" else "c"}})
        self.assertEqual(release(finish(board(built())))["positions"],{"i":"c"})
        with self.assertRaises(ValueError):
            start(board(built(),"c"))
        for i,events in ((0,{"loss":5}),(0,{"left":True,"cp":1}),(1,{"cp":1}),
                         (1,{"pin":True}),(1,{"react":True}),(1,{"loss":1}),
                         (1,{"loss":5}),(1,{"left":True,"react":True})):
            v=co.track()
            v["basis"]="CHART"
            v["rules"]["variants"]["CHART"]["rail"][0]=1
            v["setup"]["windows"][i]["events"]={"i":events}
            h=co.launch(v)
            co.step(h)
            with self.assertRaises(ValueError,msg=str(events)):
                start(board(h.checkpoint()))

    def test_other_passengers_cannot_remain_at_enemy_station(self):
        v=case(hostile=["c"],offers={"x":{"u":"b"}})
        with self.assertRaises(ValueError):
            start(v)

    def test_static_mobility_is_not_implied_by_a_free_ticket(self):
        h=finish(one(rider(cpa=0)))
        self.assertEqual(h.state["reasons"],["UNRESOLVED_DJ_STATIC"])
        self.assertFalse(h.state["trips"])
        with self.assertRaises(ValueError):
            release(h)

    def test_opened_track_list_cannot_be_rewritten(self):
        v=linked(built(),"a","c")
        s=start(v).state
        s["fresh"]=[]
        with self.assertRaises(ValueError):
            m.validate(s)
        s=start(one()).state
        s["fresh"]=["a"]
        with self.assertRaises(ValueError):
            m.validate(s)

    def test_repair_snapshot_cannot_hide_part_of_the_corridor(self):
        x=co.proposal()
        x["targets"]["go"]=["a"]
        x["setup"]["jobs"]["go"].update(kind="rail")
        for k in "abc":
            x["setup"]["sites"][k]["rail"]="intact"
        x["setup"]["sites"]["a"]["rail"]="damaged"
        h=co.launch(x)
        co.step(h)
        v=linked(h.checkpoint(),line=list("bac"),track=dict.fromkeys("bac","intact"),
                 limits={k:[0,3] for k in "bac"})
        self.assertTrue(can(v))
        del v["limits"]["b"],v["track"]["b"]
        v["line"].remove("b")
        with self.assertRaises(ValueError):
            start(v)

    def test_completed_construction_and_handback(self):
        cp=built()
        v=linked(cp)
        q=release(finish(v))
        self.assertEqual(q["works"],digest(cp))
        self.assertEqual(q["positions"],{"u":"a"})
        self.assertFalse(can(linked(cp,"c","b")))

    def test_new_origin_differs_from_repair(self):
        cp=built()
        self.assertFalse(can(linked(cp,"a","c")))
        h=finish(linked(cp,"a","c",origin="COMMON"))
        self.assertEqual(h.state["reasons"],["UNRESOLVED_DJ_HEAD"])
        self.assertTrue(can(linked(cp,"a","c",origin="OPEN")))
        x=co.track()
        x["setup"]["sites"]["a"]["rail"]="damaged"
        h=co.launch(x)
        co.step(h)
        self.assertEqual(finish(linked(h.checkpoint(),"a","c",origin="COMMON")).state["phase"],"DONE")

    def test_shifted_clock_line_and_track_are_not_host_overrides(self):
        cp=built()
        for patch in (dict(date=[9,3]),dict(line=list("cabd")),
                      dict(track=dict.fromkeys("dbac","intact")),dict(works=co.launch(co.track()).checkpoint())):
            with self.assertRaises(ValueError):
                start(linked(cp,**patch))
        cp["record"]["tip"]=digest("bad")
        with self.assertRaises(ValueError):
            start(linked(cp))

    def test_replayed_evidence_and_stale_submissions(self):
        h=start(one())
        before=h.record()
        for actor,op,args in (("AX","RUN",["x"]),("CW","CLOSE",[]),
                              ("CW","RUN",["bogus"]),("CW","RUN",["x","x"])):
            with self.assertRaises(ValueError):
                h.submit("bad",0,actor,op,args)
            self.assertEqual(before,h.record())
        send(h,"RUN","x")
        with self.assertRaises(ValueError):
            h.submit("bad",0,"CW","CLOSE",[])
        with self.assertRaises(ValueError):
            release(h)
        send(h,"CLOSE")
        cp=h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).record(),h.record())
        for k in ("positions","loads","trips","cohesion","ledger","phase","reasons"):
            with self.assertRaises(ValueError):
                m.validate(h.state|{k:None})
        cp["record"]["events"][0]["args"]=[]
        with self.assertRaises(ValueError):
            m.release(cp,expected=digest(cp))

    def test_invalid_source(self):
        for patch in (dict(proof=""),dict(combat=["b"]),dict(line=list("aa")),
                      dict(cap=True),dict(recovery="OK"),dict(offers={"x":{"no":"b"}}),
                      dict(offers={"x":{"u":"f"}}),dict(after={"u":"0.5"}),dict(after={}),
                      dict(outage=[3,0]),dict(riders={"u":rider(n=0)}),
                      dict(riders={"u":rider(side="AX")}),dict(riders={"u":rider(pin=1)}),
                      dict(limits={k:[2,2] for k in "abcde"}),dict(track={}),dict(works={})):
            with self.assertRaises(ValueError,msg=str(patch)):
                start(one(**patch))
