"""Causal DEV-LAND-SHORTFALL claims for committed, independent battalions."""
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction

import allocate_i
import board
import clash
from custody import check,digest
import org_j
import path_k
import points
from prepare_k import ALL


def _args(p,units,b,side,steps):
    return units,b["shares"],side,b["result"],b["differential"],steps,b["dice"],p.table


def _snapshot(p,start,before,b,claims):
    """Stage a private board. Neither snapshot may spend the other's account."""
    units = deepcopy(before)
    rules = p.dp.movement
    penalties,losses = {},{}
    for side in board.SIDES:
        rows = claims[side]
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
    return units,removed,seg,penalties


def arguments(p,start,b,base,seg):
    return (start.grid,start.segment,base,seg,"AX",tuple(b["origins"]),"x",
            b["distance"],("E","N"),p.dp.movement,b["steps"])


def project(p,start,units,battle,steps,claims):
    b = deepcopy(battle)
    distance = b["result"]["retreat"]
    check(len(set(steps.values()))>1 and 0<max(steps.values())<=distance,"MIXED_DEPTHS")
    for side in board.SIDES:
        allocate_i.validate(*_args(p,units,b,side,steps),claims[side])
    # §15.83: never round a fractional personal extra or levy an
    # individual's refusal against a different counter.
    extra,ordinary = {},{}
    lost = {k:n for k,n,_ in claims["CW"]}
    for k,n in steps.items():
        debt,rem = divmod((distance-n)*b["shares"][k]*p.table["refused_percent"],100)
        check(not rem,"UNRESOLVED_REFUSAL_ROUNDING")
        extra[k],ordinary[k] = debt,lost.get(k,0)-debt
        check(ordinary[k]>=0,"LOSS_MINIMUM")
    # The ordinary board is a feasibility witness, not a second result.
    # Capture flags are allocated only once, against the combined total.
    reference = claims|{"CW":tuple((k,n,0) for k,n in sorted(ordinary.items()) if n)}
    _,_,base,_ = _snapshot(p,start,units,b,reference)
    live,removed,seg,penalty = _snapshot(p,start,units,b,claims)
    b.update(steps=steps,distance=distance,ordinary=ordinary,extra=extra,penalty=penalty,
             claims={side:list(map(list,rows)) for side,rows in claims.items()})
    first,after,legal = path_k.compare(*arguments(p,start,b,base,seg))
    cap = dict(base=len(first),after=len(after),legal=len(legal),initial=digest(first),
               final=digest(after),allowed=digest(legal))
    b["capacity"] = cap
    return b,live,removed,seg,legal,base


def menu(p,start,units,b):
    keys = sorted(k for k,u in units.items() if u["at"]=="x")
    ax = allocate_i.options(*_args(p,units,b,"AX",dict.fromkeys(keys,b["result"]["retreat"])))
    # Every successful fixture has exactly one participant per attacking hex.
    check(len(ax)==1,"UNRESOLVED_ORIGIN_ALTERNATIVES")
    choices,held = [],[]
    for depths in ALL[start.parent].depths:
        steps = dict(zip(keys,depths,strict=True))
        try:
            options = allocate_i.options(*_args(p,units,b,"CW",steps))
        except ValueError as exc:
            if str(exc)!="UNRESOLVED_REFUSAL_ROUNDING":
                raise
            held.append(dict(steps=steps,reason=str(exc)))
            continue
        for claim in options:
            order = [[list(r) for r in steps.items()],list(map(list,claim))]
            try:
                proposal = project(p,start,units,b,steps,{"AX":ax[0],"CW":claim})
            except ValueError as exc:
                if str(exc)!="UNRESOLVED_EXTRA_TIMING":
                    raise
                held.append(dict(order=order,reason=str(exc)))
                continue
            result,_,_,_,legal,_ = proposal
            cap = result["capacity"]
            if not legal:
                reason = "UNRESOLVED_CAUSAL_CAPACITY" if cap["after"] else "NO_ROUTE"
                held.append(dict(order=order,reason=reason,capacity=cap))
            else:
                choices.append((order,proposal))
    return list(map(list,ax[0])),choices,held
