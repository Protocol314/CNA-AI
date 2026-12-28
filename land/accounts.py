"""AJ. Exact, individual OS accounts under a hierarchy of formation IDs.

Internal nodes are labels, not additional counters to bill. A summary is a
read-only view. Charging never replaces a leaf's own CPA by the group minimum.
"""
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import runpy

from .kernel import SIDES, integer, require, token


_BASE = Path(__file__).resolve().parents[1] / "archive/p2" / "p2-b/points.py"
require(sha256(_BASE.read_bytes()).hexdigest() ==
        "a150a313d0dc9c18ec7186da98952aa4cbf411fab38008dd0a51a4f169006ef2", "AJ_POINTS_PIN")
_points = runpy.run_path(str(_BASE))


def _cost(value):
    require(token(value), "AJ_AMOUNT")
    try:
        n = Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("AJ_AMOUNT") from exc
    require(n >= 0 and str(n) == value, "AJ_AMOUNT")
    return n


def _tree(units):
    require(type(units) is dict and units, "AJ_ROSTER")
    children = {k: [] for k in units}
    order = []
    for k, u in units.items():
        require(token(k) and type(u) is dict and u.get("side") in SIDES and "parent" in u,
                "AJ_NODE")
        p = u["parent"]
        if p is None:
            order.append(k)
        else:
            require(token(p) and p in units and type(units[p]) is dict
                    and units[p].get("side") == u["side"], "AJ_PARENT")
            children[p].append(k)
    # Every node has exactly one incoming edge, except the roots. Any node
    # unreachable from all roots belongs to a cycle or descends from one.
    for k in order:
        order.extend(children[k])
    require(len(order) == len(units), "AJ_CYCLE")
    return children, order


def _leaves(children, root):
    require(token(root) and root in children, "AJ_ROOT")
    pending, result = [root], []
    while pending:
        k = pending.pop()
        if children[k]:
            pending.extend(children[k])
        else:
            result.append(k)
    return sorted(result)


def leaves(units, root):
    return _leaves(_tree(units)[0], root)


def _accounts(units, rules):
    children, order = _tree(units)
    accounts = {}
    for k, u in units.items():
        require(integer(u.get("size")) and integer(u.get("cpa"))
                and type(u.get("cohesion")) is int and type(u.get("training")) is bool
                and "transport" in u and (u["transport"] is None or integer(u["transport"], 1)),
                "AJ_UNIT")
        spent = _cost(u.get("spent"))
        account = _points["Account"](u["cpa"], u["cohesion"], spent, u["training"])
        cpa = _points["allowance"](account, rules, transport_cpa=u["transport"])
        if children[k]:
            continue
        require(cpa > 0, "UNRESOLVED_ZERO_CPA")
        require(spent <= cpa or spent.denominator == 1, "UNRESOLVED_FRACTIONAL_DP")
        accounts[k] = _points["Account"](cpa, u["cohesion"], spent, u["training"])
    return children, order, accounts


def validate(units, rules):
    _accounts(units, rules)


def summary(units, root, rules):
    children, order, accounts = _accounts(units, rules)
    keys = _leaves(children, root)
    # Ignore unavailable summaries of unrelated formations.
    levels = {k: accounts[k].cohesion for k in keys}
    for k in reversed(order):
        if k not in levels:
            continue
        if k == root:
            break
        p = units[k]["parent"]
        if p not in levels:
            levels[p] = _points["aggregate"]((units[c]["size"], levels[c]) for c in children[p])
    return dict(cpa=min(accounts[k].cpa for k in keys), cohesion=levels[root],
                spent=str(max(accounts[k].spent for k in keys)))


def charge(units, root, rules, activity, cost, *, reserve=0, penalty=0):
    """Apply the host's exact quote once to each participating leaf."""
    require(activity in ("MOVE", "ATTACK", "DEFEND") and integer(reserve) and reserve <= 2
            and integer(penalty), "AJ_CHARGE")
    price = _cost(cost)
    children, _, accounts = _accounts(units, rules)
    keys = _leaves(children, root)
    if reserve:
        limit = min(accounts[k].cpa for k in keys) // reserve
        require(max(accounts[k].spent for k in keys) + price <= limit, "ILLEGAL_RESERVE_LIMIT")
    # Distinct counter IDs may have been created from a single host template.
    result = {k: deepcopy(row) for k, row in units.items()}
    for k in keys:
        account = accounts[k]
        _points["validate_activity"](account, rules, activity)
        posted = _points["spend"](account, price, rules, movement=activity == "MOVE")
        result[k].update(spent=str(posted.spent), cohesion=posted.cohesion - penalty)
    return result


def close(units, rules):
    """Close both sides together. Training suppresses only idle recovery."""
    _, _, accounts = _accounts(units, rules)
    result = {k: deepcopy(row) for k, row in units.items()}
    for k, account in accounts.items():
        end = _points["close"](account, rules)
        result[k].update(spent=str(end.spent), cohesion=end.cohesion)
    return result
