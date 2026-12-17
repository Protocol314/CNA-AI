"""Pure accounting for the single-origin, uniform line-counter profile."""
from dataclasses import replace
from fractions import Fraction

import board
from board import require
import clash
import costs
import points
import terrain


def close_shares(s,side):
    return {k:n for k,_,role,n in s["assignments"]
            if role=="CLOSE" and s["units"][k]["side"]==side}


def strength(s,side):
    # For the size check count participation in both roles, including points
    # that took part in the earlier exchange. No parent HQ in these examples.
    shares = close_shares(s,side)
    roster = s["units"]
    sizes = []
    for k in shares:
        u = roster[k]
        n = sum(v for key,_,r,v in s["assignments"] if key==k and r!="WITHHOLD")
        require(u["assault"]==u["defense"]==1 and u["size"] in ("battalion","brigade"),
                "UNRESOLVED_MIXED_RATING")
        shell = 2*n < u["maximum"]
        require(not (shell and u["size"]=="brigade"),"UNRESOLVED_BRIGADE_SHELL")
        sizes.append("company" if shell else u["size"])
    if not sizes:
        return 0,None
    return sum(shares.values()), max(sizes,key=("company","battalion","brigade").index)


def quotes(pack,start,s):
    """Preserve the §11.21 snapshot at the time of each action."""
    raw = start.raw
    early = start.before.unit
    facts = {costs.Fact("BARRAGE",early(k).at,early(t).at) for k,t,_ in raw["barrage"]}
    diff = s["differential"]
    for k,h,r,_ in raw["initial"]["assignments"]:
        u = start.segment.unit(k)
        if u.side=="AX" and r!="WITHHOLD":
            facts.add(costs.Fact("ASSAULT" if r=="CLOSE" else "ANTI",u.at,h,
                                 diff["final"] if r=="CLOSE" and diff else None))
    charges = costs.quote(start.segment,"AX",tuple(sorted(facts,key=lambda x:(x.kind,x.origin,x.target))),
                          pack.rates,before=start.before)
    due = {c.unit:c.cp for c in charges}
    if diff is None:
        # No defending allocations: §15.29 has no adjusted column to give
        # a §11.27 reduction. Occupants still pay for a non-probe assault.
        for k,u in s["units"].items():
            if u["at"]==raw["target"] and u["side"]=="CW":
                due[k] = pack.rates["defend"]
    return due


def owed(s,side,table):
    r = s["result"]
    pool = sum(close_shares(s,side).values())
    if side=="AX":
        loss = (pool*r["loss_a"]+99)//100
    else:
        extra = (r["retreat"]-s["steps"])*table["refused_percent"]
        diff = s["differential"]
        overrun = diff is not None and diff["column"]>=table["overrun_start"]
        loss = (pool*(r["loss_d"]+extra)+(99 if overrun else 0))//100
    require(loss<=pool,"UNRESOLVED_LOSS_CEILING")
    prisoners = clash.captured(loss,s["capture_dice"][side],table) if side in s["capture_dice"] else 0
    return loss,prisoners


def validate(s,side,rows,table):
    eligible = close_shares(s,side)
    seen = set()
    for k,n,c in rows:
        require(k in eligible and k not in seen and type(n) is type(c) is int and
                0<=c<=n<=eligible[k] and n>0,"INELIGIBLE_CLAIM")
        seen.add(k)
    require((sum(x[1] for x in rows),sum(x[2] for x in rows))==owed(s,side,table),"LOSS_AMOUNT")


def _withdraw(start,seg,keys,steps,rules):
    # A single fully known corridor towards the synthetic supply end h6.
    # This forced move does not consume the voluntary limit or REACT window.
    grid = start.grid
    entries = []
    for i in range(steps):
        dest = f"h{i+3}"
        require(not any(u.side=="AX" and u.at==dest for u in seg.units)
                and not board.zone(grid,seg,"CW",dest,rules),"UNRESOLVED_EXIT")
        for k in keys:
            u = seg.unit(k)
            edge = grid.edge(u.at,dest)
            require(not u.motor and not edge.obstacle and grid.tiles[dest].land=="clear"
                    and not (grid.tiles[dest].mine or grid.tiles[dest].rain),"UNRESOLVED_CORRIDOR")
            price,_ = terrain.quote(u,grid.tiles[u.at],grid.tiles[dest],edge,"",rules)
            nxt = replace(u,at=dest,account=points.spend(u.account,price,rules))
            seg = seg.update(nxt)
            entries.append(board.charge(u,nxt,""))
        for k in keys:
            board.stack(grid,seg,seg.unit(k),rules)
    return seg,entries


def settle(pack,start,s):
    """Work only on the caller's unpublished copy. Both sides post together."""
    require(not s["settled"] and not s["hold"] and s["result"] is not None
            and all(type(n) is int for n in s["quotes"].values()),"INCOMPLETE")
    seg = start.segment
    roster = s["units"]
    target = start.raw["target"]
    defenders = sorted(k for k,u in roster.items() if u["at"]==target)
    penalty = {}
    for side in board.SIDES:
        rows = s["pending"].get(side,[])
        validate(s,side,rows,pack.close)
        committed = close_shares(s,side)
        if committed:
            dp = clash.dp(sum(n for _,n,_ in rows),sum(committed.values()),pack.close)
            penalty.update({k:dp for k in committed})
        for k,n,c in rows:
            roster[k].update(lost=n,captured=c,toe=roster[k]["toe"]-n)
    if s["differential"] is None:
        penalty.update({k:pack.close["no_defense_dp"] for k in defenders})
    for key,n in s["quotes"].items():
        unit = seg.unit(key)
        paid = points.spend(unit.account,Fraction(n),pack.movement,movement=False)
        seg = seg.update(replace(unit,account=replace(paid,cohesion=paid.cohesion-penalty.get(key,0))))
    seg,charges = _withdraw(start,seg,defenders,s["steps"],pack.movement)
    for key,u in roster.items():
        unit = seg.unit(key)
        account = unit.account
        if key in close_shares(s,u["side"]) and u["toe"]:
            if s["result"]["engaged"]:
                enemy = "CW" if u["side"]=="AX" else "AX"
                u["engaged"] = sorted(k for k in close_shares(s,enemy) if roster[k]["toe"])
            if u["side"]=="AX" and not any(v.at==target for v in seg.units):
                account = points.recover(account,pack.movement,vacated=True)
        u.update(at=unit.at,cohesion=account.cohesion,spent=str(account.spent))
        require(0<=u["captured"]<=u["lost"] and u["toe"]>=0 and u["toe"]+u["lost"]+u["armor"]==
                start.raw["initial"]["units"][key]["toe"],"CONSERVATION")
    s.update(hold="SEGMENT_COMPLETE",settled=True,pinned=[],obligations=[],pending={},phase="END")
    return charges
