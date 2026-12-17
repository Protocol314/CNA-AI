"""P2-J. Settle irreversible combat charges, project survivors, then quote paths.

Distances in this fixture are fixed before loss allocation. Full travel or
unanimous refusal only. No extra loss can be used to open a path for itself.
"""
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction

import again_f
import allocate_i
import board
import chain_f
import clash
from custody import check,digest
import org_j
import points
import renew
import retreat_j


def allocation(p,units,b,side):
    steps = {k:b["distance"] for k,u in units.items() if u["at"]=="x"}
    return units,b["shares"],side,b["result"],b["differential"],steps,b["dice"],p.table


def route_args(p,start,b,after):
    return (start.grid,start.segment,after,"AX",tuple(b["origins"]),"x",b["distance"],
            ("E","N"),p.dp.movement)


def routes(p,start,b,after):
    return tuple(plan for plan in retreat_j.options(*route_args(p,start,b,after))
                 if all(len(path)==b["distance"] for _,path in plan))


def project(p,start,before,battle,claims):
    """Both postings are private and atomic. Inactive screens never take losses."""
    b,units = deepcopy(battle),deepcopy(before)
    rules = p.dp.movement
    penalties,losses = {},{}
    for side in board.SIDES:
        rows = claims[side]
        allocate_i.validate(*allocation(p,before,b,side),rows)
        committed = {k:n for k,n in b["shares"].items() if units[k]["side"]==side}
        dp = clash.dp(sum(n for _,n,_ in rows),sum(committed.values()),p.table)
        penalties.update({k:dp for k in committed})
        losses.update({k:(n,c) for k,n,c in rows})
    counters = []
    for k in b["shares"]:
        u = units[k]
        check((u["size"],u["stack"])==("battalion",1),"UNRESOLVED_COMPOSITION")
        counters.append(org_j.Counter(k,u["side"],u["at"],u["maximum"],u["toe"]))
    state = org_j.losses(org_j.setup(tuple(counters)),tuple((k,n) for k,(n,_) in losses.items()))
    removed,live = {},[]
    for old in start.segment.units:
        k = old.key
        if k not in b["shares"]:
            live.append(old)
            continue
        u = units[k]
        n,c = losses.get(k,(0,0))
        left = state.unit(k).toe
        check(0<=c<=n and left+n==u["maximum"],"CONSERVATION")
        acct = points.spend(old.account,Fraction(b["charges"][k]),rules,movement=False)
        acct = replace(acct,cohesion=acct.cohesion-penalties[k])
        u.update(toe=left,lost=n,captured=c,spent=str(acct.spent),cohesion=acct.cohesion)
        if not left:
            removed[k] = units.pop(k)
            continue
        if org_j.shell(state,k):
            u.update(size="company",stack=0)
        live.append(replace(old,account=acct,defense=left,stack=u["stack"],size=u["size"]))
    seg = replace(start.segment,units=tuple(live),obligations=())
    plans = routes(p,start,b,seg)
    check(plans,"UNRESOLVED_DISTANCE")
    initial = routes(p,start,b,start.segment)
    b.update(claims={side:list(map(list,rows)) for side,rows in claims.items()},penalty=penalties,
             capacity=dict(before=len(initial),after=len(plans),
                           prior=digest(initial),current=digest(plans)))
    return b,units,removed,seg,plans


def settle(p,start,projection,plan,cursor):
    b,units,removed,seg,plans = deepcopy(projection)
    check(plan in plans,"ILLEGAL_ROUTE")
    seg,moves = retreat_j.apply(*route_args(p,start,b,seg),plan)
    vacant = not any(u.at=="x" for u in seg.units)
    own = lambda side: sorted(k for k in b["shares"] if k in units and units[k]["side"]==side)
    actors,opponents = own("AX"),own("CW")
    pairs = tuple((a,d) for a in actors for d in opponents)
    for old in seg.units:
        k,acct = old.key,old.account
        if vacant and k in actors:
            acct = points.recover(acct,p.dp.movement,vacated=True)
        links = ()
        if b["result"]["engaged"] and k in b["shares"]:
            links = tuple(opponents if k in actors else actors)
        seg = seg.update(replace(old,account=acct,engaged=links))
        units[k].update(at=old.at,spent=str(acct.spent),cohesion=acct.cohesion,engaged=list(links))
    contacts = renew.contacts(start.grid,seg,"AX",p.dp.movement,pairs) if seg.units else ()
    b.update(plan=[[k,list(path)] for k,path in plan],movement=moves)
    edges,end = again_f._end(p.dp.graph,cursor,("ASSAULT","ACK","END"))
    closing = dict(segment=chain_f.plain(seg),cursor=end,units=units,removed=removed,
                   vacated=vacant,contacts=list(contacts))
    return b,edges,closing
