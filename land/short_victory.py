"""BE. Host-side short-scenario end checks, §§60.8, 61.8, 62.8 and 63.9.

The host supplies the complete final ground roster and certified objectives,
exceptions and supply evidence. No route, duration, brigade equivalence or
place is inferred from an identifier. Ready vectors are stores and water in
weeks, then firing capacity and movement CP, consistently scaled by the host.
"""
from .kernel import SIDES, integer, token


_FIELDS = {
    "60.22": "areas goals",
    "60.23": "areas points",
    "61.2": "areas core bonus count",
    "62.2": "areas points need cutoffs",
    "63.91": "target zones",
    "63.92": "areas points need cutoffs",
}
_RANKS = ("TACTICAL", "DECISIVE", "STRATEGIC")


def _check(ok, cause):
    if not ok:
        raise ValueError("UNRESOLVED_BE_" + cause)


def _ids(values, *, empty=False):
    _check(type(values) is list and (empty or values) and all(map(token, values))
           and len(values) == len(set(values)), "IDS")
    return set(values)


def _vector(values, width):
    return type(values) is list and len(values) == width and all(integer(n) for n in values)


def _objectives(c):
    _check(type(c["goals"]) is list, "GOALS")
    ranks, used = set(), set()
    for g in c["goals"]:
        _check(type(g) is dict and set(g) == {"side", "level", "areas", "need", "route"}
               and g["side"] in SIDES and g["level"] in _RANKS and token(g["route"]),
               "GOAL")
        key = g["side"], g["level"]
        choices = _ids(g["areas"])
        _check(key not in ranks and integer(g["need"], 1) and g["need"] <= len(choices)
               and choices <= c["areas"].keys(), "GOAL")
        ranks.add(key)
        used.update(choices)
    _check(len(ranks) == len(SIDES)*len(_RANKS) and used == c["areas"].keys(), "GOAL_COVERAGE")


def validate(case, config):
    """Validate the host's input shape without authenticating any source table."""
    c = config
    _check(token(case) and case in _FIELDS and type(c) is dict and
           set(c) == {"complete", "sites", *_FIELDS[case].split()} and c["complete"] is True,
           "SCENARIO")
    sites = _ids(c["sites"])
    if case == "63.91":
        _check(type(c["zones"]) is dict and set(c["zones"]) == set(SIDES), "ZONES")
        a, d = (_ids(c["zones"][side]) for side in SIDES)
        _check(not a & d and a | d <= sites and _ids(c["target"]) <= a, "REGION")
        return
    _check(type(c["areas"]) is dict and c["areas"], "AREAS")
    used = set()
    for key, group in c["areas"].items():
        cells = _ids(group)
        _check(token(key) and cells <= sites and not used & cells, "LOCATION")
        used.update(cells)
    if case == "60.22":
        _objectives(c)
        return
    if case == "61.2":
        core, bonus = _ids(c["core"]), _ids(c["bonus"])
        _check(len(core) == 3 and not core & bonus and core | bonus == c["areas"].keys()
               and integer(c["count"], 1) and c["count"] <= len(bonus), "CONTROL")
        return
    points = c["points"]
    _check(type(points) is dict and points.keys() == c["areas"].keys()
           and all(integer(v, 1) if case == "63.92" else _vector(v, 2) for v in points.values()),
           "POINTS")
    if case in ("62.2", "63.92"):
        need, cutoffs = c["need"], c["cutoffs"]
        unused = 3 if case == "62.2" else 1
        _check(_vector(need, 4) and all((n == 0) == (i == unused) for i,n in enumerate(need))
               and _vector(cutoffs, 2) and 0 < cutoffs[0] < cutoffs[1], "THRESHOLDS")


def _occupants(case, c, units):
    _check(type(units) is dict, "ROSTER")
    by_site = {site: [] for site in c["sites"]}
    routes = {g["route"] for g in c.get("goals", [])} if case == "60.22" else {"line", "point"}
    for uid, u in units.items():
        _check(token(uid) and type(u) is dict and token(u.get("site")) and u["site"] in by_site
               and u.get("side") in SIDES and type(u.get("combat")) is bool
               and integer(u.get("toe"), int(u["combat"])) and "ready" in u
               and (u["ready"] is None or _vector(u["ready"], 4)), "UNIT")
        here = by_site[u["site"]]
        _check(not here or here[0]["side"] == u["side"], "MIXED")
        here.append(u)
        if case in ("60.22", "60.23") and u["combat"]:
            tags = _ids(u.get("supply"), empty=True)
            _check(tags <= routes and (case != "60.23" or "point" not in tags
                   or "line" in tags), "ROUTE")
        if case == "63.91":
            _check(type(u.get("brigade")) is bool and type(u.get("exempt")) is bool
                   and (not u["brigade"] or u["toe"] > 0)
                   and (not u["exempt"] or u["side"] == "CW"), "EXCEPTION")
    return by_site


def _ready(u, need):
    _check(u["ready"] is not None, "SUPPLY")
    return all(actual >= minimum for actual, minimum in zip(u["ready"], need, strict=True))


def _control(case, c, board):
    """One award per location, including locations with a joint-hex condition."""
    held = {}
    for key, cells in sorted(c["areas"].items()):
        present = [u for site in cells for u in board[site]]
        fighters = [u for u in present if u["combat"]]
        sides = {u["side"] for u in fighters}
        _check(len(sides) <= 1, "CONTESTED")
        side = next(iter(sides), None)
        if case == "61.2":
            _check(not present or fighters, "OCCUPATION")
        elif case == "60.23":
            if not any("point" in u["supply"] for u in fighters):
                side = None
        elif case == "62.2":
            supplied = {u["site"] for u in fighters if _ready(u, c["need"])}
            if supplied != set(cells):
                side = None
        elif case == "63.92":
            if side != "AX" or not all([_ready(u, c["need"]) for u in fighters]):
                side = None
            else:
                # If including support would change the fuel test, resolving
                # the scope of the rule requires evidence outside this slice.
                _check(all(u["side"] == side and u["ready"] is not None and
                           u["ready"][3] >= c["need"][3] for u in present), "FUEL_SCOPE")
        held[key] = side
    return held


def _goals(c, board, held):
    ranks, qualified = {}, dict.fromkeys(held)
    for g in c["goals"]:
        matched = [k for k in g["areas"] if held[k] == g["side"] and any(
            u["combat"] and g["route"] in u["supply"]
            for site in c["areas"][k] for u in board[site])]
        qualified.update(dict.fromkeys(matched, g["side"]))
        if len(matched) >= g["need"]:
            side = g["side"]
            ranks[side] = max(ranks.get(side, -1), _RANKS.index(g["level"]))
    _check(ranks, "NO_OBJECTIVE")
    _check(len(ranks) == 1, "SIMULTANEOUS")
    side = next(iter(ranks))
    return side, _RANKS[ranks[side]], qualified


def _core(c, held):
    main, second, third = (held[k] for k in c["core"])
    _check(main is not None, "NO_HOLDER")
    bonus = sum(held[k] == main for k in c["bonus"]) >= c["count"]
    if main == "AX":
        # The opening holder test and the fallback sentence can disagree.
        _check(second == main, "CONFLICTING_CLAIMS")
        return main, "STRATEGIC" if third == main and bonus else "DECISIVE"
    if second == third == main:
        _check(bonus, "CONTROL_EXTENT")
        return main, "SMASHING"
    return main, "VICTORY"


def _greater(points):
    _check(points["AX"] != points["CW"], "TIE")
    return max(SIDES, key=points.get)


def _last(c, units):
    totals = dict.fromkeys(SIDES, 0)
    for u in units.values():
        if u["site"] in c["zones"][u["side"]] and not u["exempt"]:
            totals[u["side"]] += u["toe"]
    if any(u["side"] == "AX" and u["brigade"] and u["site"] in c["target"]
           for u in units.values()):
        return "AX", "STRATEGIC", None
    return _greater(totals), "TACTICAL", totals


def _score(case, c, held, units):
    points = dict.fromkeys(SIDES, 0)
    for key, side in held.items():
        if side:
            row = c["points"][key]
            points[side] += row if case == "63.92" else row[SIDES.index(side)]
    if case == "60.23":
        if not any(u["side"] == "AX" and u["combat"] and "line" in u["supply"]
                   for u in units.values()):
            return "CW", "STRATEGIC", points
        return _greater(points), "VICTORY", points
    gap = abs(points["AX"] - points["CW"])
    if not gap:
        return ("CW", "VICTORY", points) if case == "63.92" else (None, "DRAW", points)
    levels = ("MARGINAL", "SUBSTANTIVE", "STRATEGIC") if case == "63.92" else _RANKS
    return _greater(points), levels[sum(gap >= cut for cut in c["cutoffs"])], points


def evaluate(case, config, units):
    """Evaluate the certified end snapshot without advancing the scenario."""
    validate(case, config)
    board = _occupants(case, config, units)
    held, points = {}, None
    if case == "63.91":
        side, level, points = _last(config, units)
    else:
        held = _control(case, config, board)
        if case == "60.22":
            side, level, held = _goals(config, board, held)
        elif case == "61.2":
            side, level = _core(config, held)
        else:
            side, level, points = _score(case, config, held, units)
    return dict(case=case, winner=side, level=level, points=points, awards=held, strict=False)
