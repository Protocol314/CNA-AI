"""BF. Independent close-assault verifier for the two-counter BC cohort.

The caller authenticates the chart, path, turn and dice stream. This module
uses no engine code and reads no archives. It computes the receipt and quotes
from the pre-assault snapshot without applying either side's account changes.
"""
from bisect import bisect_left


def _check(condition):
    if not condition:
        raise ValueError("BF_DUEL_EVIDENCE")


def _whole(value, minimum=0):
    _check(type(value) is int and value >= minimum)
    return value


def _token(value):
    return type(value) is str and 0 < len(value) <= 96 and value.isprintable() and value.strip() == value


def _participants(s, a, d):
    _check(_token(a) and _token(d) and a != d and s["pending"] == [a,d]
           and s["node"] == "III.G.3.f" and s["status"] == "RUNNING")
    pieces, stats = s["positions"], s["stats"]
    _check(type(pieces) is dict and type(stats) is dict and pieces.keys() == stats.keys() == {a,d})
    first, second = pieces[a], pieces[d]
    _check({first["side"],second["side"]} == {"CW","AX"}
           and first["side"] == s["turn"]["active"] and first["at"] != second["at"]
           and first["physical"] != second["physical"])
    for uid in (a, d):
        p, u = pieces[uid], stats[uid]
        _check(_token(p["at"]) and _token(p["physical"]) and p["kind"] == "line"
               and p["size"] == "battalion" and p["combat"] is True and p["motor"] is False
               and p["over"] is False and type(p["on_route"]) is bool and p["parent"] == ""
               and p["assigned"] is None and p["trucks"] == {} and _whole(p["stack"]) == 1)
        strength = _whole(u["toe"], 1)
        _check(_whole(u["maximum"], strength) <= 2 * strength and type(u["morale"]) is int
               and type(u["ready"]) is list and len(u["ready"]) == 4
               and all(type(x) is int and x >= 0 for x in u["ready"]) and u["ready"][2] > 0)
        _whole(u["defense"])
        _whole(u["close"], 1)
    _check(stats[a]["morale"] == stats[d]["morale"])
    _check(s["config"]["spec"]["combat"]["certified"] is True)
    return pieces, stats


def _round(n, divisor):
    q, r = divmod(n, divisor)
    return q + int(r * 2 >= divisor)


def _difference(raw_a, raw_d, chart):
    """Scale the totals, then shift in printed columns using unscaled odds."""
    divisor = _whole(chart["divisor"], 1)
    odds = _whole(chart["ratio"], 2)
    step = _whole(chart["shift"], 1)
    scale = 1 if raw_a < divisor and raw_d < divisor else divisor
    x, y = _round(raw_a, scale), _round(raw_d, scale)
    delta = x - y
    adjustment = step * (int(raw_a // raw_d >= odds) - int(raw_d // raw_a >= odds))
    rows = chart["columns"]
    _check(type(rows) is list and len(rows) >= 2 and rows[0]["lo"] is None)
    column = None
    for i, row in enumerate(rows):
        lo, hi = row["lo"], row["hi"]
        if i:
            _check(type(lo) is int and lo == rows[i-1]["hi"] + 1)
        _check((hi is None and i == len(rows)-1)
               or (type(hi) is int and (lo is None or lo <= hi)))
        if (lo is None or lo <= delta) and (hi is None or delta <= hi):
            column = i
    if column is None:
        return None
    column = max(0, column + adjustment)
    if column >= len(rows):
        if rows[-1]["hi"] is not None:
            return None
        column = len(rows)-1
    row = rows[column]
    final = row["hi"] if row["hi"] is not None and row["hi"] < 0 else row["lo"]
    return dict(raw_a=raw_a, raw_d=raw_d, actual_a=x, actual_d=y, basic=delta,
                ratio=adjustment, size=0, morale=0, column=column, final=final)


def _chart_limits(chart):
    """Check the alphabet of the supplied chart, including unused dice values."""
    rates = chart["prisoners"]
    _check(type(rates) is list and 2 <= len(rates) <= 9 and all(_whole(v) <= 100 for v in rates))
    faces = len(rates)

    def pair(code):
        return all(1 <= v <= faces for v in divmod(_whole(code),10))

    _check(type(chart["loss"]) is list and chart["loss"] and type(chart["gaps"]) is list)
    for gap in chart["gaps"]:
        _check(type(gap) is list and len(gap) == 4)
        key, role, low, high = gap
        _check(type(key) is int and role in ("attack","defend")
               and pair(low) and pair(high) and low <= high)
    patch = chart["correction"]
    _check(_token(patch["id"]) and type(patch["column"]) is int
           and pair(patch["printed"]) and pair(patch["corrected"])
           and patch["printed"] < patch["corrected"])
    return faces


def _percentage(chart, row, role, rolls, faces):
    """Compare ordered dice pairs lexicographically, independently of their sum."""
    code = tuple(rolls)
    for lower, side, start, stop in chart["gaps"]:
        if (lower, side) == (row["lo"], role) and divmod(start,10) <= code <= divmod(stop,10):
            return "UNRESOLVED_CRT_GAP"
    patch = chart["correction"]
    if role == "defend" and row["lo"] == patch["column"]:
        if divmod(patch["printed"],10) <= code < divmod(patch["corrected"],10):
            return "UNRESOLVED_CRT_OVERLAP"
    ends, rates = [], []
    _check(type(row[role]) is list)
    for high, percent in zip(row[role], chart["loss"], strict=True):
        _check(_whole(percent) <= 100)
        if _whole(high):
            bound = divmod(high,10)
            _check(all(1 <= v <= faces for v in bound) and (not ends or bound > ends[-1]))
            ends.append(bound)
            rates.append(percent)
    _check(ends and ends[-1] == (faces,faces))
    return rates[bisect_left(ends, code)]


def _charge(rates, differential, a, d):
    upper, lower = _whole(rates["defend"], 1), _whole(rates["reduced"], 1)
    attack = _whole(rates["attack"], 1)
    threshold = rates["threshold"]
    _check(type(threshold) is int and type(rates["probe_worse_than"]) is int
           and threshold + 1 == rates["probe_worse_than"] < 0
           and _whole(rates["probe"],1) < attack and _whole(rates["under_barrage"],1) < attack
           and upper - lower == _whole(rates["refund"], 1) == _whole(rates["defend_probe"],1))
    return {a:attack, d:upper if differential > threshold else lower}


def _adjudicate(s, a, d, dice, steps):
    pieces, stats = _participants(s, a, d)
    contract = s["config"]["spec"]["combat"]
    chart = contract["tables"]["close"]
    faces = _chart_limits(chart)
    _check(type(dice) is list)
    orders = [[pieces[k]["side"], "ASSIGN", [k,0,stats[k]["toe"]]] for k in (a,d)]
    orders.extend([pieces[k]["side"], "ABSORB", [{}]] for k in (a,d))

    def blocked(reason):
        report = dict(phase="BLOCKED", commands=orders, reason=reason)
        return dict(report=report, losses={}, charges={}, engaged=False, reason=reason)

    power = {k:stats[k]["toe"] * stats[k]["close"] for k in (a,d)}
    diff = _difference(power[a], power[d], chart)
    if diff is None:
        _check(not dice)
        return blocked("UNRESOLVED_OVERRUN")
    _check(len(dice) == 4 and all(type(v) is int and 1 <= v <= faces for v in dice))
    row = chart["columns"][diff["column"]]
    attack, defense = dice[:2], dice[2:]
    p = _percentage(chart, row, "attack", attack, faces)
    if type(p) is str:
        return blocked(p)
    q = _percentage(chart, row, "defend", defense, faces)
    if type(q) is str:
        return blocked(q)
    _check(type(row["retreat"]) is list and len(row["retreat"]) == 3)
    for group in [row["engage"], row["capt_a"], row["capt_d"], *row["retreat"]]:
        _check(type(group) is list and all(_whole(v,2) <= 2 * faces for v in group)
               and len(group) == len(set(group)))
    withdrawals = sum(sum(defense) in group for group in row["retreat"])
    if withdrawals > 1:
        return blocked("UNRESOLVED_RETREAT")
    if withdrawals and steps is None:
        return blocked("UNRESOLVED_BC_RETREAT")
    distance = sum(n for n,group in enumerate(row["retreat"],1) if sum(defense) in group)
    extra = 0
    if steps is not None:
        _check(_whole(steps) <= distance and distance > 0)
        extra = (distance-steps)*_whole(chart["refused_percent"])
    if sum(attack) in row["capt_a"] or sum(defense) in row["capt_d"]:
        return blocked("UNRESOLVED_BC_CAPTIVES")
    if diff["final"] is None:
        return blocked("UNRESOLVED_BC_DEFENSE_COST")
    barrier = _whole(chart["overrun_start"], 1)
    threshold = _whole(chart["dp_percent"], 1)
    dp = _whole(chart["dp"], 1)
    _check(barrier <= len(chart["columns"]) and threshold <= 100)
    engaged = not withdrawals and sum(attack) in row["engage"]
    losses, penalty = {}, {}
    for k, percent in ((a,p), (d,q+extra)):
        committed = stats[k]["toe"]
        removed, remainder = divmod(committed * percent, 100)
        if remainder and (k == a or diff["column"] >= barrier):
            removed += 1
        if removed > committed:
            return blocked("UNRESOLVED_LOSS_CEILING")
        if removed == committed:
            return blocked("UNRESOLVED_BC_ELIMINATED")
        if committed - removed < (stats[k]["maximum"] + 1)//2:
            return blocked("UNRESOLVED_BC_SIZE")
        losses[k] = removed
        penalty[k] = dp if (100 * removed)//committed >= threshold else 0
    result = dict(loss_a=p, loss_d=q, capt_a=False, capt_d=False, engaged=engaged, retreat=distance)
    report = dict(phase="DONE", commands=orders, attacker=a, defender=d, active=pieces[a]["side"],
                  points={pieces[k]["side"]:power[k] for k in (a,d)}, result=result,
                  differential=diff, penalty=penalty)
    return dict(report=report, losses=losses, charges=_charge(contract["rates"],diff["final"],a,d),
                engaged=engaged, reason="")


def resolve(s, a, d, dice, *, steps=None):
    """Verify a BC duel, or recompute BT losses for a separately verified route."""
    try:
        return _adjudicate(s, a, d, dice, steps)
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError("BF_DUEL_SCHEMA") from exc
