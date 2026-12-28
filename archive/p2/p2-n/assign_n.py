"""DEV §§15.21–25. Integer CLOSE shares on the authenticated P2-M corridor.

The host certifies movement, duties, accounts and the original simultaneous
lock. A target order affects settlement, never the set of legal assignments.
"""
from itertools import permutations,product
from math import prod
import re

from custody import check
from fixtures_i import LAYOUT


_HEX = {h:(q,r,-q-r) for h,q,r in LAYOUT}


def _adjacent(a,b):
    return max(abs(x-y) for x,y in zip(_HEX[a],_HEX[b]))==1


def _geometry(units):
    check(type(units) is dict,"COMBAT_ROSTER")
    cells = {}
    for k,u in units.items():
        check(type(k) is str and re.fullmatch("[a-zA-Z0-9_-]{1,40}",k)
              and type(u) is dict and u.get("side") in ("AX","CW")
              and type(u.get("at")) is str and u["at"] in _HEX
              and cells.setdefault(u["at"],u["side"])==u["side"],"COMBAT_HEX")
        n = u.get("toe")
        m,lost,taken = u.get("maximum",n),u.get("lost"),u.get("captured",0)
        check(type(n) is type(m) is int and 0<n<=m
              and ("lost" not in u or type(lost) is int and lost==m-n)
              and type(taken) is int and 0<=taken<=m-n,"COMBAT_TRAIT")
        check(all(type(u.get(key,1)) is int and u.get(key,1)==1
                  for key in ("assault","defense")),"UNRESOLVED_CLOSE_RATING")
    cw = sorted(h for h,s in cells.items() if s=="CW")
    origins = {t:[h for h in cw if _adjacent(h,t)] for t,s in cells.items() if s=="AX"}
    return {t:hs for t,hs in origins.items() if hs}


def _scope(units,report):
    actual = _geometry(units)
    check(type(report) is dict and type(report.get("origins")) is dict
          and report["origins"]==actual and len(actual)<=2,"STALE_OBLIGATIONS")
    for field in ("mandatory","optional"):
        keys = report.get(field)
        check(type(keys) is list and all(type(t) is str for t in keys)
              and keys==sorted(set(keys)),"STALE_OBLIGATIONS")
    mandatory,optional = set(report["mandatory"]),set(report["optional"])
    check(mandatory.isdisjoint(optional) and mandatory|optional==actual.keys(),"STALE_OBLIGATIONS")
    return actual,mandatory


def _targets(targets):
    check(type(targets) in (list,tuple) and len(targets)<=2
          and all(type(t) is str and t in _HEX for t in targets)
          and len(targets)==len(set(targets)),"ASSIGN_TARGET")


def _options(units,origins,targets):
    options = []
    for k,u in sorted(units.items()):
        if u["side"]=="CW":
            eligible = sorted(t for t in targets if u["at"] in origins[t])
            if eligible:
                options.append((k,eligible))
    count = prod(1 if len(ts)==1 else units[k]["toe"]+1 if _adjacent(*ts) else 2
                 for k,ts in options)
    check(count*max(1,len(options))<=50_000,"UNRESOLVED_ALLOCATION_LIMIT")
    return options


def _parts(k,n,eligible):
    if len(eligible)==1:
        return [((k,eligible[0],n),)]
    a,b = eligible
    choices = [((k,a,n),),((k,b,n),)]
    if _adjacent(a,b):
        choices.extend(((k,a,i),(k,b,n-i)) for i in range(1,n))
    return choices


def assignments(units,report,targets):
    """One positive partition per eligible unit, every chosen target covered."""
    origins,mandatory = _scope(units,report)
    _targets(targets)
    check(mandatory<=set(targets)<=origins.keys(),"ASSIGN_TARGET")
    options = _options(units,origins,targets)
    domains = [_parts(k,units[k]["toe"],ts) for k,ts in options]
    plans = []
    for split in product(*domains):
        rows = [[k,t,"CLOSE",n] for part in split for k,t,n in part]
        if {r[1] for r in rows}==set(targets):
            plans.append(rows)
    defenders = [[k,u["at"],"CLOSE",u["toe"]] for k,u in sorted(units.items())
                 if u["side"]=="AX" and u["at"] in targets]
    return dict(CW=sorted(plans),AX=[defenders])


def declarations(units,report):
    """A single counter can cover a pair only with two points and a legal fan."""
    origins,mandatory = _scope(units,report)
    available = sorted(origins)
    result = []
    for n in range(len(available),len(mandatory)-1,-1):
        for plan in permutations(available,n):
            if not mandatory<=set(plan):
                continue
            options = _options(units,origins,plan)
            if n==2 and len(options)==1 and (units[options[0][0]]["toe"]<2 or not _adjacent(*plan)):
                continue
            result.append(list(plan))
    return result


def _locked(units,targets,assignment):
    check(type(assignment) is dict and assignment.keys()=={"CW","AX"},"ASSIGN_ROWS")
    shares = {}
    for side,rows in assignment.items():
        check(type(rows) is list and len(rows)<=2*len(units),"ASSIGN_ROWS")
        previous = None
        for row in rows:
            check(type(row) is list and len(row)==4,"ASSIGN_ROWS")
            k,t,role,n = row
            check(type(k) is str and type(units.get(k)) is dict and units[k].get("side")==side
                  and type(units[k].get("at")) is str and units[k]["at"] in _HEX
                  and type(t) is str and t in targets and type(role) is str and role=="CLOSE"
                  and type(n) is int and n>0,"ASSIGN_SHARE")
            check(previous is None or previous<(k,t),"DUPLICATE_SHARE")
            previous = (k,t)
            h = units[k]["at"]
            check(_adjacent(h,t) if side=="CW" else h==t,"ASSIGN_TARGET")
            shares.setdefault(k,{})[t] = n
    return shares


def info(units,targets,assignment,index,*,removed=None):
    """Project one locked target. The caller supplies earlier casualty records.

    Only a prior participant may have lost points. Unused or lost amounts
    cannot be reassigned. Elimination of the last attacker blocks the branch.
    """
    _targets(targets)
    check(type(index) is int and 0<=index<len(targets),"ASSIGN_TARGET")
    _geometry(units)
    dead = {} if removed is None else removed
    check(type(dead) is dict and units.keys().isdisjoint(dead),"POST_REMOVED")
    all_units = units|dead
    shares = _locked(all_units,targets,assignment)
    past,t = set(targets[:index]),targets[index]
    paid = set()
    for k,u in units.items():
        participates = (u["at"] in targets if u["side"]=="AX"
                        else any(_adjacent(u["at"],v) for v in targets))
        check(participates==(k in shares),"ASSIGN_COVERAGE")
    for k,parts in shares.items():
        u = all_units[k]
        earlier = bool(past & parts.keys())
        if k not in units:
            check(earlier and type(u.get("toe")) is int and u["toe"]==0
                  and type(u.get("lost")) is type(u.get("maximum")) is int
                  and u["lost"]==u["maximum"]>0,"POST_REMOVED")
        if len(parts)==2:
            check(_adjacent(*parts),"CLOSE_FAN")
        total = sum(parts.values())
        check(u["toe"]<=total<=u.get("maximum",u["toe"]) if earlier
              else total==u["toe"],"ASSIGN_TOE")
        if earlier and u["side"]=="CW":
            paid.add(u["at"])
    for v in targets:
        check(all(any(v in rows and all_units[k]["side"]==side for k,rows in shares.items())
                  for side in ("CW","AX")),"ASSIGN_COVERAGE")
    live = sorted(k for k,rows in shares.items() if t in rows and k in units)
    attackers = [k for k in live if units[k]["side"]=="CW"]
    defenders = [k for k in live if units[k]["side"]=="AX"]
    check(attackers and defenders,"UNRESOLVED_VACANCY")
    origins = sorted({units[k]["at"] for k in attackers})
    prepaid = sorted(k for k,u in units.items() if u["side"]=="CW" and u["at"] in paid
                     and u["at"] in origins)
    return dict(origins=origins,target=t,attackers=attackers,defenders=defenders,
                shares={k:min(shares[k][t],units[k]["toe"]) for k in live},prepaid=prepaid)
