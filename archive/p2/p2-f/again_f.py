"""One more printed combat segment for the fixed pair of development scripts.

The host reopens P2-D with a fresh single target, current counts and an
independent stream. P2-E's pure calculators serve shifted origins, nonzero
cohesion and post-combat positions. No client supplies state or dice.
"""
from dataclasses import asdict,replace
from copy import deepcopy
from fractions import Fraction

import allocation
import board
from board import require
import bridge
import chain_f
import clash
import combat
import costs
from custody import digest
import cycle_f
import damage
import duty
import gateway
import outcome
import phase
import points
import renew
import terrain


def adjust(table,level,pair):
    require(str(level) in table and type(level) is int and type(pair) is tuple and len(pair)==2
            and all(type(n) is int and 1<=n<=6 for n in pair),"UNRESOLVED_MORALE_ROW")
    code = 10*pair[0]+pair[1]
    value = next((v for cap,v in table[str(level)] if code<=cap),None)
    require(type(value) is int,"UNRESOLVED_MORALE_GAP")
    return value


def _assignment(pack,start,s,tip,reverse):
    """Invoke the original P2-D joint windows again. Never reuse an old order."""
    raw = start.raw
    name = raw["id"]
    order, = s["orders"]
    h = order["target"]
    seg = gateway.segment(s["segment"])
    require(not any(u.engaged for u in seg.units) and order["units"]==["a"] and
            not any(start.grid.adjacent(seg.unit(k).at,h) for k in raw["guns"]) and
            all(u.at==h for u in seg.units if u.side=="CW"),"UNRESOLVED_SECOND_SCOPE")
    cards = tuple(allocation.Trait(**(t|dict(toe=s["toe"][t["key"]]))) for t in raw["cards"])
    declaration = duty.Declaration("AX",h,"ASSAULT",("a",))
    context = bridge.Start(name,tip,digest(s),raw["seed"],start.grid,
                           chain_f.cursor(s["cursor"]),seg,cards,(declaration,),())
    dp = replace(pack.dpack,starts={name:context})
    session = combat.Session(dp,name,name)
    for _ in range(12):
        session.auto_advance()
        if session.state.hold:
            break
        actors,actions = session.window()
        who = actors[-1 if reverse else 0]
        seat = session.seat(who)
        action = actions[0]
        view = seat.observe()
        args = []
        if action=="POSITION":
            args = [[k,"BACK"] for k,u in view["own"].items() if u["card"]["kind"]=="gun"
                    and any(start.grid.adjacent(u["at"],x) for x in view["targets"].values())]
        elif action=="ASSIGN":
            for k,u in view["own"].items():
                args.append([k,"","WITHHOLD",u["card"]["toe"]] if u["card"]["kind"]=="gun"
                            else [k,h,"CLOSE",u["card"]["toe"]])
        seat.submit("d"+str(view["version"]),view["version"],action,args)
    require(session.state.hold=="CLOSE_HANDOFF" and session.state.probes==((h,"ASSAULT"),)
            and not session.state.spent and not session.state.barrage,"ASSIGNMENT")
    require(combat.replay(dp,session.raw(),session.events)==session.tip,"SECOND_D_REPLAY")
    return session


def _battle(pack,start,s,assigned,*,refuse=False,last=False):
    raw,grid = start.raw,start.grid
    rules,table = pack.movement,pack.epack.close
    seg = assigned.segment
    target = s["orders"][0]["target"]
    active = seg.unit("a")
    defenders = [u for u in seg.units if u.side=="CW"]
    require(active.at!=target and grid.adjacent(active.at,target) and
            all(u.at==target and not u.motor for u in defenders) and
            all(u.key=="a" or u.at!=active.at for u in seg.units),"SECOND_ROSTER")
    cohort = {"AX":[active],"CW":defenders}
    members = {u.key:dict(side=u.side,assault=1,defense=1,size=u.size,maximum=raw["maximum"][u.key])
               for u in seg.units}
    work = dict(units=members,assignments=assigned.assignments,capture_dice={})
    seed = int(digest(["P2-F/close",raw["id"],raw["seed"],s["cursor"]["cycle"]])[:15],16)
    rolls = []
    index = 0

    def roll(tag,n=2):
        nonlocal index
        offset = index
        index,faces,values = outcome.draw(seed,index,n)
        rolls.append(dict(index=offset,label=tag,faces=faces,raw=values))
        return tuple(faces)

    # Debit the new combat before looking up morale. A defender whose
    # discount would change its morale needs a different adjudication.
    rates = pack.dpack.rates
    value = {}
    for side,group in cohort.items():
        cost = rates["attack" if side=="AX" else "defend"]
        levels = set()
        for u in group:
            account = points.spend(u.account,Fraction(cost),rules,movement=False)
            require(side=="AX" or account.cohesion==u.account.cohesion,"UNRESOLVED_REFUND")
            levels.add(account.cohesion)
        require(len(levels)==1,"UNRESOLVED_GROUP_MORALE")
        mod = adjust(pack.morale,levels.pop(),roll("MORALE_"+side))
        value[side] = min(pack.epack.second["max_morale"],max(pack.epack.second["min_morale"],mod))
    a,x = damage.strength(work,"AX")
    d,y = damage.strength(work,"CW")
    diff = clash.calculate(a,d,x,y,table,morale=value["AX"]-value["CW"])
    result = clash.resolve(diff,roll("CLOSE_AX"),roll("CLOSE_CW"),table,corrected=True)
    for side,flag in (("AX",result.capt_a),("CW",result.capt_d)):
        if flag:
            work["capture_dice"][side] = roll("CAPTURE_"+side,1)[0]
    # Scripted defender chooses the longest available eastward retreat or
    # declines it. An unavailable continuation never teleports off the grid.
    exit_q = grid.tiles[target].q
    steps = 0 if refuse else min(result.retreat,max(t.q for t in grid.tiles.values())-exit_q)
    work.update(result=asdict(result),differential=asdict(diff),steps=steps)
    losses,dp = [],{}
    for side,group in cohort.items():
        owed,taken = damage.owed(work,side,table)
        penalty = clash.dp(owed,sum(s["toe"][u.key] for u in group),table)
        claims = []
        for k in sorted((u.key for u in group),reverse=last):
            dp[k] = penalty
            n = min(owed,s["toe"][k])
            if n:
                claims.append([k,n,min(n,taken)])
                taken -= min(n,taken)
                owed -= n
        damage.validate(work,side,claims,table)
        losses.extend(claims)
    facts = (costs.Fact("ASSAULT",active.at,target,diff.final),)
    quotes = {q.unit:q.cp for q in costs.quote(seg,"AX",facts,rates)}
    seg = costs.settle(seg,"AX",facts,rates,rules)
    for k,penalty in dp.items():
        u = seg.unit(k)
        seg = seg.update(replace(u,account=replace(u.account,cohesion=u.account.cohesion-penalty)))
    for i in range(steps):
        dest = "h"+str(exit_q+i+1)
        require(not board.zone(grid,seg,"CW",dest,rules) and not any(
                u.at==dest and u.side=="AX" for u in seg.units),"UNRESOLVED_EXIT")
        for old in defenders:
            u = seg.unit(old.key)
            cost,_ = terrain.quote(u,grid.tiles[u.at],grid.tiles[dest],grid.edge(u.at,dest),"",rules)
            seg = seg.update(replace(u,at=dest,account=points.spend(u.account,cost,rules)))
        for old in defenders:
            board.stack(grid,seg,seg.unit(old.key),rules)
    claims = {k:(n,c) for k,n,c in losses}
    units = {}
    for u in seg.units:
        k = u.key
        account = u.account
        if steps and k=="a":
            account = points.recover(account,rules,vacated=True)
        n,c = claims.get(k,(0,0))
        toe = s["toe"][k]-n
        require(toe>0 and 0<=c<=n,"UNRESOLVED_ELIMINATION")
        engaged = []
        if result.engaged and k in dp:
            engaged = sorted(v.key for v in cohort[phase.OPPOSITE[u.side]])
        units[k] = dict(at=u.at,toe=toe,lost=n,captured=c,cohesion=account.cohesion,
                        spent=str(account.spent),engaged=engaged)
    return dict(rolls=rolls,differential=asdict(diff),result=asdict(result),steps=steps,
                losses=sorted(losses),quotes=quotes,units=units)


def _end(graph,c,actions):
    out = []
    for choice in actions:
        owners,options = graph.options(c)
        require(choice in options,"END_CHOICE")
        edge = options[choice]
        row = dict(node=c.node,choice=choice,target=edge.target,actors=list(owners),
                   version=c.version+1)
        c = replace(phase.EFFECTS[edge.effect](c),node=edge.target,version=c.version+1)
        out.append(row)
    require(c.node=="III.H","PHASE_END")
    return out,chain_f.plain(c)


def _closing(pack,start,s,cursor,outcome_record):
    """Project the settled result back onto the same board and equipment accounts."""
    end = deepcopy(s)
    seg = gateway.segment(s["segment"])
    if outcome_record:
        participants = []
        for key,row in outcome_record["units"].items():
            old = seg.unit(key)
            account = replace(old.account,spent=Fraction(row["spent"]),cohesion=row["cohesion"])
            defense = old.defense if key in start.raw["guns"] else row["toe"]
            seg = seg.update(replace(old,account=account,at=row["at"],defense=defense,
                                     engaged=tuple(row["engaged"])))
            end["toe"][key] = row["toe"]
            end["casualties"][key]["lost"] += row["lost"]
            end["casualties"][key]["captured"] += row["captured"]
            if old.side=="CW":
                participants.append(("a",key))
        for stock in end["stocks"]:
            stock["ready"] = end["toe"][stock["key"]]
        end["contacts"] = list(renew.contacts(start.grid,seg,"AX",pack.movement,tuple(participants)))
    elif s["hold"]=="NO_ASSAULT":
        # Stationary pairs keep contact. Moving a unit does not carry its
        # previous contact marker onto a new adjacent opponent.
        pairs = () if s["steps"] else tuple(map(tuple,start.raw["participants"]))
        end["contacts"] = list(renew.contacts(start.grid,seg,"AX",pack.movement,pairs))
    end.update(segment=chain_f.plain(replace(seg,obligations=(),advance=())),cursor=cursor,
               orders=[],checked=False,hold="PHASE_END")
    board.ready(start.grid,seg,pack.movement)
    return end


def finish(pack,session,*,reverse=False,refuse=False,last=False):
    """Trusted review runner. A second assignment is a new child of the declaration."""
    raw,s,tip = session.raw(),session.state,session.tip
    require(cycle_f.replay(pack,raw,session.events)==tip,"DECLARATION")
    start = pack.starts[raw["id"]]
    c = chain_f.cursor(s["cursor"])
    item = dict(id=raw["id"],parent=tip,assignment=[],assignment_hash="",outcome=None)
    if s["hold"]=="RENEWAL_HANDOFF":
        assignment = _assignment(pack,start,s,tip,reverse)
        item.update(assignment=assignment.events,assignment_hash=digest(assignment.raw()),
                    outcome=_battle(pack,start,s,assignment.state,refuse=refuse,last=last))
        c = assignment.state.cursor
        actions = ("ASSAULT","ACK","END")
    elif s["hold"]=="NO_ASSAULT":
        # Both fixture seats decline all optional combat. This cannot waive
        # a target duty or silently dispose of a gun-position decision.
        seg = gateway.segment(s["segment"])
        require(not s["orders"] and not seg.obligations and not any(
                start.grid.adjacent(seg.unit(k).at,v.at) for k in raw["guns"] for v in seg.units
                if v.side=="CW"),"UNRESOLVED_OPTIONAL_COMBAT")
        actions = ("NEXT","ACK","ACK","NEXT","PASS","ACK","NONE","NONE","ACK","END")
    else:
        require(s["hold"]=="PHASE_END","NOT_FINISHED")
        actions = ()
    tail,cursor = _end(pack.graph,c,actions)
    item.update(tail=tail,closing=_closing(pack,start,s,cursor,item["outcome"]))
    return item|dict(hash=digest(item))
