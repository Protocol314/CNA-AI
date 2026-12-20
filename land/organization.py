"""AO. One authorized organization, movement or other attachment window.

The supplied chart is scoped to the current date, nationality and formation.
Explicit substitution slots and exchanges are host-certified exceptions.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from fractions import Fraction
from . import accounts, hierarchy
from .kernel import SIDES, canonical, integer, require, token

name = "AO/organization-v1"


def opening(units, caps, rules, *, actor, clock, window, substitutes=None, exchanges=None):
    s = dict(units=units, caps=caps, rules=rules, actor=actor, clock=clock, window=window,
             substitutes=[] if substitutes is None else substitutes,
             exchanges=[] if exchanges is None else exchanges,
             stopped=[], events=[], used=[], serial=0, done=False)
    validate(s)
    return s


def _limits(counts, allowed):
    return all(n <= allowed.get(k, 0) for k, n in counts.items())


def capacity(units, caps, substitutes):
    """Count assigned vacancies separately from additional attached units."""
    hierarchy.validate(units)
    require(units.keys() == caps.keys() and type(substitutes) is list, "AO_COVERAGE")
    assignments, extras, grades = defaultdict(Counter), defaultdict(list), {}
    by_parent = defaultdict(list)
    for k, u in units.items():
        require(token(u["kind"]), "AO_KIND")
        if u["level"] != "division":
            require(grades.setdefault(u["kind"], u["level"]) == u["level"],
                    "UNRESOLVED_AO_AMBIGUOUS_SLOT")
        if u["assigned"] is not None:
            assignments[u["assigned"]][u["kind"]] += 1
        if u["attached"] is not None:
            by_parent[u["attached"]].append(k)
    for row in substitutes:
        require(type(row) is list and len(row) == 2 and all(token(k) for k in row), "AO_SLOT")
        child, parent = row
        require(child in units and parent in units and units[child]["attached"] == parent
                and units[child]["assigned"] != parent, "AO_REPLACEMENT")
        assignments[parent][units[child]["kind"]] += 1
    require(len(set(map(tuple, substitutes))) == len(substitutes), "AO_DUPLICATE")
    for parent, cap in caps.items():
        require(integer(cap["total"]) and all(type(cap[t]) is dict and
                all(token(k) and integer(v) for k, v in cap[t].items())
                for t in ("slots", "extra")), "AO_TABLE")
        require(_limits(assignments[parent], cap["slots"]), "AO_SLOTS")
        stack = [parent]
        while stack:
            p = stack.pop()
            for k in by_parent[p]:
                if [k, p] in substitutes:
                    continue
                if units[k]["assigned"] != p:
                    extras[parent].append(k)
                stack.append(k)
        counts = Counter(units[k]["kind"] for k in extras[parent])
        require(_limits(counts, cap["extra"]), "AO_EXTRA")
        free = cap.get("companies", 0)
        require(integer(free), "AO_COMPANIES")
        exempt = sum(units[k]["level"] == "company" and units[k].get("shell") is False
                     for k in extras[parent])
        require(len(extras[parent])-min(free, exempt) <= cap["total"], "AO_TOTAL")
    return {k:dict(assigned=dict(assignments[k]), extra=sorted(extras[k])) for k in units}


def _account(u):
    return accounts._points["Account"](u["cpa"], u["cohesion"], accounts._cost(u["spent"]), u["training"])


def dissolve(units, removed, time, *, confirmed):
    """Host-only §19.22–23 roster boundary. No replacement HQ is inferred."""
    hierarchy.validate(units)
    require(confirmed is True, "UNRESOLVED_AO_DISSOLUTION")
    require(type(removed) is list and removed and all(k in units for k in removed)
            and len(set(removed)) == len(removed), "AO_REMOVALS")
    events = []
    for k, u in sorted(units.items()):
        for relation in ("assigned", "attached"):
            link = u[relation]
            if link is not None and (link in removed or k in removed):
                events.append(dict(time=time, unit=k, relation=relation, before=link, after=None))
    after = hierarchy.snapshot(units, events, time)
    survivors = {k:v for k, v in after.items() if k not in removed}
    hierarchy.validate(survivors)
    return dict(units=survivors, retired={k:deepcopy(units[k]) for k in removed}, events=events)


def validate(s):
    c, r = s["clock"], s["rules"]
    require(type(c) is list and len(c) == 3 and all(integer(n, 1) for n in c)
            and c[0] <= 111 and c[1] <= 3 and s["actor"] in SIDES
            and s["window"] in ("ORG", "MOVE", "OTHER"), "AO_TIME")
    require(type(r["attach"]) is list and len(r["attach"]) == 2
            and all(integer(n, 1) for n in r["attach"]+[r["detach"]]), "AO_RATES")
    capacity(s["units"], s["caps"], s["substitutes"])
    for u in s["units"].values():
        accounts._points["allowance"](_account(u), r)
    seen = set()
    for pair in s["exchanges"]:
        require(type(pair) is list and len(pair) == 2 and pair[0] != pair[1]
                and all(token(k) and k in s["units"] and s["units"][k]["side"] == "CW"
                        for k in pair) and frozenset(pair) not in seen, "AO_EXCHANGE")
        seen.add(frozenset(pair))


def validate_initial(s):
    expected = opening(**{k:s[k] for k in ("units", "caps", "rules", "actor", "clock",
                                           "window", "substitutes", "exchanges")})
    require(canonical(s) == canonical(expected), "AO_USE_REPLAY")


def _price(s, key, cost):
    u = s["units"][key]
    acc = _account(u)
    require(not acc.training and not accounts._points["incapacitated"](acc, s["rules"]),
            "AO_INACTIVE")
    charged = accounts._points["spend"](acc, Fraction(cost), s["rules"], movement=False)
    u.update(spent=str(charged.spent), cohesion=charged.cohesion)


def _post(s, op, args):
    units = s["units"]
    s["serial"] += 1
    s["used"].append([op, args])
    k = args[0]
    u = units[k]

    def link(child, role, parent):
        before = units[child][role]
        require(parent != before, "AO_UNCHANGED")
        s["events"].append(dict(time=s["clock"]+[s["serial"]], unit=child,
                                relation=role, before=before, after=parent))
        units[child][role] = parent

    if op == "EXCHANGE":
        other = args[1]
        a, b = u["assigned"], units[other]["assigned"]
        require(a and b and a != b and all(units[m]["level"] == "brigade" for m in (a, b))
                and all(units[m]["level"] == "battalion" for m in args), "AO_SWAP")
        link(k, "assigned", b)
        link(other, "assigned", a)
    elif op == "ASSIGN":
        link(k, "assigned", args[1])
        if [k, args[1]] in s["substitutes"]:
            s["substitutes"].remove([k, args[1]])
    else:
        attaching = op == "ATTACH"
        parent = args[1] if attaching else u["attached"]
        cost = s["rules"]["attach"][int(u["assigned"] != parent)] if attaching else s["rules"]["detach"]
        _price(s, parent, cost)
        _price(s, k, cost)
        if [k, parent] in s["substitutes"]:
            s["substitutes"].remove([k, parent])
        link(k, "attached", parent if attaching else None)
        if op == "SEPARATE":
            s["stopped"].append(args[1])
    capacity(units, s["caps"], s["substitutes"])


def _proposals(s, own):
    window = s["window"]
    if window == "ORG":
        for pair in s["exchanges"]:
            if set(pair) <= own:
                yield "EXCHANGE", pair
    for k in sorted(own):
        u = s["units"][k]
        p = u["attached"]
        if p is None:
            for parent in sorted(own-{k}):
                if s["units"][parent]["at"] == u["at"] and (parent == u["assigned"] or window == "ORG"):
                    yield "ATTACH", [k, parent]
        elif p in own:
            if window == "ORG" and u["assigned"] is None and not u.get("fixed", False):
                yield "ASSIGN", [k, p]
            if window == "MOVE" and p != u["assigned"]:
                for stopped in (k, p):
                    yield "SEPARATE", [k, stopped]
            elif window == "ORG" or p == u["assigned"]:
                yield "DETACH", [k]


def choices(s, actor):
    if s["done"] or actor != s["actor"]:
        return
    own = {k for k,v in s["units"].items() if v["side"] == actor} - set(s["stopped"])
    for op, args in _proposals(s, own):
        if [op, args] in s["used"]:
            continue
        try:
            _post(deepcopy(s), op, args)
        except ValueError:
            continue
        yield op, args
    yield "END", []


def observe(s, actor):
    return dict(clock=s["clock"], window=s["window"], done=s["done"],
                units={k:v for k,v in s["units"].items() if v["side"] == actor})


def apply(s, actor, op, args, roll):
    if op == "END":
        s["done"] = True
    else:
        _post(s, op, args)
