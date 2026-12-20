"""BF. Independent §64.7 recalculation for authenticated DEV fixtures.

No engine imports. The BA/BB source review and host must certify the roster,
ledger and graph. Unscheduled departures here are single, non-repeated visits.
"""
from fractions import Fraction

_SIDES = ("AX","CW")


def _require(ok, cause="BF_VICTORY_SCOPE"):
    if not ok:
        raise ValueError(cause)


def stamp(date):
    return (type(date) is list and len(date) == 2 and all(type(n) is int for n in date)
            and 1 <= date[0] <= 111 and 1 <= date[1] <= 3)


def routes(net):
    """Compute reachability and fares by repeated relaxation."""
    sites = set(net["sites"])
    _require(net["complete"] is True and len(sites) == len(net["sites"]) > 0 and
             set(net["bases"]+net["dumps"]) <= sites)
    for k,n in (("supply",2),("truck",3)):
        pairs = set()
        for row in net[k]:
            u,v = row[:2]
            _require(len(row) == n and u in sites and v in sites and u != v and (u,v) not in pairs)
            if n == 3:
                _require(type(row[2]) is int and row[2] >= 0)
            pairs.add((u,v))
    connected = set(net["bases"])
    for _ in sites:
        after = connected | {v for u,v in net["supply"] if u in connected}
        if after == connected:
            break
        connected = after
    cost = {v:0 for v in net["dumps"] if v in connected}
    for _ in sites:
        old = cost.copy()
        for u,v,fare in net["truck"]:
            if v in old:
                total = old[v]+fare
                cost[u] = min(cost.get(u,total),total)
        if old == cost:
            break
    return cost


def _withdrawals(cfg, ledger, units):
    r = cfg["rules"]
    value, ceiling, penalty = r["half"]
    seen = set()
    balance = 0
    # Count completed anniversaries of the departure OS.
    for row in ledger["withdrawals"]:
        uid = row["id"]
        _require(uid not in seen and row["side"] == "CW" and row["scheduled"] is False
                 and row["kind"] in ("infantry","armor","gun","at") and row["combat"] is True
                 and row["size"] in ("equivalent","battalion") and
                 any(row["site"] in area for area in cfg["goals"]) and
                 0 < row["strength"] <= row["maximum"] and
                 Fraction(row["strength"],row["maximum"]) >= Fraction(r["percent"],100))
        seen.add(uid)
        _require(stamp(row["start"]) and (row["back"] is None or stamp(row["back"])))
        gt,os = row["start"]
        stop = row["back"] or [112,1]
        _require([1,1] <= [gt,os] < stop <= [112,1] and (uid not in units or
                 row["back"] and units[uid]["side"] == "CW" and units[uid]["kind"] == "combat"))
        full = sum([k,os] <= stop for k in range(gt+1,113))
        balance += min(ceiling,full*value) - (penalty if row["back"] else 0)
    return balance


def _tally(cfg, units, ledger):
    _require(ledger and ledger["complete"] is True)
    r = cfg["rules"]
    toe,stock,ammo,travel = r["need"]
    production = dict.fromkeys(_SIDES,0)
    for side,group,count,used in ledger["replacements"].values():
        _require(side in _SIDES and group in ("infantry","armor","gun","at","recon","aa",
                 "air","truck","equipment") and type(used) is type(count) is int and 0 <= used <= count)
        if group not in {"truck","air"} and (side,group) != ("CW","infantry"):
            production[side] += count-used
    claims = []
    location = dict.fromkeys(_SIDES,0)
    for area,points in zip(cfg["points"],r["sites"],strict=True):
        owners = set()
        for u in units.values():
            if u["site"] in area and u["kind"] == "combat" and u["toe"] >= toe:
                _require(u["ready"] is not None,"UNRESOLVED_BB_SUPPLIES")
                food,water,fire,reach = u["ready"]
                if min(food,water) >= stock and fire >= ammo and reach >= travel:
                    owners.add(u["side"])
        _require(len(owners) <= 1,"UNRESOLVED_BB_LOCATION")
        side = next(iter(owners),None)
        claims.append(side)
        if side:
            location[side] += points[0 if side == "AX" else 1]
    left = _withdrawals(cfg,ledger,units)
    totals = {k:2*(location[k]+production[k]) + (left if k == "CW" else 0) for k in _SIDES}
    _require(min(totals.values()) > 0,"UNRESOLVED_BB_RATIO")
    data = dict(awards=claims,location=location,production=production,withdrawal_half=left,total_half=totals)
    ratio = Fraction(max(totals.values()),min(totals.values()))
    if ratio == 1:
        return None,"DRAW",data
    index = sum(ratio > Fraction(*pair) for pair in r["ratios"])
    return max(totals,key=totals.get),("MARGINAL","DECISIVE","SMASHING")[index],data


def decision(cfg, units, at, held, end, log=None):
    """Return current occupation and the first effective terminal, if any."""
    _require(stamp(at) and type(held) is type(end) is bool and (not end or at[1] == 3))
    areas = cfg["goals"] + cfg["points"]
    _require(len(cfg["goals"]) == 2 and len(cfg["points"]) == len(cfg["rules"]["sites"]) > 0 and
             all(type(a) is list and a for a in areas) and type(cfg["scale"]) is int and cfg["scale"] > 0)
    targets = [v for a in areas for v in a]
    _require(len(set(targets)) == len(targets) and set(targets) <= set(cfg["network"]["sites"]))
    costs = routes(cfg["network"])
    r = cfg["rules"]
    targets = {k for row in cfg["goals"] for k in row}
    control = {}
    for u in units.values():
        k = u["site"]
        _require(k in cfg["network"]["sites"] and u["side"] in _SIDES and
                 u["kind"] in ("support","combat","air","coastal") and type(u["toe"]) is int
                 and u["toe"] >= int(u["kind"] == "combat"))
        if u["kind"] in ("combat","support"):
            _require(control.setdefault(k,u["side"]) == u["side"])
    occupied = all(control.get(k) == "AX" for k in targets)
    axis = end and held and occupied and all(k in costs and
            Fraction(costs[k],cfg["scale"]) <= r["ax"] for k in targets)
    common = at[0] >= r["first"] and not any(u["side"] == "AX" and u["kind"] == "combat"
             and u["site"] in costs and Fraction(costs[u["site"]],cfg["scale"]) <= r["cw"]
             for u in units.values())
    _require(not (axis and common),"UNRESOLVED_BB_SIMULTANEOUS")
    if axis or common:
        return occupied,dict(reason="AUTOMATIC",at=list(at),winner="AX" if axis else "CW",
                             level=None,tally=None,strict=False)
    if end and at == [111,3]:
        win,grade,points = _tally(cfg,units,log)
        return occupied,dict(reason="NORMAL",at=list(at),winner=win,level=grade,tally=points,strict=False)
    return occupied,None


def _view(s):
    return {k:dict(site=u["at"],side=u["side"],kind="combat" if u["combat"] else "support",
                   ready=s["stats"][k]["ready"],toe=s["stats"][k]["toe"])
            for k,u in s["positions"].items()}


def tally(s):
    data = s["config"]["spec"]["outcome"]
    return _tally(data["config"],_view(s),data["ledger"])


def probe(s, *, fresh=False, end=False):
    data = s["config"]["spec"]["outcome"]
    if data is None:
        return
    occupied,result = decision(data["config"],_view(s),s["date"],s["held"],end,data["ledger"])
    s["held"] = occupied and (fresh or s["held"])
    if result is not None:
        _require(s["terminal"] is None)
        s.update(status="TERMINAL",terminal=result)
