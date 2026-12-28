"""Read-only verification of the P2-B movement ledger.

The caller supplies adjudicated path charges and surrender IDs. This audit
checks the accounting consequences, not the map or surrender adjudication.
"""
from fractions import Fraction


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _quantity(value):
    _require(type(value) is str, "expected a fraction string")
    number = Fraction(value)
    _require(number >= 0 and str(number) == value, "noncanonical charge or balance")
    return number


def _identifier(value):
    _require(type(value) is str and value, "missing identifier")
    return value


def _within_limit(u, rules, factor):
    if not u["motor"] and u["cpa"] <= rules["nonmotor_max"]:
        _require(u["voluntary"] <= u["cpa"] * factor, "voluntary limit exceeded")


def _balances(units, rules, factor):
    _require(type(units) is dict, "invalid roster")
    result = {}
    for key, record in units.items():
        _identifier(key)
        _require(type(record) is dict, "invalid unit")
        u = {field: record[field] for field in
             ("cpa", "cohesion", "training", "motor", "side", "at")}
        _require(type(u["cpa"]) is int and u["cpa"] >= 0, "invalid allowance")
        _require(type(u["cohesion"]) is int and u["cohesion"] <= rules["bonus_limit"],
                 "invalid cohesion")
        _require(type(u["training"]) is bool and type(u["motor"]) is bool,
                 "invalid unit flags")
        _require(u["side"] in ("AX", "CW"), "invalid side")
        _identifier(u["at"])
        for field in ("spent", "voluntary", "breakdown"):
            u[field] = _quantity(record[field])
        _require(u["motor"] or not u["breakdown"], "nonmotor breakdown balance")
        _require(u["voluntary"] <= u["spent"], "voluntary exceeds total")
        _require(u["spent"] <= u["cpa"] or u["spent"].denominator == 1,
                 "UNRESOLVED fractional excess")
        _within_limit(u, rules, factor)
        result[key] = u
    return result


def _rail(event, ledger, rules, railed):
    _require(event["actor"] == "CW" and not event["closed"] and not event["lost"],
             "invalid rail event")
    args = event["args"]
    _require(type(args) is dict, "invalid rail arguments")
    riders, path = args["units"], args["path"]
    _require(type(riders) is list and riders and type(path) is list and path,
             "missing rail passengers or route")
    for location in path:
        _identifier(location)
    for uid in riders:
        u = ledger[_identifier(uid)]
        _require(uid not in railed, "duplicate rail passenger in stage")
        _require(u["side"] == event["actor"] and not u["spent"], "ineligible rider")
        _require(u["cohesion"] > rules["collapse"], "rail after collapse")
        _require(u["cpa"] > 0 and not u["training"] and u["cohesion"] >= 0, "UNRESOLVED rail recovery")
        _require(u["at"] != path[-1], "stationary rail trip")
        u["at"] = path[-1]
        railed.add(uid)


def _spend(u, cp, rules):
    _require(u["cpa"] > 0, "no movement allowance")
    _require(u["cohesion"] > rules["collapse"], "expenditure after collapse")
    _require(cp > 0, "missing charge")
    available = max(0, u["cpa"] - u["spent"])
    penalty = max(Fraction(), cp - available)
    _require(penalty.denominator == 1, "UNRESOLVED fractional excess")
    u["cohesion"] -= int(penalty)
    u["spent"] += cp


def _detach(entry, mover, ledger, rules):
    _require(type(entry) is dict and _identifier(entry["unit"]) == mover,
             "wrong detaching unit")
    parent = _identifier(entry["parent"])
    _require(parent != mover, "self detachment")
    child, formation = ledger[mover], ledger[parent]
    _require(child["side"] == formation["side"] and child["at"] == formation["at"],
             "incompatible formation")
    rate = rules["detach"]
    if type(rate) is not int:
        rate = _quantity(rate)
    cp = _quantity(entry["cp"])
    _require(cp == rate, "incorrect detachment charge")
    _spend(formation, cp, rules)
    _spend(child, cp, rules)


def _post(event, ledger, rules, factor, railed):
    action = _identifier(event["action"])
    detachment = event.get("detachment")
    _require(detachment is None or action == "REACT", "unexpected detachment")
    charges = event["costs"]
    _require(type(charges) is list, "invalid charges")
    if action == "MOVE":
        _require(len(charges) == 1, "move needs one charge")
    elif action == "REACT":
        _require(charges, "reaction path missing")
    else:
        _require(not charges, "unexpected movement charge")
        if action == "RAIL":
            _rail(event, ledger, rules, railed)
        return

    mover = _identifier(charges[0]["unit"])
    u = ledger[mover]
    _require(u["side"] == event["actor"], "wrong actor")
    _require(action != "REACT" or u["motor"], "nonmotor reaction")
    if detachment is not None:
        _detach(detachment, mover, ledger, rules)
    for charge in charges:
        _require(charge["unit"] == mover, "mixed movers")
        _require(u["at"] == charge["origin"], "discontinuous path")
        destination = _identifier(charge["to"])
        _require(destination != u["at"], "stationary step")
        cp = _quantity(charge["cp"])
        bp = _quantity(charge["bp"])
        _require(u["motor"] or not bp, "nonmotor breakdown charge")
        _spend(u, cp, rules)
        u["breakdown"] += bp
        if action == "MOVE":
            u["voluntary"] += cp
            _within_limit(u, rules, factor)
        u["at"] = destination


def _close(ledger, rules):
    for u in ledger.values():
        if not u["spent"] and not u["training"] and u["cohesion"] < 0:
            u["cohesion"] = min(0, u["cohesion"] + rules["idle_gain"])
        for field in ("spent", "voluntary", "breakdown"):
            u[field] = Fraction()


def check_accounts(events: list[dict], rules: dict) -> None:
    """Raise ValueError on the first invalid ledger entry, without editing input."""
    index = -1
    try:
        _require(type(events) is list and events and type(rules) is dict, "invalid inputs")
        for field in ("bonus_limit", "collapse", "idle_gain", "nonmotor_max"):
            _require(type(rules[field]) is int, "invalid rule type")
        _require(rules["collapse"] < 0 <= rules["bonus_limit"]
                 and rules["idle_gain"] >= 0 and rules["nonmotor_max"] >= 0,
                 "invalid rule limits")
        factor = _quantity(rules["voluntary_factor"])
        _require(factor > 0, "invalid voluntary multiplier")
        previous = None
        railed = set()
        for index, event in enumerate(events):
            _require(type(event) is dict and type(event["closed"]) is bool,
                     "invalid event")
            before = event["before_units"]
            _require(previous is None or previous == before, "snapshot discontinuity")
            ledger = _balances(before, rules, factor)
            _post(event, ledger, rules, factor, railed)
            _require(type(event["lost"]) is list, "invalid losses")
            for uid in event["lost"]:
                _require(_identifier(uid) in ledger, "absent or duplicate loss")
                del ledger[uid]
            if event["closed"]:
                _close(ledger, rules)
                railed.clear()
            previous = event["after_units"]
            _require(ledger == _balances(previous, rules, factor), "balance mismatch")
    except (KeyError, TypeError, ZeroDivisionError, ValueError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "malformed ledger"
        raise ValueError(f"event {index}: {reason}") from exc

