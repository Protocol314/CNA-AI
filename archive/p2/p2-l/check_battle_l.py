"""Secondary audit of a full CW assault from x against w in the J/K continuations.

The host verifies authorization, prior records and the stream position. This
reader reconstructs the rolls, both accounts and the complete owner choices
before the caller posts any losses. All starters have printed CPA 18.
"""
from fractions import Fraction
from itertools import product
from math import prod

import audit_e
from check_h import _adjust
from custody import check


_ROLES = (("CW","a"),("AX","d"))


def _groups(units,info):
    """No withholding and no second origin in this profile."""
    groups = {}
    for side,field,hex_id in (("CW","attackers","x"),("AX","defenders","w")):
        keys = info[field]
        check(type(keys) is list and keys and all(type(k) is str for k in keys)
              and keys==sorted(k for k,v in units.items() if v["at"]==hex_id)
              and all(units[k]["side"]==side for k in keys),"RETURN_ROSTER")
        groups[side] = keys
    return groups


def _level(units,keys):
    top = max(units[k]["stack"] for k in keys)
    voters = [units[k]["cohesion"] for k in keys if units[k]["stack"]==top]
    mean = Fraction(sum(voters),len(voters))
    check(mean.denominator!=2,"UNRESOLVED_COHESION_ROUNDING")
    return round(mean)


def _contest(units,groups,rules):
    # _calc expects AX in the attacking role. The private scratch roster
    # supplies that role and the *printed* rank, since _calc applies its
    # own half-strength test. All public side keys retain their true owner.
    roster,rows = {},[]
    for side,keys in groups.items():
        for k in keys:
            u = units[k]
            n,m = u["toe"],u["maximum"]
            check(type(n) is type(m) is int and 0<n<=m and type(u["cohesion"]) is int
                  and u["cohesion"]>rules["collapse"] and type(u["stack"]) is int
                  and (u["size"],u["stack"])==(("company",0) if 2*n<m else ("battalion",1))
                  and type(u["assault"]) is type(u["defense"]) is int
                  and u["assault"]==u["defense"]==1,"UNRESOLVED_RETURN_COUNTER")
            roster[k] = dict(side="AX" if side=="CW" else "CW",size="battalion",maximum=m)
            rows.append((k,"w","CLOSE",n))
    return dict(units=roster,assignments=rows)


def _effects(table,diff,result,dice):
    due,captured,penalty = {},{},{}
    rates = table["rates"]
    for side,tag in _ROLES:
        weight = diff["raw_"+tag]
        rate = result["loss_"+tag]
        if side=="AX":
            # Refusal is unanimous. Apply every incremental percentage to
            # the same unrounded total before the defender's rounding rule.
            rate += rates["refusal"]*result["retreat"]
        amount = Fraction(weight*rate,100)
        rounded_up = side=="CW" or diff["column"]>=len(table["bands"])
        n = amount.__ceil__() if rounded_up else int(amount)
        check(0<=n<=weight,"UNRESOLVED_LOSS_CEILING")
        due[side] = n
        pct = table["prisoners"][dice[side]-1] if side in dice else 0
        captured[side] = (n*pct+99)//100
        penalty[side] = rates["dp"] if n*100>=rates["dp_pct"]*weight else 0
    return due,captured,penalty


def read(p,seed,index,units,info):
    """Rebuild one segment, consuming rejected RNG bytes in the absolute index."""
    # Audit.draw allows at most 256 byte reads per roll. The largest
    # supported journal contains four paired rolls and two capture rolls.
    check(type(seed) is type(index) is int and 0<=seed<2**63 and 0<=index<=2**64-6*256,
          "RETURN_STREAM")
    groups = _groups(units,info)
    state = _contest(units,groups,p.dp.movement)
    table = p.second["result"]
    rng = audit_e.Audit(dict(seed=seed,initial=dict(index=index)),table)
    rng.rolls = []
    levels = {side:_level(units,keys) for side,keys in groups.items()}
    mods = {side:_adjust(p.second,levels[side],rng.draw("MORALE_"+side)) for side,_ in _ROLES}
    diff = audit_e._calc(table,state,mods["CW"]-mods["AX"])
    outcome = audit_e.result(table,diff["column"],rng.draw("CLOSE_CW"),rng.draw("CLOSE_AX"))
    check(outcome is not None,"UNRESOLVED_CRT_GAP")
    dice = {side:rng.draw("CAPTURE_"+side,1)[0] for side,tag in _ROLES if outcome["capt_"+tag]}
    prices = p.second["combat"]["costs"]
    defense = prices["reduced" if diff["final"]<=prices["threshold"] else "defend"]
    charges = {k:(prices["attack"] if side=="CW" else defense)
               for side,keys in groups.items() for k in keys}
    for k,cp in charges.items():
        u = units[k]
        check(type(u["spent"]) is str and 0<=Fraction(u["spent"])<=18-cp,
              "UNRESOLVED_CP_OVERAGE")
    due,captured,penalty = _effects(table,diff,outcome,dice)
    return dict(index_start=index,index_end=rng.s["index"],rolls=rng.rolls,
                levels=levels,mods=mods,differential=diff,result=outcome,dice=dice,
                charges=charges,due=due,captured=captured,penalty=penalty)


def choices(units,info,battle,side):
    """All bounded Cartesian allocations, including eliminations and shell changes."""
    check(type(side) is str and side in ("CW","AX"),"RETURN_SIDE")
    keys = _groups(units,info)[side]
    n,c = battle["due"][side],battle["captured"][side]
    check(type(n) is type(c) is int and 0<=c<=n<=sum(units[k]["toe"] for k in keys),
          "RETURN_LOSSES")
    domains = [range(min(n,units[k]["toe"])+1) for k in keys]
    # Guard the audit workload only. Authentic origins have one or two counters.
    check(prod(map(len,domains))**2<=1_000_000,"UNRESOLVED_ALLOCATION_LIMIT")
    valid = set()
    for shares in product(*domains):
        if sum(shares)!=n:
            continue
        for taken in product(*(range(min(c,m)+1) for m in shares)):
            if sum(taken)==c:
                valid.add(tuple((k,m,t) for k,m,t in zip(keys,shares,taken) if m))
    check(valid,"UNRESOLVED_ALLOCATION_EMPTY")
    return valid
