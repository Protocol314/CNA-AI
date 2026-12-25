"""AI. Atomic marches of entire attached columns on directed terrain."""
from copy import deepcopy

from . import stacking, terrain
from .kernel import SIDES, canonical, integer, require, token

name = "AI/column-v1"


def _fit(s, at, **mode):
    land = s["cells"][at]
    r = s["rules"]
    return stacking.check(s["units"], at, r["terrain"][land][3], r["route_stack"],
                          r["company_max"], city=land == "city", **mode)


def _members(s):
    units = s["units"]
    origin = units[s["movers"][0]]["at"]
    require(set(s["movers"]) <= set(stacking.roots(units, origin)), "AI_PARENT")
    members = set(s["movers"])
    while True:
        more = {k for k, v in units.items() if v["parent"] in members} - members
        if not more:
            return sorted(members)
        members.update(more)


def opening(*, side, units, cells, movers, edges, rules, reach, reaction=False, vacated=None):
    s = deepcopy(dict(side=side, units=units, cells=cells, movers=movers, edges=edges, rules=rules,
                      reach=reach, reaction=reaction, vacated=vacated or [], done=False,
                      activated=[], moves=[]))
    s["start"] = deepcopy(units)
    validate(s)
    return s


def next_column(s, movers):
    require(s["done"], "AI_UNFINISHED")
    new = deepcopy(s | dict(done=False, movers=movers))
    validate(new)
    return new


def validate(s):
    require(s["side"] in SIDES and type(s["reaction"]) is type(s["done"]) is bool
            and integer(s["reach"], 1) and s["reach"] <= 12, "AI_PROFILE")
    require(s["movers"] and len(set(s["movers"])) == len(s["movers"])
            and set(s["movers"]) <= s["units"].keys(), "AI_COLUMN")
    require(all(len(e) == 5 and e[0] != e[1] and e[0] in s["cells"] and e[1] in s["cells"]
                and e[4] in terrain.WEATHER for e in s["edges"]) and
            len({tuple(e[:2]) for e in s["edges"]}) == len(s["edges"]), "AI_GRAPH")
    require(set(s["vacated"]) <= s["cells"].keys(), "AI_VACANCY")
    for k, u in s["units"].items():
        require(token(k) and u["side"] in SIDES and u["at"] in s["cells"]
                and integer(u["defense"]) and type(u["cohesion"]) is int and type(u["engaged"]) is bool
                and terrain.number(u["spent"]) <= terrain.number(u["cp"]), "AI_UNIT")
        terrain.number(u["bp"])
    for at in {u["at"] for u in s["units"].values()}:
        _fit(s, at)
    party = _members(s)
    require(all(s["units"][k]["side"] == s["side"] for k in party), "AI_SIDE")
    require(len(s["activated"]) == len(set(s["activated"])) and
            set(s["activated"]) <= s["units"].keys(), "AI_ORDER")
    if not s["done"]:
        require(not set(party).intersection(s["activated"]), "AI_ALREADY_MOVED")
    draft = s | {"units": deepcopy(s["start"]), "moves": [], "activated": []}
    for move in s["moves"]:
        draft.update(movers=move["roots"], done=False)
        apply(draft, s["side"], "MARCH" if move["steps"] else "HOLD",
              [move["steps"]], None)
    require(all(canonical(draft[k]) == canonical(s[k]) for k in ("units", "activated", "moves"))
            and (not s["done"] or s["moves"] and draft["movers"] == s["movers"]), "AI_HISTORY")


def _combat(s, u):
    return u["combat"] and u["kind"] not in ("convoy", "marker", "air") and (
        u["cohesion"] > s["rules"]["collapse"])


def _quote(s, unit, edge, way):
    a, b, obstacle, link, weather = edge
    return terrain.quote(s["rules"], unit["side"], unit["kind"], unit["motor"],
                         s["cells"][a], s["cells"][b], obstacle, link, way, weather)


def _projects(s, unit, edge):
    for way in dict.fromkeys(("", edge[3])):
        try:
            _quote(s, unit, edge, way)
            return True
        except ValueError as exc:
            if not str(exc).startswith("ILLEGAL_"):
                raise
    return False


def zones(s, side, at, exclude=(), *, covered=True):
    """Distinct enemy locations. Presence of the moving party never covers itself."""
    units = s["units"]
    if covered and any(v["at"] == at and v["side"] == side and k not in exclude and
                       _combat(s, v) for k, v in units.items()):
        return []
    locations = []
    for edge in s["edges"]:
        a, b, obstacle, _, _ = edge
        if b != at or obstacle in ("major", "lake", "sea", "cliff_up", "cliff_down"):
            continue
        owners = stacking._formations(units, a)
        group, points = [], 0
        for root in sorted(set(owners.values())):
            head = units[root]
            if head["side"] == side:
                continue
            fighters = [head] if _combat(s, head) else [
                units[k] for k, pid in owners.items() if pid == root and _combat(s, units[k])]
            if fighters:
                points += head["stack"]
                group.extend(fighters)
        if (not group or points <= s["rules"]["zoc_stack"]
                or sum(u["defense"] for u in group) < s["rules"]["zoc_strength"]):
            continue
        project = [_projects(s, u, edge) for u in group]
        require(all(project) or not any(project), "UNRESOLVED_MIXED_ZOC")
        if all(project):
            locations.append(a)
    return sorted(locations)


def _enter(s, party, edge, way, first):
    a, b = edge[:2]
    side, units = s["side"], s["units"]
    require(not any(u["side"] != side and u["at"] == b for u in units.values()), "ILLEGAL_OCCUPIED")
    old = zones(s, side, a, party)
    new = zones(s, side, b, party)
    if s["reaction"]:
        require(not new, "ILLEGAL_REACTION")
        require(all(units[k]["motor"] and not units[k]["engaged"] and
                    not units[k].get("zero_cpa", False) for k in party), "ILLEGAL_REACTOR")
    else:
        require(not (old and new) or first and b in s["vacated"], "ILLEGAL_CROSS_ZONE")
    for k in party:
        u = units[k]
        require(u["cohesion"] > s["rules"]["collapse"] and
                (not new or u["combat"]), "ILLEGAL_DISABLED")
        cp, bp = _quote(s, u, edge, way)
        if first and not s["reaction"] and (u["engaged"] or old or u.get("contact")):
            cp += terrain.number(s["rules"]["disengage" if u["engaged"] else "break_contact"])
        amount = terrain.number(u["spent"]) + cp
        require(amount <= terrain.number(u["cp"]), "ILLEGAL_BUDGET")
        u.update(at=b, on_route=way in ("road", "track"), engaged=False, spent=str(amount),
                 bp=str(terrain.number(u["bp"])+(0 if u["kind"] == "motorcycle" else bp)))
    _fit(s, b, transit=True)
    return bool(new)


def choices(s, actor):
    if s["done"] or s["side"] != actor:
        return
    party = _members(s)
    start = s["units"][party[0]]["at"]
    budget = 4096

    def visit(frame, at, path, seen):
        nonlocal budget
        for edge in frame["edges"]:
            dest = edge[1]
            if edge[0] != at or dest in seen:
                continue
            for way in dict.fromkeys(("", edge[3])):
                budget -= 1
                require(budget >= 0, "UNRESOLVED_AI_SEARCH_LIMIT")
                draft = frame | {"units": deepcopy(frame["units"])}
                try:
                    halt = _enter(draft, party, edge, way, not path)
                except ValueError as exc:
                    if not str(exc).startswith(("ILLEGAL_", "UNRESOLVED_")):
                        raise
                    continue
                extended = path + [[dest, way]]
                try:
                    _fit(draft, dest)
                except ValueError as exc:
                    if not str(exc).startswith("ILLEGAL_"):
                        raise
                else:
                    yield "MARCH", [extended]
                if not halt and len(extended) < s["reach"]:
                    yield from visit(draft, dest, extended, seen | {dest})

    yield from visit(s, start, [], {start})
    yield "HOLD", []


def apply(s, actor, op, args, roll):
    party = _members(s)
    at = s["units"][party[0]]["at"]
    steps = args[0] if op == "MARCH" else []
    require(len(steps) <= s["reach"] and len({at, *(x[0] for x in steps)}) == len(steps)+1,
            "AI_PATH")
    for i, (dest, way) in enumerate(steps):
        edge = next(e for e in s["edges"] if e[:2] == [at, dest])
        stop = _enter(s, party, edge, way, i == 0)
        require(not stop or i + 1 == len(steps), "AI_MANDATORY_STOP")
        at = dest
    _fit(s, at)
    s["activated"].extend(party)
    s["moves"].append(dict(roots=s["movers"], party=party, steps=steps))
    s["done"] = True


def observe(s, actor):
    return dict(done=s["done"], units={k: v for k, v in s["units"].items() if v["side"] == actor})
