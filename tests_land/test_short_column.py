"""EW. Two artificial weeks with one isolated area and a separate city."""
from copy import deepcopy
import unittest

from land import engine,opening_stacks,scenarios,short_column as m
from tests_land.test_opening_lift import finish as issue,game as choose
from land.kernel import SIDES,digest
from tests_land.test_opening_march import draft,prepare,plan as route
from tests_land.test_opening_ready import seal
from tests_land.test_season_clock import fixture
from tests_land.test_short_placement import batch,stamp,plan as place


def source():
    v=batch()
    ticket=prepare(draft())
    w=ticket["stacks"]
    b=ticket["source"]["source"]["base"]
    ground=w["ground"]
    city=v["base"]["depots"]["CW"]["unlimited"]["H"]
    for site in city[1:]:
        for key in ("first","second"):
            ground[key][site]=["CITY",False,"NONE"]
        ground["sites"][site]="LAND"
        ground["menus"]["a"].append(site)
    b.update({k:v["base"][k] for k in ("deferred","depots","parents")})
    ticket["stop"]=opening_stacks.review(w,expected=digest(w))
    b["stop"]=ticket["stop"]["seal"]
    h=choose(ticket["source"])
    issue(h)
    ticket["lift"]=h.checkpoint()
    p=route(ticket)
    v.update(base=deepcopy(b),stacks=deepcopy(w),grid=ticket["grid"])
    e=v["entries"]
    e["initial"]=sorted(b["units"])
    e["units"]={"n"+k:dict(z,face="n"+z["face"]) for k,z in e["units"].items()}
    e["calendar"]=[["n"+k for k in ids] for ids in e["calendar"]]
    for key in ("first","second"):
        v[key]={"n"+k:"n"+x if x else None for k,x in v[key].items()}
    w=scenarios.window("60.22",[1,1],[[2,3]],[[1,1],[2,3]],"AX",[1,3],mode="COMBINED")
    e["window"]=w["seal"]
    e["calendar"].extend([[],[],e["calendar"][2]])
    e["calendar"][2]=[]
    e["trucks"].extend([[0,0,0],[0,0,0],e["trucks"][2]])
    e["trucks"][2]=[0,0,0]
    for k in "efg":
        e["units"]["n"+k]["at"]=[2,3]
    stamp(v)
    assert v["base"]["seal"]==p["manifest"]
    calendar=fixture()
    calendar["dates"]=[[2020,1,2+i] if i<3 else [2020,2+(i-3)//4,1+(i-3)%4] for i in range(8)]
    rates=dict(faces=6,cw=[[1,2,1]],ax=dict(other=1))
    return dict(window=w,entry=v,admission=place(v),march=p,ticket=ticket,climate=calendar,table=rates)


def bind(v):
    return m.bind(v,expected=digest(v))


def game(v=None,seed=33):
    p=bind(v or source())
    return engine.Engine(m.name,m.opening(p,expected=p["seal"]),seed)


def send(h,action,*args):
    who=h.state["actor"]
    h.submit("cmd"+str(h.version),h.version,who,action,list(args))


def to_action(h,phase="END",lead="CW"):
    while h.state["phase"]!=phase:
        assert h.version<100
        op,args=h.candidates(h.state["actor"])[-1]
        send(h,op,*([lead] if op=="FIRST" else args))


def finish(h,v):
    to_action(h)
    cp=h.checkpoint()
    return m.release(v,cp,expected=digest(cp))


class Column(unittest.TestCase):
    def test_stationary_and_inclusive(self):
        v=source()
        h=game(v)
        x=finish(h,v)
        self.assertEqual([len(row["arrivals"]) for row in x["periods"]],[0,4,0,0,0,3])
        self.assertEqual(x["stop"],[2,3])
        self.assertEqual(x["portions"],12)
        self.assertEqual(len(x["positions"]),11)
        self.assertEqual(x["positions"]["c"],"B1010")
        self.assertEqual(x["received"],[3,2,0])
        self.assertIsNone(x["winner"])
        self.assertEqual(x["strict"],"UNRESOLVED")
        self.assertFalse(x["activated"])
        self.assertEqual(len([e for e in h.record()["events"] if e["action"]=="INITIATIVE"]),1)
        self.assertTrue(all(not h.candidates(a) for a in SIDES))
        self.assertEqual(x.pop("seal"),digest(x))

    def test_holder_decides_each_time(self):
        h=game()
        for who in ("CW","AX","CW"):
            self.assertEqual((h.state["phase"],h.state["actor"]),("FIRST","AX"))
            send(h,"FIRST",who)
            self.assertEqual(h.candidates("CW"),[])
            send(h,"WEATHER")
            if h.state["phase"]=="ARRIVE":
                send(h,"ARRIVE")
            self.assertEqual(h.state["actor"],who)
            send(h,"STOP")
            self.assertNotEqual(h.state["actor"],who)
            send(h,"STOP")
        self.assertEqual(h.state["phase"],"INITIATIVE")
        send(h,"INITIATIVE")
        self.assertIn(h.state["actor"],SIDES)

    def test_reject_skip_and_double_receipt(self):
        h=game()
        to_action(h,"ARRIVE")
        self.assertEqual(h.state["date"],[1,2])
        self.assertEqual(h.candidates("CW"),[["ARRIVE",[]]])
        before=h.checkpoint()
        for side,op in (("CW","STOP"),("AX","ARRIVE"),("CW","STEP")):
            with self.assertRaisesRegex(ValueError,"ILLEGAL_ORDER"):
                h.submit("bad",h.version,side,op,[])
        self.assertEqual(h.checkpoint(),before)
        send(h,"ARRIVE")
        with self.assertRaises(ValueError):
            send(h,"ARRIVE")
        self.assertEqual(len(h.observe("CW")["arrived"]),4)
        self.assertNotIn("arrived",h.observe("AX"))

    def test_march_and_both_portions(self):
        v=source()
        h=game(v)
        to_action(h,"PORTION")
        self.assertEqual(h.state["actor"],"CW")
        dest=next(row[1] for row in h.candidates("CW") if row[0]=="STEP")
        send(h,"STEP",*dest)
        cost=h.observe("CW")["spent"]
        self.assertNotEqual(cost,"0")
        send(h,"STOP")
        self.assertEqual(h.state["actor"],"AX")
        self.assertEqual(h.observe("CW")["spent"],cost)
        self.assertNotIn("at",h.observe("AX"))
        self.assertEqual(h.candidates("AX"),[["STOP",[]]])
        send(h,"STOP")
        self.assertEqual(h.observe("CW")["spent"],"0")
        self.assertEqual(h.observe("CW")["at"],dest[0])
        x=finish(h,v)
        self.assertEqual(x["periods"][0]["spent"],cost)
        self.assertEqual(x["positions"]["c"],dest[0])

    def test_excess_then_idle(self):
        v=source()
        for row in v["climate"]["rules"]["weather"].values():
            row.clear()
            row["normal"]=[11,22]
        h=game(v)
        to_action(h,"PORTION")
        for dest in ("B1110","B1010")*2:
            send(h,"STEP",dest,"")
        self.assertEqual(h.observe("CW")["cohesion"],-2)
        self.assertEqual(h.candidates("CW"),[["STOP",[]]])
        x=finish(h,v)
        self.assertEqual([t["cohesion"] for t in x["periods"][:2]],[-2,0])

    def test_partial_no_handoff(self):
        v=source()
        h=game(v)
        to_action(h,"ARRIVE")
        b=h.checkpoint()
        with self.assertRaises(ValueError):
            m.release(v,b,expected=digest(b))
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,33)

    def test_matching_parent_required(self):
        v=source()
        h=game(v)
        to_action(h)
        cp=h.checkpoint()
        v["admission"]=place(v["entry"],"SEPARATE")
        with self.assertRaises(ValueError):
            m.release(v,cp,expected=digest(cp))

    def test_restore_across_arrival_and_edited_dice(self):
        v=source()
        h=game(v)
        to_action(h,"ARRIVE")
        b=h.checkpoint()
        j=engine.restore(b,expected=digest(b))
        self.assertEqual(finish(h,v),finish(j,v))
        b["record"]["events"][1]["draws"][0]["raw"]^=1
        with self.assertRaises(ValueError):
            engine.restore(b,expected=digest(b))

    def test_no_prepaid_order(self):
        h=game()
        send(h,"FIRST","AX")
        before=h.checkpoint()
        for who,uid,version,op,args in (("AX","cmd0",1,"WEATHER",[]),("AX","stale",0,"WEATHER",[]),
                ("CW","bad",1,"WEATHER",[]),("AX","wrong",1,"WEATHER",[1])):
            with self.assertRaises(ValueError):
                h.submit(uid,version,who,op,args)
        self.assertEqual(h.checkpoint(),before)

    def test_no_claimed_permissions_or_new_clock(self):
        for edit in ("activated","clock","member","season","plan","window","policy","occupancy"):
            v=source()
            if edit=="activated":
                v["march"]["activated"]=True
                seal(v["march"])
            elif edit=="clock":
                v["window"]["length"]=3
                seal(v["window"])
            elif edit=="member":
                v["march"]["member"]="missing"
                seal(v["march"])
            elif edit=="season":
                v["climate"]=fixture()
            elif edit=="plan":
                v["admission"]["waves"][1][0]["at"]="A9999"
                seal(v["admission"])
            elif edit=="window":
                v["window"]=scenarios.window("60.23",[1,1],[[2,3]],[[1,1],[2,3]],
                                             "AX",[1,3],mode="COMBINED")
            elif edit=="policy":
                v["table"]["cw"]=[]
            else:
                v["march"]["free"]["B1010"]-=1
                seal(v["march"])
            with self.subTest(case=edit),self.assertRaises(ValueError):
                bind(v)

    def test_observations_and_menu_copies(self):
        h=game()
        initial=h.record()
        h.observe("CW")["arrived"]["bad"]={}
        h.candidates("AX")[0][1].clear()
        self.assertEqual(initial,h.record())
        self.assertEqual(h.observe("CW")["arrived"],{})

    def test_member_and_trucks_require_fresh_et(self):
        for key,bad in (("received",[]),("controlled",[False,False,False]),
                        ("motor",True),("current",7)):
            v=source()
            entry=v["entry"]
            k=v["march"]["member"]
            z=entry["base"]["units"][k]
            if key=="motor":
                entry["stacks"]["services"][k]["motor"]=True
                if "service" in z:
                    z["service"]["motor"]=True
            elif key=="current":
                entry["stacks"]["army"]["units"][k]["current"]=z["unit"]["current"]=bad
            else:
                z[key]=bad
            stamp(entry)
            v["admission"]=place(entry)
            v["march"]["manifest"]=entry["base"]["seal"]
            seal(v["march"])
            with self.subTest(key=key),self.assertRaises(ValueError):
                bind(v)

    def test_direct_apply_respects_portion(self):
        h=game()
        to_action(h,"PORTION","AX")
        state=h.state
        with self.assertRaises(ValueError):
            m.apply(state,"AX","STEP",["B1110",""],None)
        self.assertEqual(state,h.state)

    def test_missing_start(self):
        v=source()
        cp=game(v).checkpoint()
        del cp["start"]
        with self.assertRaises(ValueError):
            m.release(v,cp,expected=digest(cp))

    def test_terminal_is_not_restart(self):
        v=source()
        h=game(v)
        to_action(h)
        with self.assertRaises(ValueError):
            send(h,"FIRST","CW")
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,33)
