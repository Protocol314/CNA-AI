"""Second movement and posting ledger for the authenticated clear corridor.

Inputs are JSON unit balances for independent line battalions with CPA 18.
The caller verifies the initial list of surviving pairs, ordered targets,
the combat reader's price decision, and the preceding payment if any.
"""
from copy import deepcopy
from fractions import Fraction

from custody import check
from fixtures_i import LAYOUT


_HEX = {h:(q,r,-q-r) for h,q,r in LAYOUT}


def _distance(a,b):
    return max(abs(i-j) for i,j in zip(_HEX[a],_HEX[b]))


def _size(u):
    return ("company",0) if 2*u["toe"]<u["maximum"] else ("battalion",1)


def _spent(u):
    check(type(u["spent"]) is str,"POST_ACCOUNT")
    try:
        n = Fraction(u["spent"])
    except (ValueError,ZeroDivisionError) as exc:
        raise ValueError("POST_ACCOUNT") from exc
    check(n>=0,"POST_ACCOUNT")
    return n


def _charge(u,cost,rules):
    """Only the extra expenditure beyond the remaining allowance generates DP."""
    old = _spent(u)
    new = old+cost
    if old>18 or new>18:
        check(old.denominator==new.denominator==1,"UNRESOLVED_FRACTIONAL_DP")
    extra = int(max(0,new-max(old,18)))
    u.update(spent=str(new),cohesion=u["cohesion"]-extra)
    check(u["cohesion"]>rules["collapse"],"UNRESOLVED_COLLAPSE")
    return extra


def _capacity(units,at,rules):
    here = [u for u in units.values() if u["at"]==at]
    check(len({u["side"] for u in here})<=1,"MIXED_HEX")
    check(sum(u["stack"] for u in here)<=rules["terrain"]["clear"][3],"STACK_CAPACITY")
    check(sum(u["size"]=="company" for u in here)<=rules["company_max"],"COMPANY_CAPACITY")


def _validate(units,rules):
    check(type(units) is dict and all(type(k) is str and k for k in units),"POST_ROSTER")
    for u in units.values():
        check(type(u) is dict and type(u["at"]) is str and u["at"] in _HEX
              and u["side"] in ("CW","AX"),"POST_LOCATION")
        check(all(type(u[k]) is int for k in ("toe","maximum","lost","captured","stack",
                                              "assault","defense","cohesion"))
              and u["toe"]>0 and 0<=u["captured"]<=u["lost"]
              and u["toe"]+u["lost"]==u["maximum"] and u["assault"]==u["defense"]==1
              and (u["size"],u["stack"])==_size(u),"POST_COUNTER")
        check(rules["collapse"]<u["cohesion"]<=rules["bonus_limit"],"UNRESOLVED_COLLAPSE")
        _spent(u)
        links = u["engaged"]
        check(type(links) is list and all(type(j) is str and j in units for j in links)
              and links==sorted(set(links)),"POST_LINK")
    for k,u in units.items():
        for j in u["engaged"]:
            v = units[j]
            check(v["side"]!=u["side"] and k in v["engaged"]
                  and _distance(u["at"],v["at"])==1,"POST_RECIPROCAL")
    for h in {u["at"] for u in units.values()}:
        _capacity(units,h,rules)


def _pressure(units,rules):
    """AX never moves in this window. Projection is grouped by origin."""
    groups = {}
    for u in units.values():
        if u["side"]=="AX":
            groups.setdefault(u["at"],[]).append(u)
    projections = {h for h,group in groups.items()
                   if sum(v["stack"] for v in group)>rules["zoc_stack"]
                   and sum(v["toe"] for v in group)>=rules["zoc_strength"]}
    return set(groups),projections


def _report(units,enemy,projectors):
    occupied = {u["at"] for u in units.values() if u["side"]=="CW"}
    origins = {t:sorted(h for h in occupied if _distance(t,h)==1) for t in sorted(enemy)}
    origins = {t:v for t,v in origins.items() if v}
    links = sorted([k,j] for k,u in units.items() if u["side"]=="CW" for j in u["engaged"])
    return dict(mandatory=sorted(origins.keys() & projectors),
                optional=sorted(origins.keys()-projectors),origins=origins,engaged=links)


def travel(units,rules,orders,participants):
    """Replay zero or more complete CW paths. There is no prior vacancy here."""
    _validate(units,rules)
    check(type(orders) is list and len(orders)<=len(units),"MOVE_ORDERS")
    check(type(participants) is tuple and all(
        type(pair) is tuple and len(pair)==2
        and all(type(k) is str and k in units for k in pair)
        and units[pair[0]]["side"]=="CW" and units[pair[1]]["side"]=="AX"
        for pair in participants) and len(set(participants))==len(participants),"MOVE_PAIRS")
    contacts = {c for c,a in participants if _distance(units[c]["at"],units[a]["at"])==1}
    enemy,projectors = _pressure(units,rules)
    controlled = {h for h in _HEX if any(_distance(h,t)==1 for t in projectors)}
    live,moves,used = deepcopy(units),[],set()
    for order in orders:
        check(type(order) is list and len(order)==2,"MOVE_ORDER")
        key,path = order
        check(type(key) is str and key in live and key not in used and live[key]["side"]=="CW"
              and type(path) is list and 1<=len(path)<=128,"MOVE_MOVER")
        used.add(key)
        u = live[key]
        check(any(_distance(u["at"],h)<=rules["repeat_radius"] for h in enemy),"REPEAT_RANGE")
        for i,target in enumerate(path):
            origin = u["at"]
            check(type(target) is str and target in _HEX and target not in enemy
                  and _distance(origin,target)==1,"MOVE_TARGET")
            # Friendly presence cancels control for entry only. A mandatory
            # target is reassessed after every mover has stopped.
            stop = target in controlled and not any(v["at"]==target for v in live.values())
            check(not stop or origin not in controlled,"ZOC_TO_ZOC")
            check(not stop or i==len(path)-1,"MOVE_STOP")
            cost = Fraction(rules["terrain"]["clear"][0])
            broken = u["engaged"][:]
            if i==0:
                if broken:
                    cost += rules["disengage"]
                elif key in contacts or origin in controlled:
                    cost += rules["break_contact"]
            for other in broken:
                live[other]["engaged"].remove(key)
            u.update(at=target,engaged=[])
            _charge(u,cost,rules)
            moves.append(dict(key=key,origin=origin,target=target,cost=str(cost),
                              spent=u["spent"],cohesion=u["cohesion"],broken=broken))
        _capacity(live,u["at"],rules)
    _validate(live,rules)
    return live,moves,_report(live,enemy,projectors)


def _invoice(live,info,b,rules):
    h,t = info["origin"],info["target"]
    check(type(h) is type(t) is str and h in _HEX and t in _HEX and _distance(h,t)==1,
          "POST_GEOMETRY")
    own = sorted(k for k,v in live.items() if v["at"]==h and v["side"]=="CW")
    opp = sorted(k for k,v in live.items() if v["at"]==t and v["side"]=="AX")
    a,d,paid = info["attackers"],info["defenders"],info["prepaid"]
    check(type(a) is type(d) is type(paid) is list and a and all(type(k) is str and k in own for k in a)
          and a==sorted(set(a)) and d==opp and opp and paid in ([],own),"POST_MEMBERS")
    payer_keys = set(own+opp)
    check(all(type(b[f]) is dict and b[f].keys()==payer_keys
              for f in ("charges","overage","paid_levels")),"POST_INVOICE")
    for k in own+opp:
        u = live[k]
        cp,dp,level = (b[f][k] for f in ("charges","overage","paid_levels"))
        check(type(cp) is type(dp) is type(level) is int and cp>=0 and (k in paid)==(cp==0),
              "POST_CHARGE")
        check(dp==_charge(u,cp,rules) and level==u["cohesion"],"POST_OVERAGE")
    return dict(CW=a,AX=d)


def post(units,removed,info,battle,claims,rules):
    """Pay all affected occupants. Only this target's participants take loss DP."""
    _validate(units,rules)
    check(type(removed) is dict and units.keys().isdisjoint(removed),"POST_REMOVED")
    for u in removed.values():
        check(type(u) is dict and all(type(u[k]) is int for k in ("toe","lost","captured","maximum"))
              and u["engaged"]==[] and u["toe"]==0 and u["lost"]==u["maximum"]>0
              and 0<=u["captured"]<=u["lost"],"POST_REMOVED")
    live,dead = deepcopy(units),deepcopy(removed)
    parties = _invoice(live,info,battle,rules)
    check(type(claims) is dict and claims.keys()==parties.keys(),"POST_CLAIMS")
    for side,keys in parties.items():
        rows = claims[side]
        check(type(rows) is list and len(rows)<=len(keys),"POST_ROWS")
        n,c,dp = (battle[f][side] for f in ("due","captured","penalty"))
        check(type(n) is type(c) is type(dp) is int and dp>=0 and 0<=c<=n,"POST_DUE")
        previous = ""
        for row in rows:
            check(type(row) is list and len(row)==3,"POST_ROW")
            k,m,z = row
            check(type(k) is str and k>previous and k in keys and type(m) is type(z) is int
                  and 0<m<=live[k]["toe"] and 0<=z<=m,"POST_CLAIM")
            previous = k
            u = live[k]
            u.update(toe=u["toe"]-m,lost=u["lost"]+m,captured=u["captured"]+z)
            n,c = n-m,c-z
        check(n==c==0,"POST_BALANCE")
        for k in keys:
            u = live[k]
            u["cohesion"] -= dp
            if u["toe"]:
                u["size"],u["stack"] = _size(u)
            else:
                u["engaged"] = []
                dead[k] = live.pop(k)
    check(set(parties["AX"]) & live.keys(),"UNRESOLVED_VACANCY")
    engaged = battle["result"]["engaged"]
    check(type(engaged) is bool,"POST_ENGAGED")
    for k,u in live.items():
        peers = set(u["engaged"])
        if engaged and k in parties[u["side"]]:
            peers.update(parties["AX" if u["side"]=="CW" else "CW"])
        u["engaged"] = sorted(peers & live.keys())
    _validate(live,rules)
    return live,dead


def close(units,rules):
    """Retain all earned DP past the OS boundary, including prior excess."""
    _validate(units,rules)
    next_units = deepcopy(units)
    for u in next_units.values():
        if not _spent(u) and u["cohesion"]<0:
            u["cohesion"] = min(0,u["cohesion"]+rules["idle_gain"])
        u.update(spent="0",engaged=[])
    return next_units
