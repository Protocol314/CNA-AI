"""Mixed arrival eligibility, simultaneous withdrawal and loss settlement."""
from copy import deepcopy
from fractions import Fraction
from itertools import product

from custody import check
import duty
import path_i
import points
from roster_r import _board,_rank,settle
import withdraw_h


def report(s,camp,rules,withdrawn=False):
    grid,seg = _board(s,camp,rules)
    foe = seg.unit("r")
    forced = (("r","g1"),) if camp["plan"]=="PIN" and not withdrawn else ()
    tasks = duty.assess(grid,seg,"AX",rules,forced=forced,eligible=("r",))
    for task in tasks:
        if task.blocked:
            raise ValueError(task.blocked[0])
    required = sorted(t.target for t in tasks if t.required)
    near = {u.at for u in seg.units if u.side=="CW" and grid.adjacent(u.at,foe.at)}
    retired = {e["args"][0] for e in camp["commands"] if e["action"]=="RETREAT"}
    if withdrawn:
        retired.add("g1")
    arrivals = {at:sorted(k for k in retired if seg.unit(k).at==at) for at in sorted(near)}
    arrivals = {k:v for k,v in arrivals.items() if v}
    excluded = {at for at in arrivals if not any(u.at==at and u.key not in retired
                                                 for u in seg.units)}
    check(len(required)<=1 and excluded.isdisjoint(required),"UNRESOLVED_WITHDRAWAL_TARGET")
    return dict(mandatory=required,optional=sorted(near-excluded-set(required)),
                arrivals=arrivals,excluded=sorted(excluded),opened=s["opened"].copy())


def _fits(units,paths,rules):
    """A stopped counter occupies its last hex during all later steps."""
    for i in range(max(map(len,paths.values()),default=0)):
        loads = {}
        for k,u in units.items():
            path = paths.get(k)
            at = path[min(i,len(path)-1)] if path else u["at"]
            sp,companies = loads.get(at,(0,0))
            sp += u["stack"]
            companies += u["size"]=="company"
            if sp>rules["terrain"]["clear"][3] or companies>rules["company_max"]:
                return False
            loads[at] = sp,companies
    return True


def routes(s,camp,rules,target,battle):
    grid,seg = _board(s,camp,rules)
    origins = (seg.unit("r").at,)
    steps = battle["result"]["retreat"]
    check(0<steps<=3 and "w" not in (*origins,target),"UNRESOLVED_SUPPLY")
    paths = sorted(path_i._paths(grid,origins,target,steps,("w",)),key=lambda p:(len(p),p))
    keys = sorted(k for k,u in s["units"].items() if u["at"]==target)
    check(keys and len(paths)**len(keys)<=4096,"UNRESOLVED_RETREAT_LIMIT")
    for combination in product(paths,repeat=len(keys)):
        plan = dict(zip(keys,combination))
        if _fits(s["units"],plan,rules):
            yield [[k,list(v)] for k,v in plan.items()]


def _travel(s,camp,rules,target,paths):
    live = s["units"]
    grid,seg = _board(s,camp,rules)
    steps = {k:path for k,path in paths.items() if k in live and path}
    check(not steps or "r" in live,"UNRESOLVED_EMPTY_ORIGIN")
    # Destinations of step i are strictly farther from r than any earlier
    # step. A shared prefix is one simultaneous entry, then groups can split.
    for i in range(max(map(len,steps.values()),default=0)):
        groups = {}
        for k,path in steps.items():
            if i<len(path):
                groups.setdefault(path[i],[]).append(k)
        for dest,keys in sorted(groups.items()):
            moved = withdraw_h._step(grid,seg,tuple(sorted(keys)),dest,rules)
            check(moved is not None,"RETREAT_CAPACITY")
            seg,_ = moved
    for k in steps:
        v = seg.unit(k)
        live[k].update(at=v.at,spent=str(v.account.spent),cohesion=v.account.cohesion)
        if k in s["guards"]:
            s["guards"][k]["assigned"] = False


def post(s,camp,rules,target,battle,claims):
    after = deepcopy(s)
    live = after["units"]
    for side,rows in claims.items():
        check(sum(n for k,n,c in rows)==battle["due"][side]
              and sum(c for k,n,c in rows)==battle["captured"][side],"LOSS_INVOICE")
        for k,n,c in rows:
            check(live[k]["side"]==side and k not in after["losses"]
                  and 0<n<=live[k]["toe"] and 0<=c<=n,"LOSS_VECTOR")
            after["losses"][k] = [n,c]
    for k,n in battle["charges"].items():
        u = live[k]
        acct = points.Account(u["cpa"],u["cohesion"],Fraction(u["spent"]))
        paid = points.spend(acct,Fraction(n),rules,movement=False)
        check(paid.cohesion==battle["paid_levels"][k],"CP_INVOICE")
        u.update(spent=str(paid.spent-battle["refunds"][k]),
                 cohesion=paid.cohesion-battle["penalty"][u["side"]])
        u["toe"] -= after["losses"].get(k,[0,0])[0]
        if not u["toe"]:
            del live[k]
            after["guards"].pop(k,None)
        elif k not in after["guards"]:
            _rank(u)
    if "paths" in battle:
        _travel(after,camp,rules,target,battle["paths"])
    survivors = sorted(k for k,v in live.items() if v["at"]==target)
    if not survivors:
        after["opened"].append(target)
    if "r" in live and (battle["result"] and battle["result"]["engaged"]
                        or len(battle["surrender"])==2):
        after["engaged"] = [["r",k] for k in survivors]
    return settle(after,camp,rules)
