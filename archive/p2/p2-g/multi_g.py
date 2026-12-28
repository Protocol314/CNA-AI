"""Two independent §15.2 target hexes in one §5.2 III.G.3 assignment window.

A closed synthetic stationary repeat, with no support, early departure, partial
commitment or shared counter. The host retains these records. A seat receives
only the P2-D adapter. Target order for later resolution belongs to the active
side and must not be inferred from which seat locked its allocation first.
"""
from copy import deepcopy
from dataclasses import replace

import allocation
import board
from board import require, token
import bridge
import combat
import costs
from custody import digest
import duty
import phase
import points
import pursuit
import renew
import reserve_g

PROFILE = "DEV-LAND-DUAL"
G = "III.G.3"


def _opening_hash(cursor,seg,orders,traits,duties,rate):
    return digest([combat.plain(cursor),combat.plain(seg),
                   *([combat.plain(r) for r in rows] for rows in (orders,traits,duties)),rate])


def _opening(dpack,active,seed,name):
    require(type(active) is str and active in board.SIDES and token(name)
            and type(seed) is int and 0<=seed<2**63,"DUAL_IDENTITY")
    other = phase.OPPOSITE[active]
    tiles = tuple(board.Tile(f"h{i}",i,0) for i in range(13) if i!=6)
    grid = board.Board(tiles,())
    units = tuple(u for suffix,q in (("",1),("2",8)) for u in (
        board.Unit("a"+suffix,active,f"h{q}",points.Account(18),defense=12),
        board.Unit("b"+suffix,other,f"h{q+1}",points.Account(18),defense=12,
                   size="brigade",stack=2)))
    rules = dpack.movement
    seg = board.ready(grid,board.Segment(units),rules)
    traits = tuple(allocation.Trait(u.key,u.defense) for u in units)
    eligible = tuple(u.key for u in units if u.side==active)
    c = phase.Cursor(1,node="III.G.4",os=1,holder=active,first=active,active=active,
                     cycle=1,organized=7)
    # The first post-combat snapshot is an input fixture, not a played cycle.
    origin = dict(id=name,seed=seed,tiles=[combat.plain(t) for t in tiles],
                  cursor=combat.plain(c),segment=combat.plain(seg))
    prefix = []
    def advance(actor,action,choice,args=()):
        nonlocal c
        owners,edges = dpack.graph.options(c)
        node = c.node
        if choice:
            require(choice in edges and (actor in owners or actor=="JOINT" and owners==board.SIDES),
                    "DUAL_EDGE")
            e = edges[choice]
            c = replace(phase.EFFECTS[e.effect](c),node=e.target)
        c = replace(c,version=c.version+1)
        prefix.append(dict(node=node,action=action,args=list(args),choice=choice,actor=actor,
                           target=c.node,version=c.version))

    seg = reserve_g.release(grid,seg,active,c.cycle,(),rules)
    advance(active,"RELEASE","ACK")
    advance(active,"AGAIN","AGAIN")
    advance("ENGINE","NEXT","NEXT")
    seg = pursuit.finish(grid,seg,active,rules)
    advance(active,"DONE","DONE")
    require(not any(u.motor or u.reserve or u.breakdown for u in seg.units),"DUAL_WEAR")
    advance("ENGINE","CHECK","")
    advance("JOINT","ACK","ACK")
    targets,optional = renew.options(grid,seg,active,rules,eligible=eligible)
    require(targets==("h2","h9") and not optional and seg.obligations==("b","b2")
            and all(seg.unit(k).repeat for k in eligible),"UNRESOLVED_DUAL_DUTY")
    duties = duty.assess(grid,seg,active,rules,eligible=eligible)
    orders = renew.declare(grid,seg,active,rules,targets,eligible=eligible)
    require(orders==duty.declare(duties,active,tuple((t,"ASSAULT") for t in targets))
            and len(orders)==2 and tuple(o.units for o in orders)==(("a",),("a2",)),"DUAL_ORDER")
    advance(active,"DECLARE","",targets)
    require(c.node==G and c.cycle==2,"DUAL_CURSOR")
    state_hash = _opening_hash(c,seg,orders,traits,duties,dpack.rates["attack"])
    tip = digest([PROFILE,dpack.graph.hash,origin,prefix,state_hash])
    return bridge.Start(name,tip,state_hash,seed,grid,c,seg,traits,orders,duties),origin,prefix


def fixture(dpack,*,active="AX",seed=17,name="dual"):
    return _opening(dpack,active,seed,name)[0]


def _expected(start,actor):
    """Require each assigned counter exactly once for its own declared hex."""
    target = {k:o.target for o in start.orders for k in o.units}
    return tuple(sorted((t.key,target.get(t.key,u.at),"CLOSE",t.toe) for t in start.traits
                        if (u:=start.segment.unit(t.key)).side==actor))


def _lock(start,s,actor,rows,rules):
    context = start.grid,s.segment,start.traits,actor
    if s.cursor.node==G+".a":
        return allocation.positions(*context,rows)
    if s.cursor.node==G+".b":
        return allocation.barrage(*context,s.stance,rows)
    require(s.cursor.node==G+".d","DUAL_WINDOW")
    chosen = allocation.assign(*context,s.cursor.active,s.stance,rows)
    require(chosen==_expected(start,actor),"UNRESOLVED_DUAL_SPLIT")
    for k,_,_,_ in chosen:
        points.validate_activity(s.segment.unit(k).account,rules,
                                 "ATTACK" if actor==s.cursor.active else "DEFEND")
    return chosen


def _classify(start,s,rates):
    active = s.cursor.active
    attacks = tuple(row for row in s.assignments if s.segment.unit(row[0]).side==active)
    probes = allocation.probe(start.traits,attacks)
    require(probes==tuple((o.target,"ASSAULT") for o in start.orders),"UNRESOLVED_DUAL_MODE")
    facts = tuple(costs.Fact("ASSAULT",s.segment.unit(o.units[0]).at,o.target) for o in start.orders)
    return replace(s,probes=probes,quotes=costs.quote(s.segment,active,facts,rates))


class Session(combat.Session):
    """P2-D writer, graph and engine windows with a two-target joint validator."""
    def __init__(self,dpack,start):
        require(type(start) is bridge.Start and type(start.cursor) is phase.Cursor
                and type(start.grid) is board.Board,"DUAL_START")
        pinned,origin,prefix = _opening(dpack,start.cursor.active,start.seed,start.parent)
        require(replace(start,grid=pinned.grid)==pinned and start.grid.tiles==pinned.grid.tiles
                and not start.grid.links,"DUAL_START")
        super().__init__(replace(dpack,starts={start.parent:pinned}),start.parent,start.parent)
        self._raw.update(profile=PROFILE,origin=origin,prefix=prefix)
        self._tip = digest(self._raw)

    def window(self):
        actors,actions = super().window()
        return actors,("PASS",) if "RETREAT" in actions else actions

    def candidates(self,actor,limit=16):
        with self._lock:
            require(type(limit) is int and 1<=limit<=128,"LIMIT")
            view = self.observe(actor)
            if not view["actions"]:
                return []
            action, = view["actions"]
            rows = []
            if action=="ASSIGN":
                plan = {k:o["target"] for o in view["orders"] for k in o["units"]}
                rows = [[k,plan.get(k,u["at"]),"CLOSE",u["card"]["toe"]]
                        for k,u in sorted(view["own"].items())]
            return [dict(action=action,args=rows)]

    def submit(self,cmd,version,actor,action,args):
        with self._lock:
            if action=="PASS":
                return super().submit(cmd,version,actor,action,args)
            require(token(cmd) and type(version) is int and version==self.version,"VERSION")
            actors,actions = self.window()
            require(type(actor) is str and actor in board.SIDES and actor in actors
                    and type(action) is str and action in actions,"WINDOW")
            require((actor,cmd) not in self._used,"DUPLICATE")
            rows = combat._normalize(action,args)
            s = self._state
            owned = {u.key for u in s.segment.units if u.side==actor}
            require(all(row[0] in owned for row in rows),"NOT_OWNED")
            plan = _lock(self._start,s,actor,rows,self._pack.movement)
            if s.waiting:
                combined = tuple(sorted(s.waiting[0][1]+plan))
                field = combat.JOINT[s.cursor.node][1]
                nxt = replace(s,waiting=(),**{field:combined})
                if action=="ASSIGN":
                    nxt = _classify(self._start,nxt,self._pack.rates)
                choice = "ACK"
            else:
                nxt = replace(s,waiting=((actor,plan),))
                choice = ""
            self._commit(cmd,actor,action,rows,nxt,choice)
            return dict(id=cmd,version=self.version,action=action)


def partition(start,state,*,order=None):
    """Project a replayed, trusted handoff into two disjoint read-only packets.

    Child states share a single pre-result cursor. The host must settle both
    before taking the graph edge. No quote has yet debited either account.
    """
    require(type(start) is bridge.Start and type(state) is combat.State
            and state.hold=="CLOSE_HANDOFF" and state.segment==start.segment
            and state.cursor==replace(start.cursor,node=G+".f",version=start.cursor.version+10)
            and not (state.waiting or state.stance or state.barrage or state.pinned or state.spent
                     or state.settled or state.index),"DUAL_HANDOFF")
    rows = tuple(sorted(_expected(start,"AX")+_expected(start,"CW")))
    targets = tuple(o.target for o in start.orders)
    require(targets==("h2","h9") and state.probes==tuple((h,"ASSAULT") for h in targets)
            and state.assignments==rows and len(rows)==4 and type(state.quotes) is tuple
            and all(type(q) is costs.Charge for q in state.quotes) and
            tuple(q.unit for q in state.quotes)==tuple(r[0] for r in rows),"DUAL_ASSIGNMENT")
    if order is None:
        order = targets
    require(type(order) is tuple and all(token(t) for t in order)
            and tuple(sorted(order))==targets,"DUAL_RESOLUTION_ORDER")
    packets = []
    for h in order:
        assigned = tuple(r for r in rows if r[1]==h)
        require(len(assigned)==2,"DUAL_PAIR")
        a,b = (r[0] for r in assigned)
        units = state.segment.unit(a),state.segment.unit(b)
        require(units[0].side==state.cursor.active!=units[1].side and units[1].at==h
                and start.grid.adjacent(units[0].at,h) and b in state.segment.obligations,"DUAL_PAIR")
        quotes = tuple(q for q in state.quotes if q.unit in (a,b))
        require(type(quotes[0].cp) is int and quotes[0].cp>0 and quotes[1].cp is None and
                _opening_hash(start.cursor,start.segment,start.orders,start.traits,start.duties,
                              quotes[0].cp)==start.state_hash,"DUAL_QUOTES")
        part = replace(state,segment=board.Segment(units,obligations=(b,)),
                       assignments=assigned,quotes=quotes,probes=((h,"ASSAULT"),))
        packets.append((h,a,b,part))
    return tuple(packets)


def replay(dpack,start,raw,events):
    s = Session(dpack,start)
    require(type(raw) is dict and digest(raw)==s.tip and type(events) is list and len(events)==10,
            "DUAL_GENESIS")
    for row in events:
        require(type(row) is dict and not s.state.hold,"DUAL_TRACE")
        if not s.auto_advance():
            s.submit(row.get("id"),s.version,row.get("actor"),row.get("action"),row.get("args"))
        require(digest(s.events[-1])==digest(row),"DUAL_DIVERGENCE")
    require(s.state.hold=="CLOSE_HANDOFF","DUAL_TRUNCATED")
    return s.tip


def run(dpack,start,*,reverse=False):
    require(type(reverse) is bool,"DUAL_SCRIPT")
    s = Session(dpack,start)
    for _ in range(10):
        s.auto_advance()
        if s.state.hold:
            break
        actors,_ = s.window()
        seat = s.seat(actors[-1 if reverse else 0])
        action, = seat.candidates()
        seat.submit("d"+str(s.version),s.version,action["action"],action["args"])
    require(s.tip==replay(dpack,start,s.raw(),s.events),"DUAL_REPLAY")
    partition(start,s.state)
    return s


def audit(raw,events,second):
    """Reconstruct the closed fixture's commitments without the session or allocator.

    The host authenticates the full opening via replay. This additional check
    uses the independent B reading for prospective costs and the printed joint
    windows in order. No logged intermediate state is used as an input.
    """
    try:
        require(type(raw) is dict and raw["profile"]==PROFILE and
                type(events) is list and len(events)==10,"DUAL_EVIDENCE")
        state = deepcopy(raw["initial"])
        cursor = state["cursor"]
        active = cursor["active"]
        require(active in board.SIDES and cursor["node"]==G and cursor["cycle"]==2
                and cursor["version"]==7 and state["segment"]["obligations"]==["b","b2"],
                "DUAL_STAGE")
        other = "CW" if active=="AX" else "AX"
        prefix = (("III.G.4","RELEASE","ACK",active,"REPEAT"),
                  ("REPEAT","AGAIN","AGAIN",active,"III.G"),
                  ("III.G","NEXT","NEXT","ENGINE","III.G.1"),
                  ("III.G.1","DONE","DONE",active,"III.G.2"),
                  ("III.G.2","CHECK","","ENGINE","III.G.2"),
                  ("III.G.2","ACK","ACK","JOINT",G),
                  (G,"DECLARE","",active,G))
        expected = [dict(node=n,action=a,choice=c,actor=w,target=t,version=i,
                         args=["h2","h9"] if a=="DECLARE" else [])
                    for i,(n,a,c,w,t) in enumerate(prefix,1)]
        require(digest(expected)==digest(raw["prefix"]),"DUAL_HISTORY")
        origin = dict(id=raw["id"],seed=raw["seed"],
                      tiles=[dict(key=f"h{i}",q=i,r=0,land="clear",rain=False,mine="",west=False)
                             for i in range(13) if i!=6],
                      cursor=dict(gt=1,node="III.G.4",version=0,os=1,holder=active,
                                  first=active,active=active,cycle=1,organized=7,engaged=[]),
                      segment=state["segment"]|dict(obligations=[]))
        initial = digest([cursor,state["segment"],raw["orders"],raw["traits"],raw["duties"],
                          second["costs"]["attack"]])
        require(raw["id"]==raw["parent"] and digest(raw["origin"])==digest(origin)
                and raw["parent_state"]==initial and
                raw["parent_tip"]==digest([PROFILE,raw["graph_hash"],origin,expected,initial]),
                "DUAL_PARENT")
        units = {u["key"]:u for u in state["segment"]["units"]}
        require(len(units)==len(state["segment"]["units"])==4 and
                {k:(u["side"],u["at"]) for k,u in units.items()}==
                {"a":(active,"h1"),"a2":(active,"h8"),"b":(other,"h2"),"b2":(other,"h9")}
                and all(u["defense"]==12 and not u["motor"] and u["repeat"] for u in units.values()),
                "DUAL_COUNTERS")
        expected = [dict(side=active,kind="ASSAULT",units=[a],target=h)
                    for a,h in (("a","h2"),("a2","h9"))]
        require(raw["orders"]==expected and not any(state[k] for k in
                ("stance","barrage","assignments","probes","quotes","hold","waiting","index",
                 "pinned","spent","settled")),"DUAL_OPENING")
        plan = [("NEXT",G+".a"),("POSITION",""),("POSITION",G+".b"),("BARRAGE",""),
                ("BARRAGE","RESOLVE"),("RESOLVE",G+".c"),("PASS",G+".d"),
                ("ASSIGN",""),("ASSIGN",G+".e"),("NONE",G+".f")]
        submitted = set()
        tip = digest(raw)
        for (action,target),e in zip(plan,events,strict=True):
            before = digest(state)
            version,node = cursor["version"],cursor["node"]
            who,key,rows = e["actor"],e["id"],e["args"]
            require(token(key) and (who,key) not in submitted and type(rows) is list,"DUAL_COMMAND")
            submitted.add((who,key))
            choice = action
            if action in ("POSITION","BARRAGE","ASSIGN"):
                require(who in board.SIDES,"DUAL_OWNER")
                expected = []
                if action=="ASSIGN":
                    unit = "a" if who==active else "b"
                    expected = [[unit,"h2","CLOSE",12],[unit+"2","h9","CLOSE",12]]
                require(digest(sorted(rows))==digest(expected),"DUAL_ROWS")
                if not target:
                    state["waiting"] = [[who,expected]]
                    choice,target = "",node
                else:
                    first,prior = state["waiting"].pop()
                    require(first!=who,"DUAL_LOCK")
                    choice = "ACK"
                    if action=="ASSIGN":
                        state["assignments"] = sorted(prior+expected)
                        state["probes"] = [["h2","ASSAULT"],["h9","ASSAULT"]]
                        state["quotes"] = [dict(unit=k,cp=second["costs"]["attack"]
                                              if k in ("a","a2") else None) for k in sorted(units)]
            elif action=="PASS":
                require(who==other and not rows,"DUAL_PASS")
            else:
                require(who=="ENGINE" and key=="auto"+str(version) and not rows,"DUAL_AUTO")
                if action=="RESOLVE":
                    choice = "NEXT"
                elif action=="NONE":
                    state["hold"] = "CLOSE_HANDOFF"
            cursor.update(node=target,version=version+1)
            expected = dict(sample=raw["id"],id=key,actor=who,action=action,args=rows,
                            node=node,choice=choice,target=target,version=version+1,
                            rolls=[],charges=[],state=state,before=before,after=digest(state),prev=tip)
            tip = digest(expected)
            require(digest(expected|dict(hash=tip))==digest(e),"DUAL_TRANSITION")
        return tip
    except (KeyError,TypeError,AttributeError,IndexError,ArithmeticError) as exc:
        raise ValueError("DUAL_SCHEMA") from exc
