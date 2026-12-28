"""Independent loss domains and corridor occupancy for the P2-K audit."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import product

import audit_i
import check_route_i
from custody import check,digest
from prepare_k import ALL


def paths(units,steps,loss,rules):
    # For the certified clear fan, different positive stopping depths
    # cannot use the same corridor. Test every occupied prefix.
    keys = sorted(k for k in steps if units[k]["toe"]>loss[k])
    east,north = ("e1","e2","E"),("n1","n2","N")
    routes = {k:(east[:n],north[:n]) if n else ((),) for k,n in steps.items()}
    valid = []
    for pair in product(*(routes[k] for k in keys)):
        if any(a and b and a[0]==b[0] and a!=b for a in pair for b in pair):
            continue
        loads,companies = Counter(),Counter()
        for u in units.values():
            if u["at"]!="x":
                loads[u["at"]] += u["stack"]
        for k,way in zip(keys,pair):
            shell = 2*loss[k]>units[k]["maximum"]
            for h in way:
                loads[h] += int(not shell)
                companies[h] += int(shell)
        if max(loads.values())<=rules["terrain"]["clear"][3] and all(
                c<=rules["company_max"] for c in companies.values()):
            valid.append(tuple(zip(keys,pair)))
    return tuple(sorted(valid))


def _domain(units,keys,minimum,due,taken):
    for counts in product(*(range(minimum[k],min(units[k]["toe"],due)+1) for k in keys)):
        if sum(counts)!=due:
            continue
        for captured in product(*(range(min(n,taken)+1) for n in counts)):
            if sum(captured)==taken:
                yield tuple(zip(counts,captured))


def catalog(p,name,units,b):
    keys = sorted(k for k,u in units.items() if u["at"]=="x")
    required = b["result"]["retreat"]
    ax = []
    for origin,amount in b["quotas"].items():
        if amount:
            contributors = [k for k in b["shares"] if units[k]["at"]==origin]
            check(len(contributors)==1 and "AX" not in b["dice"],"AX_DOMAIN")
            ax.append((contributors[0],amount,0))
    offers,held = [],[]
    for depths in ALL[name].depths:
        steps = dict(zip(keys,depths,strict=True))
        try:
            due,taken,extra,penalty = audit_i._totals(p.second["result"],units,b,
                                                     [(k,range(n)) for k,n in steps.items()])
        except ValueError as exc:
            check(str(exc)=="REFUSAL_RATE","MIXED_RATE")
            held.append(dict(steps=steps,reason="UNRESOLVED_REFUSAL_ROUNDING"))
            continue
        for allocation in sorted(_domain(units,keys,extra,due["CW"],taken.get("CW",0)),reverse=True):
            amounts = dict(zip(keys,(n for n,c in allocation)))
            ordinary = {k:amounts[k]-extra[k] for k in keys}
            claim = tuple((k,n,c) for k,(n,c) in zip(keys,allocation) if n)
            order = [list(map(list,steps.items())),list(map(list,claim))]
            if any(steps[k]>0 and extra[k]>0 and amounts[k]==units[k]["toe"] for k in keys):
                held.append(dict(order=order,reason="UNRESOLVED_EXTRA_TIMING"))
                continue
            first = paths(units,steps,ordinary,p.dp.movement)
            last = paths(units,steps,amounts,p.dp.movement)
            plans = tuple(plan for plan in last if any(
                all(dict(prior).get(k)==r for k,r in plan) for prior in first))
            cap = dict(base=len(first),after=len(last),legal=len(plans),initial=digest(first),
                       final=digest(last),allowed=digest(plans))
            if not plans:
                held.append(dict(order=order,reason="UNRESOLVED_CAUSAL_CAPACITY" if last else "NO_ROUTE",
                                 capacity=cap))
            else:
                fields = dict(steps=steps,distance=required,ordinary=ordinary,extra=extra,capacity=cap)
                offers.append((order,dict(AX=tuple(sorted(ax)),CW=claim),fields,plans))
    return offers,held


def post(p,state,units,b,plan,claims):
    rules = p.dp.movement
    # Retain the original, committed denominator even for counters lost in full.
    full = [(k,range(b["steps"][k])) for k in units if units[k]["at"]=="x"]
    due,taken,_,penalty = audit_i._totals(p.second["result"],units,b,full)
    removed = {}
    for k,cp in b["charges"].items():
        units[k].update(spent=str(cp),cohesion=-penalty[k])
    for side,rows in claims.items():
        check(sum(n for _,n,_ in rows)==due[side] and
              sum(c for _,_,c in rows)==taken.get(side,0),"TOTAL")
        by_origin = Counter()
        prev = ""
        for k,n,c in rows:
            u = units[k]
            check(k>prev and k in b["shares"] and u["side"]==side
                  and 0<=c<=n and 0<n<=b["shares"][k],"LOSS")
            prev = k
            by_origin[u["at"]] += n
            u.update(toe=u["maximum"]-n,lost=n,captured=c)
            if n==u["maximum"]:
                removed[k] = units.pop(k)
            elif Fraction(n,u["maximum"])>Fraction(1,2):
                u.update(size="company",stack=0)
        if side=="AX":
            check(by_origin==Counter(b["quotas"]),"ORIGIN")
    moves = check_route_i.steps(plan,rules)
    for step in moves:
        u = units[step["unit"]]
        u.update(at=step["to"],spent=str(Fraction(u["spent"])+Fraction(step["cp"])))
    vacant = all(u["at"]!="x" for u in units.values())
    attackers = sorted(k for k,u in units.items() if u["side"]=="AX")
    defenders = sorted(k for k,u in units.items() if u["side"]=="CW" and k in b["shares"])
    for k in attackers+defenders:
        if vacant and k in attackers:
            units[k]["cohesion"] = min(rules["bonus_limit"],rules["vacate_gain"]-penalty[k])
        if b["result"]["engaged"]:
            units[k]["engaged"] = defenders if k in attackers else attackers
    seg = deepcopy(state["segment"])
    seg["obligations"] = []
    seg["units"] = [v for v in seg["units"] if v["key"] not in removed]
    for v in seg["units"]:
        u = units[v["key"]]
        v.update(at=u["at"],engaged=u["engaged"],defense=u["toe"],size=u["size"],stack=u["stack"])
        v["account"].update(cohesion=u["cohesion"],spent=u["spent"])
    contact = attackers if not vacant and not b["result"]["engaged"] else []
    b.update(movement=moves,plan=[[k,list(path)] for k,path in plan],penalty=penalty,
             claims={side:list(map(list,rows)) for side,rows in claims.items()})
    return dict(segment=seg,units=units,removed=removed,vacated=vacant,contacts=contact,
                cursor=state["cursor"]|dict(node="III.H",version=16,engaged=["AX"]))
