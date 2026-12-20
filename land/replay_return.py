"""BF. Independent BC semantic replay for a single truck lot and normal leg.

Source approval and authentication of the repair receipt and rate table belong
to the caller. The receipt is never treated as a new source of vehicles.
"""
from fractions import Fraction
from math import ceil
import json

from .replay_audit import audit, _digest, _encode, _hash, _token


def _check(ok):
    if not ok:
        raise ValueError("BF_RETURN")


def _nat(value):
    return type(value) is int and value >= 0


def _rates(t):
    faces, lower = t["faces"], t["lower"]
    _check(_nat(faces) and 2 <= faces <= 9 and type(lower) is list and len(lower) > 1
           and all(map(_nat, lower)) and lower == sorted(set(lower)) and lower[0] == 0
           and type(t["bar"]["truck"]) is int and type(t["bar"]["recon"]) is int
           and _nat(t["hot"]) and t["hot"] > 0)
    bars = t["bar_range"]
    _check(type(bars) is list and len(bars) == 2 and all(type(n) is int for n in bars)
           and bars[0] <= bars[1] and type(t["rows"]) is list)
    codes = {10*i+j for i in range(1, faces+1) for j in range(1, faces+1)}
    matrix, used = [{} for _ in lower], set()
    for row in t["rows"]:
        _check(type(row) is list and len(row) == 2)
        rate, bands = row
        _check(_nat(rate) and rate <= 100 and rate not in used and type(bands) is list
               and len(bands) == len(lower))
        used.add(rate)
        for column, band in zip(matrix, bands):
            if band is None:
                continue
            _check(type(band) is list and len(band) == 2 and all(_nat(v) and v in codes for v in band)
                   and band[0] <= band[1])
            for code in codes:
                if band[0] <= code <= band[1]:
                    _check(code not in column)
                    column[code] = rate
    alt = t["alternate"]
    _check(all(set(col) == codes for col in matrix) and not any(matrix[0].values())
           and all(_nat(v) and v in used for v in (t["single_ignore"], alt["percent"]))
           and _token(alt["ratio"]))
    ratio = Fraction(alt["ratio"])
    _check(0 < ratio < 1 and str(ratio) == alt["ratio"])
    return matrix


def _opening(c):
    _check(type(c) is dict and set(c) == {"row","fuel","mount","allowance","chart",
                                           "nation","model","legs"})
    row = c["row"]
    counts = {"initial","required","ready","returned","broken","destroyed"}
    _check(type(row) is dict and set(row) == counts | {"at","parent","unit","side","cohesion"}
           and row["side"] in ("AX","CW") and _hash(row["parent"]) and type(row["cohesion"]) is int
           and all(_nat(row[k]) for k in counts) and row["required"] > 0
           and sum(row[k] for k in ("ready","returned","broken","destroyed")) == row["initial"]
           and all(_token(v) for v in (row["unit"],row["at"],c["nation"],c["model"]))
           and all(_nat(c[k]) for k in ("fuel","mount","allowance")) and c["allowance"] > 0)
    _check(type(c["legs"]) is list and len(c["legs"]) == 1)
    leg = c["legs"][0]
    _check(type(leg) is list and len(leg) == 5 and leg[0] == row["at"] and _token(leg[1])
           and leg[1] != leg[0] and _nat(leg[2]) and leg[2] and _nat(leg[3]) and leg[4] == "normal")
    r = row | dict(phase="III.C.1", origin=leg[0], links=[leg[:4]], parent_present=True,
                   designated=True, assigned=0, free=row["returned"], issued=0, mounted=False,
                   spent=0, bp=0, initial_fuel=c["fuel"], fuel=c["fuel"], mount_cost=c["mount"],
                   truck_cpa=c["allowance"])
    state = {"config":c, "seal":_digest(c), "return":r, "at":leg[0], "prior_site":leg[0],
             "status":"ORG", "checks":[], "totals":None}
    return state, _rates(c["chart"])


def _wear(s, draws, matrix):
    r, t = s["return"], s["config"]["chart"]
    s["bp"] = str(r["bp"])
    raw = sum(bound <= r["bp"] for bound in t["lower"]) - 1
    bar = t["bar"]["truck"]
    if raw == 0 or raw + bar <= 0:
        _check(not draws)
        return 0
    _check(all(d["faces"] == t["faces"] for d in draws))
    dice = [1 + d["raw"] % d["faces"] for d in draws if d["accepted"]]
    _check(len(dice) == 2)
    col = min(raw + bar, len(matrix)-1)
    rate = matrix[col][10*dice[0]+dice[1]]
    count = r["ready"]
    broken = (count*rate + 99)//100
    if count == 1 and rate == t["single_ignore"]:
        broken = 0
    elif rate == t["alternate"]["percent"]:
        _check(broken == ceil(count * Fraction(t["alternate"]["ratio"])))
    s["checks"].append(dict(family="truck", bar=bar, raw=raw, column=col, dice=dice,
                            percent=rate, broken=broken, choices=[{r["unit"]:broken}]))
    return broken


def _step(s, e, matrix):
    r = s["return"]
    op, args, draws = e["action"], e["args"], e["draws"]
    _check(e["actor"] == r["side"] and s["status"] != "CLOSED" and (op == "CHECK" or not draws))
    if op not in ("ASSIGN", "MOVE"):
        _check(not args)
    if r["phase"] == "III.C.1":
        if op == "ASSIGN":
            _check(not r["mounted"] and len(args) == 1 and _nat(args[0])
                   and 0 < args[0] <= min(r["free"], r["required"] - r["ready"]))
            r["assigned"] += args[0]
            r["free"] -= args[0]
            r["ready"] += args[0]
        elif op == "ISSUE":
            n = r["assigned"] - r["issued"]
            _check(0 < n <= r["fuel"])
            r.update(fuel=r["fuel"]-n, issued=r["assigned"])
        elif op == "MOUNT":
            _check(not r["mounted"] and r["ready"] >= r["required"]
                   and r["mount_cost"] <= r["truck_cpa"])
            r.update(mounted=True, spent=r["mount_cost"])
        else:
            _check(op == "END_ORG")
            r["phase"] = "III.G.1"
        return
    if op == "MOVE":
        _, dest, cp, bp = r["links"][0]
        _check(r["phase"] == "III.G.1" and args == [dest] and r["mounted"]
               and r["issued"] == r["assigned"] and r["spent"] + cp <= r["truck_cpa"])
        r.update(phase="III.G.2", at=dest, spent=r["spent"]+cp, bp=bp)
        s.update(status="CHECK", at=dest)
        return
    if op == "HOLD":
        _check(r["phase"] == "III.G.1")
        r["phase"], broken = "STOP", 0
    else:
        _check(op == "CHECK" and s["status"] == "CHECK" and r["phase"] == "III.G.2")
        broken = _wear(s, draws, matrix)
    totals = dict(ready=r["ready"]-broken, new=broken, free=r["free"],
                  old=r["broken"], destroyed=r["destroyed"])
    _check(sum(totals.values()) == r["initial"] and r["fuel"] + r["issued"] == r["initial_fuel"])
    s.update(status="CLOSED", totals=totals)


def review(bundle, *, expected):
    """Rebuild every after-state, accepting only completed single-leg receipts."""
    result = audit(bundle, expected=expected)
    data = json.loads(_encode(bundle))
    _check(_digest(data) == expected and data["domain"] == "BC/vehicle-return-v1")
    try:
        state, matrix = _opening(data["start"]["config"])
        _check(_encode(state) == _encode(data["start"]))
        for event in data["record"]["events"]:
            _step(state, event, matrix)
            _check(_digest(state) == event["after"])
        _check(state["status"] == "CLOSED" and _digest(state) == result["final"])
        return result | dict(status="CLOSED", moved=state["at"] != state["prior_site"],
                             breakdowns=state["totals"]["new"])
    except (KeyError, TypeError, IndexError, ZeroDivisionError) as exc:
        raise ValueError("BF_RETURN_SCHEMA") from exc
