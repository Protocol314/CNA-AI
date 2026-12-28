"""Independent check of one resolved follow-up assault in the P2-F corpus.

The caller authenticates the DECLARE checkpoint, journal, and secondary
readings. Only withdrawal distance and the distribution of losses are
owner decisions. Rebuild combat results and every account from scratch.
"""
from fractions import Fraction
from hashlib import sha256
from math import ceil, floor

import audit_e
from custody import digest


def _check(ok, code):
    if not ok:
        raise ValueError("AGAIN_" + code)


def _scope(raw, before):
    cursor = before["cursor"]
    seg = before["segment"]
    _check(before["hold"] == "RENEWAL_HANDOFF" and cursor["active"] == "AX"
           and cursor["node"] == "III.G.3" and cursor["cycle"] == 2
           and before["checked"] is True and not before["pending_marker"]
           and not any(seg[k] for k in ("pending", "stopped", "moved", "current")), "WINDOW")
    order, = before["orders"]
    h = order["target"]
    _check(h in ("h2", "h3", "h4", "h5") and
           order == dict(kind="ASSAULT", side="AX", target=h, units=["a"]), "ORDER")
    units = {u["key"]: u for u in seg["units"]}
    toe = before["toe"]
    _check(len(units) == len(seg["units"]) and units.keys() == toe.keys()
           and {"a", "b"} <= units.keys() <= {"a", "b", "b2", "g"}, "ROSTER")
    _check(raw["eligible"] == ["a"] and raw["guns"] == (["g"] if "g" in units else []),
           "ELIGIBILITY")
    defenders = sorted(k for k in units if k in ("b", "b2"))
    xy = {t["key"]: (t["q"], t["r"]) for t in raw["tiles"]}
    _check(all(t["land"] == "clear" and not t["mine"] and not t["rain"] for t in raw["tiles"])
           and all(xy[f"h{i}"] == (i, 0) for i in range(7)), "TERRAIN")
    x, y = xy[units["a"]["at"]]
    dx = x - xy[h][0]
    _check(max(abs(dx), abs(y), abs(dx+y)) == 1, "ADJACENCY")
    if "g" in units:
        _check(units["g"]["at"] == "bend" and units["a"]["at"] != "bend", "SUPPORT")
    for k, u in units.items():
        _check(u["side"] == ("CW" if k in defenders else "AX")
               and (k not in defenders or u["at"] == h and not u["motor"])
               and u["kind"] == "line" and u["combat"] is True and not u["account"]["training"]
               and not any(u[n] for n in ("engaged", "fighting", "building", "reserve",
                                           "parent", "assigned", "attached")), "CLASS")
        _check(type(toe[k]) is int and 0 < toe[k] <= raw["maximum"][k], "TOE")
        if k != "g":
            _check(toe[k] == u["defense"] and u["size"] in ("battalion", "brigade")
                   and (u["size"] != "brigade" or toe[k]*2 >= raw["maximum"][k]), "RATING")
    return h, units, defenders


def _roller(raw, cycle, rolls):
    seed = int(digest(["P2-F/close", raw["id"], raw["seed"], cycle])[:15], 16)
    prefix = b"CNA-AI/land-result/sha256-byte/v1\0" + seed.to_bytes(8, "big")
    index = 0

    def draw(label, count=2):
        nonlocal index
        start = index
        stream, dice = [], []
        while len(dice) < count:
            _check(len(stream) < 256, "DRAW_LIMIT")
            byte = sha256(prefix + index.to_bytes(8, "big")).digest()[0]
            stream.append(byte)
            index += 1
            q, r = divmod(byte, 6)
            if q < 256 // 6:
                dice.append(r+1)
        rolls.append(dict(label=label, index=start, raw=stream, faces=dice))
        return dice
    return draw


def _morale(row, faces, b):
    code = faces[0]*10 + faces[1]
    mod = next(value for lower, value in reversed(row) if lower <= code)
    _check(type(mod) is int, "MORALE_GAP")
    return min(b["max_morale"], max(b["min_morale"], mod))


def _pay(state, account, cp):
    start = Fraction(state["spent"])
    free = max(0, account["cpa"] - start)
    penalty = Fraction(max(0, cp-free))
    _check(penalty.denominator == 1, "FRACTIONAL_DP")
    state["spent"] = str(start + cp)
    state["cohesion"] -= int(penalty)


def _allocate(rows, units, defenders, result, overrun, steps, draw, b):
    _check(type(rows) is list and len(rows) <= 1+len(defenders), "LOSS_ROWS")
    previous = ""
    for row in rows:
        _check(type(row) is list and len(row) == 3, "ROW")
        key, lost, captured = row
        _check(type(key) is str and key > previous and (key == "a" or key in defenders)
               and type(lost) is type(captured) is int and 0 <= captured <= lost
               and 0 < lost < units[key]["toe"], "LOSS_CLAIM")
        previous = key
        units[key].update(lost=lost, captured=captured, toe=units[key]["toe"]-lost)

    rates = b["rates"]
    for side, keys, suffix in (("AX", ["a"], "a"), ("CW", defenders, "d")):
        total = sum(units[k]["toe"] + units[k]["lost"] for k in keys)
        pct = result["loss_" + suffix]
        if side == "CW":
            pct += rates["refusal"]*(result["retreat"] - steps)
        removed = (ceil if side == "AX" or overrun else floor)(Fraction(total*pct, 100))
        _check(sum(units[k]["lost"] for k in keys) == removed, "LOSS_TOTAL")
        taken = 0
        if result["capt_" + suffix]:
            die, = draw("CAPTURE_" + side, 1)
            taken = ceil(Fraction(removed*b["prisoners"][die-1], 100))
        _check(sum(units[k]["captured"] for k in keys) == taken, "CAPTURE_TOTAL")
        if removed*100 >= rates["dp_pct"]*total:
            for k in keys:
                units[k]["cohesion"] -= rates["dp"]


def _reconstruct(raw, before, record, second):
    target, roster, defenders = _scope(raw, before)
    b, prices = second["result"], second["combat"]["costs"]
    rules, toe = raw["movement"], before["toe"]
    accounts = {k: u["account"] for k, u in roster.items()}
    units = {k: dict(at=u["at"], spent=accounts[k]["spent"], cohesion=accounts[k]["cohesion"],
                     engaged=[], toe=toe[k], lost=0, captured=0) for k, u in roster.items()}
    # Attack costs can affect morale immediately. Require a single
    # defender row for both possible defense costs to avoid a circular quote.
    _pay(units["a"], accounts["a"], prices["attack"])
    _check(all(Fraction(accounts[k]["spent"])+prices["defend"] <= accounts[k]["cpa"]
               for k in defenders), "DEFENSE_CPA")
    level, = {units[k]["cohesion"] for k in defenders}
    rolls = []
    draw = _roller(raw, before["cursor"]["cycle"], rolls)
    ax = _morale(second["morale"][str(units["a"]["cohesion"])], draw("MORALE_AX"), b)
    cw = _morale(second["morale"][str(level)], draw("MORALE_CW"), b)
    battle = dict(units={k: u | {"maximum": raw["maximum"][k]} for k, u in roster.items()},
                  assignments=[[k, target, "CLOSE", toe[k]] for k in ["a", *defenders]])
    diff = audit_e._calc(b, battle, ax-cw)
    result = audit_e.result(b, diff["column"], draw("CLOSE_AX"), draw("CLOSE_CW"))
    _check(result is not None, "TABLE_GAP")
    costs = {"a": prices["attack"]}
    price = prices["reduced" if diff["final"] <= prices["threshold"] else "defend"]
    for k in defenders:
        costs[k] = price
        _pay(units[k], accounts[k], price)

    steps = record["steps"]
    _check(type(steps) is int and 0 <= steps <= result["retreat"], "DISTANCE")
    overrun = diff["column"] >= len(b["bands"])
    _allocate(record["losses"], units, defenders, result, overrun, steps, draw, b)
    if result["engaged"]:
        units["a"]["engaged"] = defenders
        for k in defenders:
            units[k]["engaged"] = ["a"]
    if steps:
        first = int(target[1:])
        foot, _, _, capacity = rules["terrain"]["clear"]
        _check(first+steps <= 6 and sum(roster[k]["stack"] for k in defenders) <= capacity,
               "RETREAT_LIMIT")
        for i in range(first+1, first+steps+1):
            dest = f"h{i}"
            _check(units["a"]["at"] != dest, "OCCUPIED")
            for k in defenders:
                _check(units[k]["cohesion"] > rules["collapse"] and accounts[k]["cpa"] > 0,
                       "EXIT")
                _pay(units[k], accounts[k], Fraction(foot))
                units[k]["at"] = dest
        units["a"]["cohesion"] = min(rules["bonus_limit"],
                                      units["a"]["cohesion"]+rules["vacate_gain"])
    return dict(rolls=rolls, differential=diff, result=result, steps=steps, losses=record["losses"],
                quotes=costs, units=units)


def verify(raw, before, record, second):
    """Verify all serialized outcome fields, rejecting unsupported branches."""
    try:
        _check(type(record) is dict, "RECORD")
        expected = _reconstruct(raw, before, record, second)
        _check(digest(expected) == digest(record), "MISMATCH")
        return True
    except (KeyError, TypeError, AttributeError, IndexError, ArithmeticError,
            StopIteration, RecursionError) as exc:
        raise ValueError("AGAIN_SCHEMA") from exc
