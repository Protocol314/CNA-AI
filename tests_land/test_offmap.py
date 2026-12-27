"""DA. Fictional network and charges."""
from copy import deepcopy
import unittest

from land import engine,offmap as m
from land.kernel import digest


def troop(**changes):
    return dict(side="AX",at="r",start="r",basic=8,spent=0,arrival="DEPLOYED",stack=1,
                motor=False,truck=False,handled=False,fuel=0,charge=0)|changes


def scene(**changes):
    return dict(proof=digest("sheets"),first=5,last=8,edition="COMMON",path="COMMON",
                boxes=["p","q","r","s"],ports=["p","r"],limits=[6,9,12],road=4,zero=2,
                tiles=[dict(id=i,cap=7,fixed=0,zeros=0,open=True) for i in "wxy"],
                distances=[[1,2,4],[2,3,5],[1,1,2],[1,3,8],[3,4,6],[2,2,3],
                           [4,6,9],[2,4,8],[1,3,4],[1,1,2]],units={"a":troop()})|changes


def open_game(v):
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),17)


def send(h,*args):
    h.submit("da"+str(h.version),h.version,"AX","MOVE" if args else "NEXT",list(args))


def quote(h,k="a",dest="w"):
    return m.assess(h.state,k,dest)["status"]


def go(n,**changes):
    return {str(i):troop(at="s",start="s",**changes) for i in range(n)}


class OffmapTests(unittest.TestCase):
    def test_possible_matches_small_road_search(self):
        from itertools import product
        for road in range(1,6):
            for caps in product(range(road+1),repeat=3):
                for zeros in product(range(2),repeat=3):
                    v=scene(road=road,zero=1)
                    for t,cap,z in zip(v["tiles"],caps,zeros):
                        t.update(cap=cap,zeros=1-z)
                    possible=set()
                    initial=((0,0,0),(0,0,0))
                    distinct={initial}
                    queue=[initial]
                    while queue:
                        used,empty=queue.pop()
                        for w in range(road+1):
                            for i in range(3):
                                if i and (sum(used)+w<=road or not (used[i-1]+empty[i-1])):
                                    break
                                if used[i]+w>caps[i] or (w==0 and empty[i]>=zeros[i]):
                                    continue
                                possible.add(w)
                                row=list(used)
                                marker=list(empty)
                                row[i]+=w
                                marker[i]+=int(w==0)
                                state=tuple(row),tuple(marker)
                                if state not in distinct:
                                    distinct.add(state)
                                    queue.append(state)
                                break
                    actual={w for w in range(road+2) if m._possible(v,w)}
                    self.assertEqual(actual,possible,(road,caps,zeros))
                    self.assertEqual(m._possible(v,None),bool(possible))

    def test_no_departure_through_permanently_full_gate(self):
        for stack in (0,1,None):
            for count in (1,3):
                v=scene(path="MAP",units={"a":troop(stack=stack)})
                for t in v["tiles"][:count]:
                    t.update(cap=4,fixed=4,zeros=2)
                self.assertEqual(quote(open_game(v)),"ILLEGAL")

    def test_a_permanent_gap_prevents_remote_placement(self):
        v=scene(path="MAP",units={"a":troop(stack=4)})
        v["tiles"][0]["cap"]=1
        v["tiles"][1]["cap"]=3
        self.assertEqual(quote(open_game(v)),"ILLEGAL")
        v["tiles"][1]["cap"]=4
        self.assertEqual(quote(open_game(v)),"OFFER")

    def test_known_bans_before_missing_rates(self):
        for patch in (dict(basic=10),dict(stack=None),dict(motor=True,charge=None)):
            u=troop(arrival="REPLACEMENT",**patch)
            h=open_game(scene(edition="BODY",units={"a":u}))
            self.assertEqual(quote(h),"ILLEGAL")
            self.assertEqual(quote(h,dest="q"),"ILLEGAL")

    def test_no_departure_for_permanent_gate_failure(self):
        for closed,stack in ((True,2),(False,5)):
            v=scene(units={"a":troop(stack=stack)})
            v["tiles"][0]["open"]=not closed
            h=open_game(v)
            self.assertEqual(quote(h),"ILLEGAL")
            self.assertEqual(quote(h,dest="q"),"OFFER")
            self.assertNotIn(["MOVE",["a","w"]],h.candidates("AX"))

    def test_moving_occupant_is_counted_only_on_arrival(self):
        v=scene(units={"a":troop(),"b":troop(at="w",start="w",stack=4)})
        h=open_game(v)
        for _ in range(2):
            send(h,"a","w")
            send(h)
        self.assertEqual(quote(h),"ILLEGAL")
        send(h,"b","s")
        send(h,"a","w")
        self.assertEqual(h.state["units"]["a"]["at"],"w")

    def test_matrix_both_ways_and_gaps(self):
        v = scene()
        names = v["boxes"]+["w"]
        i = 0
        for j,b in enumerate(names):
            for a in names[:j]:
                for src,dst in ((a,b),(b,a)):
                    for basic,col in ((1,2),(5,2),(6,1),(9,1),(10,None),(11,None),(12,0),(70,0)):
                        value = v["distances"][i][col] if col is not None else None
                        self.assertEqual(m.span(v,basic,src,dst),value)
                i += 1
        self.assertEqual(i,10)

    def test_direct_box_and_reset(self):
        h = open_game(scene(last=6))
        send(h,"a","q")
        self.assertEqual(h.state["units"]["a"]["at"],"q")
        self.assertEqual(h.state["units"]["a"]["spent"],8)
        self.assertEqual(h.candidates("AX"),[["NEXT",[]]])
        send(h)
        self.assertEqual(h.state["units"]["a"]["spent"],0)
        self.assertEqual(h.state["units"]["a"]["start"],"q")
        send(h)
        self.assertFalse(h.candidates("AX"))
        self.assertEqual(h.state["phase"],"CLOSED")
        self.assertEqual(h.record()["cursor"],0)

    def test_pause_resume_keeps_route(self):
        h = open_game(scene())
        send(h,"a","w")
        send(h)
        leg = h.state["units"]["a"]["leg"]
        self.assertEqual(leg,dict(origin="r",goal="w",span=3,progress=1,back=False))
        self.assertIsNone(h.state["units"]["a"]["at"])
        send(h)
        self.assertEqual(h.state["units"]["a"]["leg"],leg)
        self.assertEqual(quote(h,dest="p"),"ILLEGAL")
        send(h,"a","w")
        send(h)
        send(h,"a","w")
        self.assertEqual(h.state["units"]["a"]["at"],"w")
        self.assertIsNone(h.state["units"]["a"]["leg"])

    def test_return_costs_one_stage_each_step(self):
        h = open_game(scene(units={"a":troop(motor=True,fuel=12,charge=3)}))
        for goal in ["w","w","r","r"]:
            send(h,"a",goal)
            u = h.state["units"]["a"]
            if goal=="r" and u["leg"]:
                self.assertEqual(u["leg"]["progress"],1)
                self.assertTrue(u["leg"]["back"])
            send(h)
            if u["leg"] and u["leg"]["back"]:
                self.assertEqual(quote(h),"UNRESOLVED")
        u = h.state["units"]["a"]
        self.assertEqual([u["at"],u["fuel"],u["spent"]],["r",0,8])
        self.assertEqual([r["fuel"] for r in h.state["ledger"] if r["op"]=="MOVE"],[3]*4)

    def test_reverse_returns_to_gate(self):
        h = open_game(scene(units={"a":troop(at="w",start="w")}))
        send(h,"a","r")
        send(h)
        send(h,"a","w")
        self.assertEqual(h.state["units"]["a"]["at"],"w")
        self.assertEqual(h.state["entered"],["a"])

    def test_origin_only_first_cell(self):
        for a,b in (("x","x"),("x","w"),("w","x")):
            h=open_game(scene(units={"a":troop(at=a,start=b)}))
            self.assertEqual(h.candidates("AX"),[["NEXT",[]]])
        h=open_game(scene(units={"a":troop(at="w",start="w")}))
        self.assertEqual(quote(h,dest="s"),"OFFER")
        self.assertEqual(quote(h,dest="x"),"ILLEGAL")

    def test_arrival_cannot_leave_twice(self):
        h = open_game(scene(units=go(1)))
        send(h,"0","w")
        self.assertEqual(quote(h,"0","s"),"ILLEGAL")
        send(h)
        send(h,"0","s")
        self.assertEqual(h.state["units"]["0"]["at"],"s")

    def test_arrival_scope(self):
        for kind in ("REINFORCEMENT","REPLACEMENT","DEPLOYED"):
            for at in "pqrs":
                for edition,mark in (("COMMON","UNRESOLVED"),("ERRATA","OFFER"),("BODY","ILLEGAL")):
                    h=open_game(scene(edition=edition,units={"a":troop(arrival=kind,at=at,start=at)}))
                    out = mark if kind!="DEPLOYED" and at in "pr" else "OFFER"
                    self.assertEqual(quote(h),out)
                    send(h)
                    self.assertEqual(quote(h),"OFFER")

    def test_blocked_actions_precede_arrival_disagreement(self):
        for change in (dict(basic=0),dict(spent=1),dict(handled=True,motor=True,truck=True,charge=1),
                       dict(motor=True,fuel=1,charge=2)):
            h=open_game(scene(units={"a":troop(**change,arrival="REINFORCEMENT")}))
            self.assertEqual(quote(h),"ILLEGAL")

    def test_handling_reset_and_no_breakdown(self):
        h=open_game(scene(units={"a":troop(motor=True,truck=True,handled=True,fuel=5,charge=3)}))
        self.assertEqual(h.candidates("AX"),[["NEXT",[]]])
        send(h)
        send(h,"a","w")
        send(h)
        self.assertEqual(h.state["units"]["a"]["fuel"],2)
        self.assertEqual(h.candidates("AX"),[["NEXT",[]]])
        self.assertFalse(any(r["draws"] for r in h.record()["events"]))

    def test_unknown_spend_stack_or_speed(self):
        for kw in (dict(motor=True,charge=None),dict(basic=11),dict(stack=None)):
            h=open_game(scene(units={"a":troop(**kw)}))
            self.assertEqual(quote(h),"UNRESOLVED")
            self.assertEqual(h.candidates("AX"),[["NEXT",[]]])

    def test_no_stack_limit_in_box(self):
        h=open_game(scene(units={str(i):troop(stack=4) for i in range(9)}))
        for k in range(9):
            send(h,str(k),"q")
        self.assertEqual([u["at"] for u in h.state["units"].values()],["q"]*9)

    def test_spill_only_after_full_threshold(self):
        h=open_game(scene(path="MAP",units=go(6,stack=2)))
        for k in range(6):
            send(h,str(k),"w")
        s=h.state
        self.assertEqual([s["units"][k]["at"] for k in s["entered"]],list("wwxxyy"))

    def test_spill_conflict_keeps_incumbents(self):
        h=open_game(scene(units=go(3,stack=2)))
        send(h,"0","w")
        send(h,"1","w")
        self.assertEqual(quote(h,"2"),"UNRESOLVED")
        prev=h.checkpoint()
        with self.assertRaises(ValueError):
            send(h,"2","w")
        self.assertEqual(h.checkpoint(),prev)

    def test_no_jump_over_closure(self):
        v=scene(path="MAP",units=go(3,stack=2))
        v["tiles"][1]["open"]=False
        h=open_game(v)
        send(h,"0","w")
        send(h,"1","w")
        self.assertEqual(quote(h,"2"),"ILLEGAL")

    def test_existing_stack_does_not_help_reach_threshold(self):
        v=scene(path="MAP",units=go(2,stack=2))
        v["tiles"][0]["fixed"]=2
        h=open_game(v)
        send(h,"0","w")
        self.assertEqual(quote(h,"1"),"ILLEGAL")
        send(h)
        self.assertEqual(quote(h,"1"),"ILLEGAL")

    def test_exiting_gate_frees_capacity(self):
        v=scene(units=go(1,stack=2)|{"exit":troop(at="w",start="w",stack=3)})
        h=open_game(v)
        self.assertEqual(quote(h,"0"),"ILLEGAL")
        send(h,"exit","s")
        send(h,"0","w")
        self.assertEqual(h.state["entered"],["0"])

    def test_terrain_tighter_than_road_and_zero_limit(self):
        v=scene(units=go(2,stack=2)|{"a":troop(stack=0,start="s",at="s")})
        v["tiles"][0].update(cap=3,zeros=2)
        h=open_game(v)
        send(h,"0","w")
        self.assertEqual(quote(h,"1"),"ILLEGAL")
        self.assertEqual(quote(h),"ILLEGAL")

    def test_no_road_overflow_with_one_oversized_unit(self):
        h=open_game(scene(path="MAP",units=go(1,stack=5)))
        self.assertEqual(quote(h,"0"),"ILLEGAL")

    def test_reject_unknown_schema_and_unsafe_sites(self):
        for kw in (dict(first=True),dict(last=334),dict(first=10),dict(limits=[2,3,3]),
                   dict(boxes=list("pqrr")),dict(ports=["p","t"]),dict(path="SEA"),
                   dict(edition="STRICT"),dict(proof="short"),dict(orders=[])):
            with self.assertRaises(ValueError):
                open_game(scene(**kw))
        for key in ("id","open","cap","fixed","zeros"):
            v=scene()
            v["tiles"][1][key]=dict(id="q",open=None,cap=True,fixed=8,zeros=3)[key]
            with self.assertRaises(ValueError):
                open_game(v)

    def test_bad_tariff_input(self):
        for row in ([1,2,False],[1,None,3],[0,1,2],[3,2,1],[1,1],[]):
            v=scene()
            v["distances"][-1]=row
            with self.assertRaises(ValueError):
                open_game(v)

    def test_bad_manifest(self):
        for kw in (dict(side="CW"),dict(handled=True),dict(truck=True),dict(spent=True),
                   dict(basic=-1),dict(stack=True),dict(at="sea"),dict(fuel=1),dict(charge=5),
                   dict(motor=True),dict(leg=None),dict(at="x",start="x",arrival="REPLACEMENT")):
            with self.assertRaises(ValueError):
                open_game(scene(units={"a":troop(**kw)}))

    def test_one_writer_and_masked_views(self):
        v=scene()
        h=open_game(v)
        self.assertEqual(h.candidates("CW"),[])
        self.assertEqual(h.observe("CW"),{"version":0})
        self.assertNotIn("proof",h.observe("AX"))
        with self.assertRaises(ValueError):
            h.submit("no",0,"CW","MOVE",["a","w"])
        view=h.observe("AX")
        view["units"]["a"]["spent"]=4
        v["units"]["a"]["basic"]=2
        send(h,"a","w")
        self.assertEqual(h.state["units"]["a"]["spent"],8)
        with self.assertRaises(ValueError):
            h.submit("no",0,"AX","NEXT",[])
        self.assertEqual(h.version,1)

    def test_validated_transfer_and_integrity(self):
        h=open_game(scene(first=333,last=333))
        cp=h.checkpoint()
        with self.assertRaises(ValueError):
            m.release(cp,expected=digest(cp))
        send(h,"a","w")
        send(h)
        cp=h.checkpoint()
        out=m.release(cp,expected=digest(cp))
        self.assertEqual(out["os"],333)
        self.assertEqual(out["units"]["a"]["leg"]["progress"],1)
        self.assertEqual([out["strict"],out["ranked"]],[False,False])
        out["units"]["a"]["leg"]["progress"]=5
        self.assertEqual(h.state["units"]["a"]["leg"]["progress"],1)
        for key,value in (("cursor",1),("tip","a"*64),("state","b"*64)):
            fake=deepcopy(cp)
            fake["record"][key]=value
            with self.assertRaises(ValueError):
                m.release(fake,expected=digest(fake))
        self.assertFalse(h.disposition().strict)
        self.assertEqual(h.disposition().scope,"OFFMAP_REVIEW")

    def test_origin_commitment_and_no_reopening(self):
        v=scene()
        with self.assertRaises(ValueError):
            m.opening(v,expected="f"*64)
        h=open_game(v)
        send(h,"a","w")
        for key,value in (("entered",["a"]),("os",4),("phase","CLOSED"),("ledger",[])):
            with self.assertRaises(ValueError):
                m.validate(h.state|{key:value})
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,17)
        fake=h.state
        fake["plan"]["limits"][1]=10
        with self.assertRaises(ValueError):
            m.validate(fake)

    def test_ledger_mutations_and_exact_replay(self):
        h=open_game(scene())
        send(h,"a","w")
        send(h)
        send(h,"a","r")
        for field in ("spent","fuel","goal","op","uid","os","at","leg"):
            s=h.state
            s["ledger"][0][field]=None if s["ledger"][0].get(field) is not None else "nowhere"
            with self.assertRaises(ValueError):
                m.validate(s)
        cp=h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).state,h.state)
        with self.assertRaises(ValueError):
            engine.Engine(m.name,cp["start"],17,profile="FULL-STRICT")
