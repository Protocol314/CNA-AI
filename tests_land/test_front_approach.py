"""FA. Artificial contact lines. The two approaches have different hostile neighbors."""
from copy import deepcopy
import unittest

from land import engine,front_approach as m,opening_stacks
from land.kernel import digest
from tests_land.test_opening_march import draft,prepare
from tests_land.test_opening_lift import finish as issue,game as assign
from tests_land.test_characteristics import entry,read


def board():
    d=draft()
    q=d["origin"]["source"]
    for k,at in zip("abd",("B1012","B1012","B1112")):
        u=q["army"]["units"][k]
        u.update(side="AX",at=at)
        q["arrival"]["units"][k]["source"]["side"]="AX"
        q["loads"]["units"][k]["nation"]="IT"
        role=q["marks"]["units"][k]["role"]
        tab=q["catalog"]["index"]
        tab.setdefault("IT",{})[k]=read(entry(k,cpa="14",maximum="8",role=role))
        del tab["CW"][k]
    d["ground"]["rules"]["track_factor"]="1/2"
    return d


def source(d=None):
    t=prepare(d or board())
    rules=t.pop("area")["rules"]
    rules.update(zoc_stack=1,zoc_strength=40,route_stack=3,
                 crossing=dict(cliff_up=[6,None,None],down=[2,3,3],up=[3,5,3],major=[1,2,3]))
    w=t["stacks"]
    for r in ("first","second"):
        for at in w["ground"][r]:
            w["ground"][r][at][0]="COMMON"
    w["ground"]["scale"]["common"]=11
    rules["terrain"]["clear"][3]=11
    t["stop"]=stop=opening_stacks.review(w,expected=digest(w))
    q=t["source"]["source"]
    b=q["base"]
    b["stop"]=stop["seal"]
    b.update(broken={},reserve=None,
             depots={side:dict(stock={},dummy={},unlimited={}) for side in ("CW","AX")})
    h=assign(t["source"])
    issue(h)
    t["lift"]=h.checkpoint()
    paths={"B1011":dict(move=["cliff_up",""],opposed={"B1012":["",""],"B1112":["","track"]}),
           "B1111":dict(move=["","unfinished"],opposed={"B1112":["down","road"]})}
    return t|dict(first=paths,second=deepcopy(paths),proof=[digest("N"),digest("S")],
                  rules=rules,supply="ASSUMED")


def bind(v):
    return m.bind(v,expected=digest(v))


def game(v=None):
    plan=bind(v or source())
    return engine.Engine(m.name,m.opening(plan,expected=plan["seal"]),17)


def send(h,who,op,*args):
    h.submit("a"+str(h.version),h.version,who,op,list(args))


def reach(h,at="B1011",way=""):
    send(h,"AX","PASS")
    send(h,"CW","STEP",at,way)
    send(h,"AX","DECLINE")
    send(h,"CW","CLOSE")
    return h.checkpoint()


def trial(at="B1011",way=""):
    v=source()
    cp=reach(game(v),at,way)
    return v,cp


class Contact(unittest.TestCase):
    def test_march_before_duty(self):
        v=source()
        h=game(v)
        self.assertEqual(h.candidates("CW"),[])
        send(h,"AX","PASS")
        self.assertEqual(h.candidates("CW"),[["STEP",["B1011",""]],["STEP",["B1111",""]],
                                            ["STEP",["B1111","track"]]])
        send(h,"CW","STEP","B1011","")
        self.assertEqual(h.state["spent"],"10")
        self.assertEqual(h.state["cohesion"],0)
        self.assertEqual(h.state["duties"],[])
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.candidates("AX"),[["DECLINE",[]]])
        send(h,"AX","DECLINE")
        self.assertEqual(h.candidates("CW"),[["CLOSE",[]]])
        send(h,"CW","CLOSE")
        self.assertEqual(h.state["duties"],["B1012","B1112"])
        self.assertEqual(h.disposition().outcome,"DUTY")
        self.assertFalse(h.disposition().strict)
        self.assertTrue(all(not h.candidates(w) for w in ("AX","CW")))
        cp=h.checkpoint()
        r=m.release(v,cp,expected=digest(cp))
        self.assertEqual(r["at"],"B1011")
        self.assertEqual(r["duties"],["B1012","B1112"])
        self.assertFalse(r["activated"])
        self.assertFalse(any(x["draws"] for x in cp["record"]["events"]))

    def test_track_or_walk(self):
        for way,cost in (("track","2"),("","4")):
            v,cp=trial("B1111",way)
            r=m.release(v,cp,expected=digest(cp))
            self.assertEqual((r["duties"],r["spent"]),(["B1112"],cost))
            self.assertEqual(r["support"]["B1112"]["lower"],40)
            self.assertEqual(r["support"]["B1112"]["points"],2)

    def test_no_step_into_occupied_or_stale(self):
        h=game()
        send(h,"AX","PASS")
        cp=h.checkpoint()
        for args in (("B1011","road"),("B1111","unfinished"),("B1012",""),("B1011",0)):
            with self.assertRaises(ValueError):
                send(h,"CW","STEP",*args)
        with self.assertRaises(ValueError):
            h.submit("id",0,"CW","STEP",["B1111",""])
        self.assertEqual(h.checkpoint(),cp)

    def test_observe(self):
        h=game()
        send(h,"AX","PASS")
        self.assertNotIn("member",h.observe("AX"))
        self.assertNotIn("support",h.observe("CW"))
        send(h,"CW","STEP","B1111","track")
        self.assertEqual(h.observe("AX")["at"],"B1111")
        self.assertNotIn("spent",h.observe("AX"))
        self.assertNotIn("duties",h.observe("CW"))
        self.assertEqual(h.observe("CW")["controlled_by"],["B1112"])

    def test_only_after_movement(self):
        h=game()
        send(h,"AX","PASS")
        send(h,"CW","STEP","B1011","")
        for who,op in (("CW","CLOSE"),("AX","REACT"),("CW","PASS"),("AX","CLOSE")):
            with self.assertRaises(ValueError):
                send(h,who,op)
        cp=h.checkpoint()
        with self.assertRaises(ValueError):
            m.release(source(),cp,expected=digest(cp))

    def test_threshold_is_strict_only_for_size(self):
        v=source()
        self.assertEqual(bind(v)["lines"]["B1111"]["support"]["B1112"]["lower"],40)
        for key,x in (("zoc_stack",2),("zoc_strength",41),("zoc_stack",False),("zoc_strength",True)):
            tmp=deepcopy(v)
            tmp["rules"][key]=x
            with self.assertRaises(ValueError):
                bind(tmp)

    def test_cliff_does_not_transmit(self):
        for val in ("cliff_down","cliff_up","major","sea","lake","wadi"):
            v=source()
            for k in ("first","second"):
                v[k]["B1111"]["opposed"]["B1112"]=[val,""]
            with self.assertRaises(ValueError):
                bind(v)

    def test_missing_and_extra_neighbors(self):
        for at in ("B1012","B1111","B0811","B1010"):
            v=source()
            for k in ("first","second"):
                edges=v[k]["B1011"]["opposed"]
                if at in edges:
                    edges.pop(at)
                else:
                    edges[at]=["",""]
            with self.assertRaisesRegex(ValueError,"FA_NEIGHBORS"):
                bind(v)

    def test_far_same_or_occupied_destinations(self):
        for at in ("B1010","B1012","B1112","B1008"):
            v=source()
            for k in ("first","second"):
                v[k][at]=v[k].pop("B1011")
            with self.assertRaises(ValueError):
                bind(v)

    def test_already_adjacent(self):
        d=board()
        d["origin"]["source"]["army"]["units"]["d"]["at"]="B1009"
        with self.assertRaisesRegex(ValueError,"FA_START"):
            bind(source(d))

    def test_idle_assets(self):
        for category in ("broken","reserve","positions","stock","dummy","unlimited"):
            v=source()
            b=v["source"]["source"]["base"]
            if category=="reserve":
                b["reserve"]=dict(at="B1011")
            elif category=="broken":
                b["broken"]={"B1011":{"asset":1}}
            elif category=="positions":
                b["trucks"]["CW"]["positions"]["B1011"]=dict(total=[0,0,0])
            elif category=="unlimited":
                b["depots"]["AX"]["unlimited"]={"city":["B1011"]}
            else:
                b["depots"]["CW"][category]["B1011"]="store"
            h=assign(v["source"])
            issue(h)
            v["lift"]=h.checkpoint()
            with self.assertRaisesRegex(ValueError,"FA_VACANT"):
                bind(v)

    def test_no_unread_shortcut(self):
        for move in (["","rail"],["cliff_up","track"],["down",""],["","road"],["","",True]):
            v=source()
            for k in ("first","second"):
                v[k]["B1011"]["move"]=move
            with self.assertRaises(ValueError):
                bind(v)

    def test_terrain_and_lift_changed(self):
        v=source()
        v["second"]["B1111"]["move"][1]="track"
        with self.assertRaises(ValueError):
            bind(v)
        v=source()
        v["proof"]*=2
        with self.assertRaises(ValueError):
            bind(v)
        v=source()
        v["lift"]["record"]["events"][0]["args"]=["x"]
        with self.assertRaises(ValueError):
            bind(v)

    def test_route_and_stop_capacity(self):
        v=source()
        v["rules"]["route_stack"]=1
        h=game(v)
        send(h,"AX","PASS")
        self.assertIn(["STEP",["B1111","track"]],h.candidates("CW"))
        self.assertIn(["STEP",["B1111",""]],h.candidates("CW"))
        v["rules"]["terrain"]["clear"][3]=1
        with self.assertRaises(ValueError):
            bind(v)

    def test_counter_and_cp_limits(self):
        d=board()
        d["origin"]["source"]["base"]["units"]["c"]["received"]=[1,0,0]
        with self.assertRaisesRegex(ValueError,"ET_SOLO"):
            bind(source(d))
        v=source()
        v["rules"]["crossing"]["cliff_up"][0]=13
        h=game(v)
        send(h,"AX","PASS")
        send(h,"CW","STEP","B1011","")
        self.assertEqual((h.state["spent"],h.state["cohesion"]),("17",-3))
        v["rules"]["crossing"]["cliff_up"][0]=14
        with self.assertRaises(ValueError):
            bind(v)

    def test_receipt_must_match_original_manifest(self):
        v,cp=trial()
        new=deepcopy(v)
        new["proof"][1]=digest("elsewhere")
        with self.assertRaises(ValueError):
            m.release(new,cp,expected=digest(cp))
        cp["record"]["events"][1]["args"]=["B1111",""]
        with self.assertRaises(ValueError):
            m.release(v,cp,expected=digest(cp))

    def test_no_backdated_or_allocated_state(self):
        h=game()
        cp=reach(h)
        for key,val in (("spent","0"),("duties",["B1112"]),("status","CLOSE")):
            with self.assertRaises(ValueError):
                m.validate(h.state|{key:val})
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,17)
        cp["start"]["plan"]["lines"].clear()
        self.assertEqual(h.state["duties"],["B1012","B1112"])

    def test_ready_condition_is_explicit(self):
        v=source()
        v.pop("supply",None)
        with self.assertRaises(ValueError):
            bind(v)
        for supply in (False,None,"EMPTY","UNKNOWN","VERIFIED"):
            v["supply"]=supply
            with self.assertRaises(ValueError):
                bind(v)
        v,cp=trial()
        self.assertEqual(m.release(v,cp,expected=digest(cp))["supply"],"ASSUMED")

    def test_readers_cannot_share_nested_rows(self):
        for key in ("move","opposed","border"):
            v=source()
            a,b=[v[j]["B1011"] for j in ("first","second")]
            if key=="border":
                b["opposed"]["B1012"]=a["opposed"]["B1012"]
            else:
                b[key]=a[key]
            with self.assertRaises(ValueError):
                bind(v)

    def test_capacity_is_not_a_terrain_code(self):
        for kind in ("CITY","MOUNTAIN"):
            v=source()
            ground=v["stacks"]["ground"]
            ground["scale"]["mountain"]=8
            for table in ("first","second"):
                for at in ground[table]:
                    ground[table][at][0]=kind
            v["rules"]["terrain"]["clear"][3]=ground["scale"][kind.lower()]
            w=v["stacks"]
            v["stop"]=stop=opening_stacks.review(w,expected=digest(w))
            v["source"]["source"]["base"]["stop"]=stop["seal"]
            h=assign(v["source"])
            issue(h)
            v["lift"]=h.checkpoint()
            with self.assertRaisesRegex(ValueError,"FA_GROUND"):
                bind(v)

    def test_resealed_plan_still_must_be_well_formed(self):
        base=bind(source())
        for kind in ("empty","over","negative","at","lower","remote","invented"):
            p=deepcopy(base)
            line=p["lines"]["B1011"]
            if kind=="empty":
                line["support"].clear()
            elif kind=="at":
                p["lines"]["B0000"]=p["lines"].pop("B1011")
            elif kind=="remote":
                line["support"]["B0202"]=line["support"].pop("B1012")
            elif kind=="lower":
                line["support"]["B1012"]["lower"]-=1
            elif kind=="invented":
                line["quotes"]["road"]=line["quotes"][""]
            else:
                line["quotes"][""]["spent"]="19" if kind=="over" else "-2"
            p.pop("seal")
            p["seal"]=digest(p)
            with self.assertRaises(ValueError,msg=kind):
                game_state=m.opening(p,expected=p["seal"])
                engine.Engine(m.name,game_state,3)

    def test_plan_and_pin(self):
        v=source()
        with self.assertRaises(ValueError):
            m.bind(v,expected=digest("unknown"))
        p=bind(v)
        p["lines"]["B1011"]["support"]["B1112"]["points"]=99
        with self.assertRaises(ValueError):
            m.opening(p,expected=p["seal"])
