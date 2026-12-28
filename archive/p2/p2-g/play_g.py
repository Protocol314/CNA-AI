"""Development host for repeat declarations, released counters and two isolated targets.

Only immutable inputs and host-derived facts enter the child P2-D session.
Account and marker changes are projected back together after every result.
"""
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction

import again_f
import allocation
import board
import chain_f
from chain_f import cursor,plain
from custody import check,digest
import gateway
import multi_g
import phase
import points
import pursuit
import renew
import reserve_g
import source_g

NAMES = ("engaged","series","first","late","dual")
IDLE = (("ENGINE","NEXT","NEXT"),("JOINT","ACK","ACK"),("JOINT","ACK","ACK"),
        ("ENGINE","NEXT","NEXT"),("CW","PASS","PASS"),("JOINT","ACK","ACK"),
        ("JOINT","NONE","NONE"),("AX","NONE","NONE"))


def _base(c,seg):
    toe = {u.key:u.defense for u in seg.units}
    return dict(cursor=plain(c),segment=plain(seg),toe=toe,
                casualties={k:dict(lost=0,captured=0,armor=0) for k in toe},attacks=[],
                contacts=[],hold="",stocks=[],markers=[],armor_markers=[],wear_index=0)


def start(ctx,name):
    p = ctx.pack
    check(type(name) is str and name in NAMES,"UNKNOWN_FIXTURE")
    if name in ("engaged","series"):
        origin = p.starts["engaged"]
        s = origin.raw["initial"]
        opening = {k:deepcopy(s[k]) for k in ("cursor","segment","toe","casualties","contacts",
                    "stocks","markers","armor_markers","wear_index","hold")}
        opening["attacks"] = []
        return origin.grid,opening,origin.raw["seed"],digest(origin.raw)
    if name=="dual":
        fixture = multi_g.fixture(p.dpack)
        c = replace(fixture.cursor,version=0,node="III.G.4",cycle=1)
        opening = _base(c,replace(fixture.segment,obligations=()))
        return fixture.grid,opening,fixture.seed,digest(opening)
    grid = board.Board(tuple(board.Tile(f"h{i}",i,0) for i in range(8)),())
    seg = board.Segment((board.Unit("a","AX","h0",points.Account(24),defense=12),
                         board.Unit("b","CW","h4",points.Account(18),defense=12,size="brigade",stack=2)))
    c = phase.Cursor(1,node="III.F",os=1,holder="AX",first="AX",active="AX",cycle=1,organized=7)
    opening = _base(c,board.ready(grid,seg,p.movement))
    return grid,opening,21 if name=="first" else 22,digest(opening)


def _prefix(p,grid,opening,name):
    """Walk every printed window, including all windows of a no-attack loop."""
    log = []
    rules = p.movement
    c = cursor(opening["cursor"])
    seg = gateway.segment(opening["segment"])

    def advance(actor,action,choice,args=()):
        nonlocal c
        node = c.node
        owners,edges = p.graph.options(c)
        if choice:
            check(choice in edges and (actor in owners or actor=="JOINT" and owners==board.SIDES),"OWNER")
            e = edges[choice]
            c = replace(phase.EFFECTS[e.effect](c),node=e.target)
        c = replace(c,version=c.version+1)
        log.append(dict(node=node,actor=actor,action=action,args=list(args),choice=choice,
                        version=c.version,target=c.node))

    def finish_move():
        nonlocal seg
        seg = pursuit.finish(grid,seg,"AX",rules)
        advance("AX","DONE","DONE")
        check(not any(u.motor or u.breakdown for u in seg.units),"UNRESOLVED_WEAR")
        advance("ENGINE","CHECK","")
        advance("JOINT","ACK","ACK")

    def release(keys):
        nonlocal seg
        check(c.node=="III.G.4","RELEASE_WINDOW")
        seg = reserve_g.release(grid,seg,"AX",c.cycle,keys,rules)
        advance("AX","RELEASE","ACK",keys)
        advance("AX","AGAIN","AGAIN")

    reserved = name in ("first","late")
    if reserved:
        check(c.node=="III.F","DESIGNATION_WINDOW")
        seg = reserve_g.designate(grid,seg,"AX",("a",),rules)
        advance("AX","DESIGNATE","ACK",("a",))
        last = 1 if name=="first" else 2
        for i in range(1,last+1):
            advance("ENGINE","NEXT","NEXT")
            finish_move()
            check(not seg.obligations and not grid.adjacent(seg.unit("a").at,seg.unit("b").at),
                  "EMPTY_COMBAT")
            advance("AX","DECLARE","")
            for event in IDLE:
                advance(*event)
            release(("a",) if i==last else ())
    else:
        release(())
    advance("ENGINE","NEXT","NEXT")
    if reserved:
        for h in ("h1","h2","h3"):
            seg,_ = reserve_g.move(grid,seg,"AX","a",h,rules)
            check(not seg.pending,"UNRESOLVED_REACTION")
            advance("AX","MOVE","",("a",h))
    finish_move()
    target = seg.unit("b").at
    # Eligibility is checked against the released marker before a plain
    # pair is passed to D's allocation code. No additional CP debit here.
    if reserved:
        seg = seg.update(reserve_g.authorize(seg.unit("a"),"ASSAULT",Fraction(p.dpack.rates["attack"]),
                                             tuple(opening["attacks"]),rules))
    normal = seg.update(replace(seg.unit("a"),reserve=""))
    orders = renew.declare(grid,normal,"AX",rules,(target,),eligible=("a",))
    check(len(orders)==1 and orders[0].units==("a",),"SINGLE")
    advance("AX","DECLARE","",(target,))
    return log,dict(cursor=plain(c),segment=plain(seg)),orders


def _assignment(p,grid,name,seed,opening,prefix,declaration,orders,reverse):
    stripped = gateway.segment(declaration["segment"])
    stripped = replace(stripped,units=tuple(replace(u,reserve="",engaged=()) for u in stripped.units))
    s = dict(cursor=declaration["cursor"],segment=plain(stripped),orders=[plain(o) for o in orders],
             toe=opening["toe"])
    raw = dict(id=name,seed=seed,guns=[],cards=[plain(allocation.Trait(k,v)) for k,v in s["toe"].items()])
    tip = digest([opening,prefix,declaration])
    return again_f._assignment(p,chain_f.Start(grid,raw),s,tip,reverse)


def _resolve(p,grid,name,seed,declared,packet,refuse):
    """Two isolated lines can be relabelled for the established single-target calculator."""
    target,ax,cw,state = packet
    keys = {"a":ax,"b":cw}
    check(all(u.kind=="line" and not u.motor for u in state.segment.units)
          and all(u.defense>0 for u in state.segment.units),"PAIR")
    roster = tuple(replace(state.segment.unit(k),key=alias) for alias,k in keys.items())
    shares = tuple((u.key,target,"CLOSE",u.defense) for u in roster)
    check(sorted(state.assignments)==sorted((keys[k],h,r,n) for k,h,r,n in shares),"SHARES")
    child = replace(state,segment=board.Segment(roster,obligations=("b",)),assignments=shares)
    facts = dict(orders=[dict(target=target)],cursor=declared["cursor"],
                 toe={u.key:u.defense for u in roster})
    # The stream key belongs to the target and cycle, not its position in a list.
    scenario = "engaged" if name=="series" else name
    raw = dict(id="G-"+scenario+"-"+target,seed=seed,maximum={"a":12,"b":12})
    result = again_f._battle(p,chain_f.Start(grid,raw),facts,child,refuse=refuse)
    return dict(target=target,keys=keys,result=result)


def _post(p,grid,opening,declared,results,c):
    seg = gateway.segment(declared["segment"])
    former = seg
    out = deepcopy(opening)
    participants = []
    touched = set()
    for entry in results:
        ids,r = entry["keys"],entry["result"]
        participants.append((ids["a"],ids["b"]))
        for alias,v in r["units"].items():
            key = ids[alias]
            check(key not in touched,"DOUBLE_POST")
            touched.add(key)
            u = seg.unit(key)
            links = tuple(ids[k] for k in v["engaged"])
            if not r["steps"] and u.engaged:
                links = u.engaged
            account = replace(u.account,spent=Fraction(v["spent"]),cohesion=v["cohesion"])
            seg = seg.update(replace(u,at=v["at"],engaged=links,defense=v["toe"],account=account))
            out["toe"][key] = v["toe"]
            for field in ("lost","captured"):
                out["casualties"][key][field] += v[field]
            loss = out["casualties"][key]
            check(loss["captured"]<=loss["lost"] and v["toe"]+loss["lost"]+loss["armor"]==12,
                  "CONSERVATION")
    check(touched==out["toe"].keys(),"INCOMPLETE")
    seg = replace(seg,obligations=())
    seg = pursuit.prepare(grid,former,seg,"AX",p.movement)
    out.update(segment=plain(seg),cursor=c,
               contacts=list(renew.contacts(grid,seg,"AX",p.movement,tuple(participants))))
    if seg.unit("a").reserve:
        out["attacks"].append("ASSAULT")
    return out


def run(ctx,name,*,reverse=False,swap=False,refuse=None,rounds=None):
    """Trusted scripted clients. Seat choice validation occurs in each child window."""
    p = ctx.pack
    grid,opening,seed,origin = start(ctx,name)
    if rounds is None:
        rounds = 3 if name=="series" else 1
    if refuse is None:
        refuse = False
    check(type(reverse) is type(swap) is type(refuse) is bool and (not swap or name=="dual")
          and type(rounds) is int and 1<=rounds<=3 and
          (rounds==1 or name=="series"),"OPTIONS")
    head = digest([source_g.PARENT,name,seed,origin,opening])
    cycles = []
    for index in range(rounds):
        if index:
            check(not opening["segment"]["advance"] and
                  all(u["engaged"] for u in opening["segment"]["units"]),"UNRESOLVED_NEXT_PAIR")
        if name=="dual":
            base = multi_g.fixture(p.dpack)
            session = multi_g.run(p.dpack,base,reverse=reverse)
            data = session.raw()
            prefix = data["prefix"]
            declared = dict(segment=plain(base.segment),cursor=plain(base.cursor))
            packets = multi_g.partition(base,session.state,order=("h9","h2") if swap else None)
            check(multi_g.replay(p.dpack,base,data,session.events)==session.tip,"JOINT_REPLAY")
        else:
            prefix,declared,orders = _prefix(p,grid,opening,name)
            session = _assignment(p,grid,name,seed,opening,prefix,declared,orders,reverse)
            data = session.raw()
            packets = ((orders[0].target,"a","b",session.state),)
        results = [_resolve(p,grid,name,seed,declared,packet,refuse) for packet in packets]
        c = session.state.cursor
        owners,edges = p.graph.options(c)
        check(c.node=="III.G.3.f" and owners==("AX",) and "ASSAULT" in edges,"ASSAULT_EDGE")
        e = edges["ASSAULT"]
        c = replace(phase.EFFECTS[e.effect](c),node=e.target,version=c.version+1)
        after = _post(p,grid,opening,declared,results,plain(c))
        item = dict(previous=head,opening=opening,prefix=prefix,declared=declared,raw=data,
                    assignment=session.events,assignment_tip=session.tip,results=results,after=after)
        head = digest(item)
        cycles.append(item|dict(hash=head))
        opening = after
    check(not reserve_g.options(grid,gateway.segment(opening["segment"]),"AX",
                                opening["cursor"]["cycle"],p.movement),"PENDING_RELEASE")
    tail,c = again_f._end(p.graph,c,("ACK","END"))
    closing = deepcopy(opening)
    closing.update(cursor=c,hold="PHASE_END")
    closing["segment"]["advance"] = []
    item = dict(id=name,origin=origin,seed=seed,refuse=refuse,cycles=cycles,tail=tail,closing=closing)
    return item|dict(hash=digest(item))
