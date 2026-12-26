"""BB. Host-only development checks for campaign victory (§64.7).

The engine supplies a complete ground projection at certified instants.
No player command supplies hold duration, resource availability or scores.
The interpretation limits and time basis are documented in CAMPAIGN.md.
"""
from fractions import Fraction

from .calendar import _date
from .kernel import SIDES, integer, require, token
from .victory_routes import distances

_COMBAT = ("infantry","armor","gun","at")
_GROUND = ("combat","support")


def _keys(row, names):
    require(type(row) is dict and row.keys() == set(names.split()), "BB_SCHEMA")


def _line(values, width, minimum=0):
    require(type(values) is list and len(values) == width and
            all(integer(v,minimum) for v in values), "BB_LINE")


def _settings(c):
    _keys(c,"rules network scale goals points")
    r = c["rules"]
    _keys(r,"ax cw first need sites percent half months ratios")
    require(all(integer(r[k],1) for k in ("ax","cw","first","percent","months"))
            and r["percent"] <= 100 and r["first"] <= 111 and integer(c["scale"],1), "BB_RULES")
    _line(r["need"],4,1)
    _line(r["half"],3,1)
    require(type(r["sites"]) is list and r["sites"] and type(r["ratios"]) is list
            and len(r["ratios"]) == 2, "BB_TABLE")
    for pair in r["ratios"] + r["sites"]:
        _line(pair,2,1)
    low,high = (Fraction(*v) for v in r["ratios"])
    require(1 < low < high, "BB_RATIO_ORDER")
    costs = distances(c["network"])
    sites = set(c["network"]["sites"])
    seen = set()
    for key, count in (("goals",2),("points",len(r["sites"]))):
        require(type(c[key]) is list and len(c[key]) == count, "BB_TARGETS")
        for area in c[key]:
            require(type(area) is list and area, "BB_AREA")
            for cell in area:
                require(token(cell) and cell in sites and cell not in seen, "BB_HEX")
                seen.add(cell)
    return sites,costs


def _roster(c, units):
    sites,costs = _settings(c)
    require(type(units) is dict, "BB_ROSTER")
    land = {}
    for key,u in units.items():
        _keys(u,"side site kind toe ready")
        site,kind = u["site"], u["kind"]
        require(token(key) and token(site) and site in sites and u["side"] in SIDES
                and kind in (*_GROUND,"air","coastal") and integer(u["toe"],int(kind == "combat")),
                "BB_UNIT")
        if u["ready"] is not None:
            _line(u["ready"],4)
        if kind in _GROUND:
            require(land.setdefault(site,u["side"]) == u["side"], "BB_MIXED")
    held = all(land.get(site) == "AX" for area in c["goals"] for site in area)
    return held,costs


def occupies(c, units):
    """Current occupancy. The host must latch any interruption until next GT."""
    return _roster(c,units)[0]


def _location(c, units):
    minimum,weeks,fires,travel = c["rules"]["need"]
    result = dict.fromkeys(SIDES,0)
    awards = []
    for i,area in enumerate(c["points"]):
        winners = set()
        for u in units.values():
            if u["site"] not in area or u["kind"] != "combat" or u["toe"] < minimum:
                continue
            require(u["ready"] is not None, "UNRESOLVED_BB_SUPPLIES")
            threshold = [weeks,weeks,fires,travel]
            if all(x >= y for x,y in zip(u["ready"],threshold,strict=True)):
                winners.add(u["side"])
        require(len(winners) <= 1, "UNRESOLVED_BB_LOCATION")
        side = next(iter(winners),None)
        awards.append(side)
        if side:
            result[side] += c["rules"]["sites"][i][SIDES.index(side)]
    return result,awards


def _production(pools):
    result = dict.fromkeys(SIDES,0)
    require(type(pools) is dict, "BB_POOLS")
    for key,row in pools.items():
        require(token(key) and type(row) is list and len(row) == 4, "BB_PRODUCTION")
        side,kind,allotted,used = row
        require(side in SIDES and kind in (*_COMBAT,"recon","aa","air","truck","equipment")
                and integer(used) and integer(allotted,used), "BB_UNUSED")
        if kind not in ("air","truck") and not (side == "CW" and kind == "infantry"):
            result[side] += allotted-used
    return result


def _ordinal(stamp):
    gt,stage = stamp
    return (gt-1)*3+stage-1


def _calendar(dates):
    require(type(dates) is list and len(dates) in (0,111), "BB_CALENDAR")
    previous = None
    for date in dates:
        _line(date,2)
        m,w = date
        require(1 <= w <= 5, "BB_WEEK")
        if previous:
            a,b = previous
            require((m == a and w == b+1) or (m == a+1 and b >= 4 and w == 1), "BB_MONTH")
        previous = date


def _elapsed(dates, back, start, months):
    require(dates, "UNRESOLVED_BB_CALENDAR")
    m,w = dates[back[0]-1]
    a,b = dates[start[0]-1]
    require((a,b,start[1]) >= (m+months,w,back[1]), "BB_COOLDOWN")


def _withdraw(c, log, units):
    dates = log["calendar"]
    _calendar(dates)
    rows = log["withdrawals"]
    require(type(rows) is list, "BB_WITHDRAWALS")
    exits = {k for a in c["goals"] for k in a}
    price,cap,penalty = c["rules"]["half"]
    last, returned, earned, roles = {},{},{},{}
    adjustment = 0
    for w in rows:
        _keys(w,"id side start back site kind size strength maximum combat scheduled")
        key,start,back = w["id"],w["start"],w["back"]
        require(token(key) and w["side"] == "CW" and _date(start) and
                (back is None or _date(back) and back > start)
                and (key not in last or last[key] is not None and start > last[key])
                and type(w["scheduled"]) is bool and type(w["combat"]) is bool
                and w["kind"] in (*_COMBAT,"recon","aa","support")
                and w["size"] in ("battalion","company","equivalent","brigade","division")
                and token(w["site"])
                and w["site"] in c["network"]["sites"] and integer(w["strength"],1)
                and integer(w["maximum"],w["strength"]), "BB_ABSENCE")
        last[key] = back
        role = (w["kind"],w["combat"],w["size"])
        require(roles.setdefault(key,role) == role, "UNRESOLVED_BB_REORGANIZATION")
        if w["scheduled"]:
            continue
        require(w["combat"] and w["kind"] in _COMBAT and w["site"] in exits
                and w["size"] in ("battalion","equivalent")
                and w["strength"]*100 >= w["maximum"]*c["rules"]["percent"], "BB_ELIGIBILITY")
        if key in returned:
            _elapsed(dates,returned[key],start,c["rules"]["months"])
        duration = (_ordinal(back) if back else 111*3) - _ordinal(start)
        earned[key] = min(cap,earned.get(key,0)+price*(duration//3))
        if back:
            adjustment -= penalty
            returned[key] = back
    require(all(k not in units or b is not None and units[k]["side"] == "CW"
                and units[k]["kind"] == ("combat" if roles[k][1] else "support")
                for k,b in last.items()), "BB_STILL_ABSENT")
    return sum(earned.values())+adjustment


def _tally(c, units, ledger):
    _keys(ledger,"replacements withdrawals calendar complete")
    require(ledger["complete"] is True, "UNRESOLVED_BB_BOOK")
    location,awards = _location(c,units)
    production = _production(ledger["replacements"])
    withdrawn = _withdraw(c,ledger,units)
    total = {k:2*(location[k]+production[k]) for k in SIDES}
    total["CW"] += withdrawn
    return dict(location=location,awards=awards,production=production,
                withdrawal_half=withdrawn,total_half=total)


def _grade(c, tally):
    total = tally["total_half"]
    small,large = sorted(total.values())
    require(small > 0, "UNRESOLVED_BB_RATIO")
    if small == large:
        return None,"DRAW"
    winner = max(SIDES,key=total.get)
    for level,(n,d) in zip(("MARGINAL","DECISIVE"),c["rules"]["ratios"],strict=True):
        if large*d <= small*n:
            return winner,level
    return winner,"SMASHING"


def automatic(c, units, at, *, held, turn_end):
    """Evaluate only the priority predicates at a certified instant."""
    require(_date(at) and type(turn_end) is bool and type(held) is bool
            and (not turn_end or at[1] == 3), "BB_CLOCK")
    occupied,costs = _roster(c,units)
    require(not held or occupied, "BB_LATCH")
    goals = {k for area in c["goals"] for k in area}
    r = c["rules"]
    ax = turn_end and held
    cw = at[0] >= r["first"]
    for u in units.values():
        if u["side"] != "AX" or u["kind"] not in _GROUND:
            continue
        cost = costs.get(u["site"])
        if u["site"] in goals and (cost is None or cost > r["ax"]*c["scale"]):
            ax = False
        if u["kind"] == "combat" and cost is not None and cost <= r["cw"]*c["scale"]:
            cw = False
    require(not (ax and cw), "UNRESOLVED_BB_SIMULTANEOUS")
    if ax or cw:
        return dict(reason="AUTOMATIC",winner="AX" if ax else "CW",level=None,tally=None,
                    at=at.copy(),strict=False)
    return None


def check(c, units, at, *, held, turn_end, ledger=None):
    """Return a terminal record or None. Missing necessary evidence raises."""
    result = automatic(c,units,at,held=held,turn_end=turn_end)
    if result is not None:
        return result
    if turn_end and at == [111,3]:
        tally = _tally(c,units,ledger)
        side,level = _grade(c,tally)
        return dict(reason="NORMAL",winner=side,level=level,tally=tally,at=at.copy(),strict=False)
    return None
