"""Owner allocations, Land §§15.21–25 and 15.82–87, private line fixture.

The host verifies geometry, role eligibility, paths, rolls and the printed
chart before calling. Inputs are pre-retreat records. Only one defended
hex x is supported. No counter, command, cost or RNG state is mutated.
"""
from collections import Counter

from board import SIDES, require, token
import clash


# Guard rails on the local enumeration, independent of game rules.
_MAX_COUNTERS = 16
_MAX_OPTIONS = 8192
_MAX_VISITS = 100000


def _inputs(units,shares,side,result,diff,steps,dice,table):
    require(type(side) is str and side in SIDES and
            all(type(v) is dict for v in (units,shares,result,diff,steps,dice,table)),
            "LOSS_SCOPE")
    require(shares.keys()<=units.keys() and all(type(n) is int and n>0 for n in shares.values()),
            "LOSS_SHARES")
    defenders = set()
    totals = Counter()
    for k,u in units.items():
        require(token(k) and type(u) is dict and u.get("side") in SIDES and token(u.get("at")),
                "LOSS_UNIT")
        if u["at"]=="x":
            require(u["side"]=="CW","LOSS_TARGET")
            defenders.add(k)
        if k not in shares and k not in defenders:
            continue
        require((u["side"]=="CW")==(u["at"]=="x") and type(u.get("toe")) is int
                and type(u.get("maximum")) is int and 0<u["toe"]<=u["maximum"]
                and shares.get(k,0)<=u["toe"],"LOSS_PARTICIPATION")
        require(u.get("kind","line")=="line" and all(type(u.get(r)) is int and u[r]==1
                for r in ("assault","defense")) and not any(u.get(flag) for flag in
                ("pinned","retreated","attached","parent","assigned")),
                "UNRESOLVED_LOSS_PROFILE")
        totals[u["side"]] += shares.get(k,0)
    for team,suffix in (("AX","a"),("CW","d")):
        raw = diff.get("raw_"+suffix)
        rate = result.get("loss_"+suffix)
        require(type(raw) is int and raw==totals[team]>0,"LOSS_WEIGHT")
        require(type(rate) is int and 0<=rate<=100 and type(result.get("capt_"+suffix)) is bool,
                "LOSS_RATE")
    distance = result.get("retreat")
    require(type(distance) is int and 0<=distance<=3 and steps.keys()==defenders and
            all(type(n) is int and 0<=n<=distance for n in steps.values()),"LOSS_STEPS")
    column = diff.get("column")
    first = table.get("overrun_start")
    refusal = table.get("refused_percent")
    require(type(table.get("columns")) is list and type(column) is int and type(first) is int
            and 0<=column<len(table["columns"]) and 0<first<=len(table["columns"])
            and type(refusal) is int and 0<=refusal<=100,"LOSS_TABLE")
    # §15.83b changes the defender pool in an overrun. Do not use the
    # ordinary §15.83d allocation on any uncommitted defending points.
    if column>=first:
        require(all(shares.get(k)==units[k]["toe"] for k in defenders),
                "UNRESOLVED_OVERRUN_SCOPE")
    flags = {team for team,s in (("AX","a"),("CW","d")) if result["capt_"+s]}
    require(type(table.get("prisoners")) is list and dice.keys()==flags and
            all(type(n) is int and 1<=n<=len(table["prisoners"]) for n in dice.values()),
            "CAPTURE_ROLL")
    return tuple(sorted(defenders))


def _attack(units,shares,loss,weight):
    # §15.83e constrains the total lost in each origin before owner choice.
    limits = {}
    origins = Counter()
    for k,n in shares.items():
        if units[k]["side"]=="AX":
            at = units[k]["at"]
            limits[k] = at,0,n
            origins[at] += n
    due = {}
    for at,n in origins.items():
        count,remainder = divmod(loss*n,weight)
        require(not remainder,"UNRESOLVED_ORIGIN_ROUNDING")
        due[at] = count
    return limits,due


def _defense(units,shares,defenders,result,diff,steps,table):
    weight = diff["raw_d"]
    bias = 99 if diff["column"]>=table["overrun_start"] else 0
    refusal = {k:(result["retreat"]-steps[k])*table["refused_percent"] for k in defenders}
    if any(steps[k]<result["retreat"] for k in defenders):
        # §§15.82 and 15.83b/d do not resolve the weight of a held counter
        # that fails to travel. Leave any such combination to review.
        require(all(shares.get(k)==units[k]["toe"] for k in defenders),
                "UNRESOLVED_REFUSAL_SCOPE")
    extras = {}
    rate = result["loss_d"]
    if len(set(steps.values()))==1:
        # Same distance: combine the ordinary and incremental percentages,
        # then round just once over the committed pool.
        rate += next(iter(refusal.values()))
    else:
        # Development profile: no individual's incremental loss may migrate
        # to a counter which completed a different number of steps.
        for k,extra in refusal.items():
            extras[k],rem = divmod(shares[k]*extra,100)
            require(not rem,"UNRESOLVED_REFUSAL_ROUNDING")
            require(extras[k]<=shares[k],"UNRESOLVED_LOSS_CEILING")
    total = (weight*rate+bias)//100+sum(extras.values())
    require(total<=weight,"UNRESOLVED_LOSS_CEILING")
    # §15.83d. Ordinary, unpinned, non-retreated defenders in x can absorb
    # losses even when they added no strength to the engagement.
    limits = {k:("x",extras.get(k,0),shares.get(k,units[k]["toe"])) for k in defenders}
    return limits,{"x":total}


def _plan(units,shares,side,result,differential,steps,dice,table):
    defenders = _inputs(units,shares,side,result,differential,steps,dice,table)
    if side=="AX":
        weight = differential["raw_a"]
        loss = (weight*result["loss_a"]+99)//100
        limits,due = _attack(units,shares,loss,weight)
    else:
        limits,due = _defense(units,shares,defenders,result,differential,steps,table)
    require(len(limits)<=_MAX_COUNTERS,"UNRESOLVED_ALLOCATION_LIMIT")
    captured = clash.captured(sum(due.values()),dice[side],table) if side in dice else 0
    return limits,due,captured


def options(units,shares,side,result,differential,steps,dice,table):
    """All bounded owner choices. Each is a tuple of positive-loss rows."""
    limits,due,captured = _plan(units,shares,side,result,differential,steps,dice,table)
    keys = sorted(limits)
    # For each counter, reserve exactly the remaining feasible interval for
    # later counters of that same origin. This skips impossible partial plans.
    suffix,remaining = {},{}
    for key in reversed(keys):
        origin,minimum,maximum = limits[key]
        low,high = suffix[key] = remaining.get(origin,(0,0))
        remaining[origin] = low+minimum,high+maximum
    choices = []
    visits = 0

    def visit(i,loss,left,rows):
        nonlocal visits
        visits += 1
        require(visits<=_MAX_VISITS and len(choices)<_MAX_OPTIONS,"UNRESOLVED_ALLOCATION_LIMIT")
        if i==len(keys):
            require(loss==left==0,"ALLOCATION_BALANCE")
            choices.append(rows)
            return
        key = keys[i]
        origin,minimum,maximum = limits[key]
        low,high = suffix[key]
        quota = due[origin]
        first,last = min(maximum,quota-low),max(minimum,quota-high)
        for n in range(first,last-1,-1):
            due[origin] = quota-n
            # Prisoners are a subset of losses. Round only at side level.
            for c in range(min(left,n),max(0,left-(loss-n))-1,-1):
                visit(i+1,loss-n,left-c,rows+((key,n,c),) if n else rows)
        due[origin] = quota

    visit(0,sum(due.values()),captured,())
    require(choices,"UNRESOLVED_ALLOCATION_EMPTY")
    return tuple(choices)


def validate(units,shares,side,result,differential,steps,dice,table,claim):
    """Validate an owner choice directly from its quotas without enumeration."""
    limits,due,captured = _plan(units,shares,side,result,differential,steps,dice,table)
    require(type(claim) is tuple and len(claim)<=len(limits),"CLAIM_ROWS")
    seen = {}
    previous = ""
    for row in claim:
        require(type(row) is tuple and len(row)==3,"CLAIM_ROW")
        key,n,c = row
        require(token(key) and key>previous and key in limits and type(n) is type(c) is int
                and n>0 and 0<=c<=n,"INELIGIBLE_CLAIM")
        previous = key
        seen[key] = n
        captured -= c
    for key,(origin,minimum,maximum) in limits.items():
        n = seen.get(key,0)
        require(minimum<=n<=maximum,"CLAIM_CAPACITY")
        due[origin] -= n
    require(not any(due.values()) and captured==0,"CLAIM_AMOUNT")
