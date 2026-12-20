"""AN. Host-side candidate patrol detachments under Land §§16.1 and 16.2.

Supply the currently available counters, stocks and remaining point limits.
The host excludes control projected solely by the objective from the ZOC
input. If that exemption varies by objective, call with each projection and
retain only its matching target. No movement, expenditure or rolls occur here.
"""
from collections import defaultdict, deque

from .kernel import SIDES, integer, require, token


_PATROL = ("recon", "light", "motor")
_KINDS = _PATROL + ("line", "armor", "hq", "aa", "engineer", "truck", "dummy")
_MAX_PLANS = 4096
_MAX_ENTRIES = 65536


def _graph(cells, edges):
    require(type(cells) is dict and len(cells) <= 2048 and type(edges) is list
            and len(edges) <= 8192, "AN_GRAPH")
    graph = {}
    for h, info in cells.items():
        require(token(h) and type(info) is dict and integer(info.get("fuel"))
                and integer(info.get("ammo")) and type(info.get("bombed")) is bool
                and type(info.get("storm")) is bool, "AN_CELL")
        zoc = info.get("zoc")
        require(type(zoc) is list and all(side in SIDES for side in zoc)
                and len(zoc) == len(set(zoc)), "AN_CONTROL")
        graph[h] = {}
    for edge in edges:
        require(type(edge) is list and len(edge) == 3, "AN_EDGE")
        a, b, kinds = edge
        require(token(a) and token(b) and a in graph and b in graph and a != b
                and b not in graph[a], "AN_EDGE")
        require(type(kinds) is list and all(k in _KINDS for k in kinds)
                and len(kinds) == len(set(kinds)), "AN_PASSAGE")
        graph[a][b] = graph[b][a] = frozenset(kinds)
    return graph


def _sites(units, cells, active, cutoff):
    require(active in SIDES and type(units) is dict and len(units) <= 512, "AN_ROSTER")
    occupation, sources = {}, defaultdict(list)
    for uid, u in units.items():
        require(token(uid) and type(u) is dict and token(u.get("at")) and u["at"] in cells
                and u.get("side") in SIDES and u.get("kind") in _KINDS
                and integer(u.get("steps"), 1) and type(u.get("cohesion")) is int,
                "AN_UNIT")
        h = u["at"]
        require(occupation.setdefault(h, u["side"]) == u["side"], "AN_OCCUPATION")
        if (u["side"] == active and u["kind"] in _PATROL and not cells[h]["storm"]
                and u["cohesion"] > cutoff):
            sources[h].append(uid)
    enemy = {h for h, side in occupation.items() if side != active}
    return sources, enemy


def _reach(graph, source, needed, distance, targets, blocked):
    """A common path for all kinds from this origin. Only endpoints face weather."""
    queue = deque([(source, 0)])
    seen, reached = {source}, set()
    while queue:
        here, depth = queue.popleft()
        for dest, allowed in graph[here].items():
            if dest in seen or not needed <= allowed:
                continue
            seen.add(dest)
            if dest in targets:
                reached.add(dest)
            elif dest not in blocked and depth + 1 < distance:
                queue.append((dest, depth + 1))
    return reached


def plans(units, edges, cells, active, rules):
    """Return all single-target orders, including feasible multi-origin orders.

    The optional anti and close flags indicate prior disqualifying fighting
    in this stage. Bounds are development limits. Overflow blocks the menu.
    """
    require(type(rules) is dict and type(rules.get("cutoff")) is int
            and all(integer(rules.get(k), 1) for k in
                    ("range", "source_limit", "target_limit", "ammo", "fuel"))
            and all(type(rules.get(k, False)) is bool for k in ("anti", "close")),
            "AN_RULES")
    graph = _graph(cells, edges)
    sources, enemy = _sites(units, cells, active, rules["cutoff"])
    targets = {h for h in enemy if not cells[h]["storm"] and not cells[h]["bombed"]}
    if not targets or rules.get("anti") or rules.get("close"):
        return []
    other = "CW" if active == "AX" else "AX"
    blocked = enemy | {h for h, c in cells.items() if other in c["zoc"]}
    # Freeze prior origins while adding one origin. Counts from two separate
    # paths at the same source must never be merged by the cross product.
    menu = defaultdict(list)
    total = entries = 0
    for origin in sorted(sources):
        capacity = min(rules["source_limit"], rules["target_limit"],
                       *(cells[origin][k] // rules[k] for k in ("ammo", "fuel")))
        if not capacity:
            continue
        prior = {h: len(options) for h, options in menu.items()}
        reach = {}
        local = [(0, frozenset(), {})]
        for uid in sorted(sources[origin]):
            unit = units[uid]
            for used, kinds, partial in local.copy():
                if used == capacity:
                    continue
                group = kinds | {unit["kind"]}
                if group not in reach:
                    reach[group] = _reach(graph, origin, group, rules["range"], targets, blocked)
                if not reach[group]:
                    continue
                for n in range(1, min(capacity - used, unit["steps"]) + 1):
                    count = used + n
                    choice = partial | {uid: n}
                    local.append((count, group, choice))
                    for target in sorted(reach[group]):
                        options = menu[target]
                        for i in range(-1, prior.get(target, 0)):
                            prev, order = (0, {}) if i < 0 else options[i]
                            if prev + count > rules["target_limit"]:
                                continue
                            total += 1
                            entries += len(order) + len(choice)
                            require(total <= _MAX_PLANS and entries <= _MAX_ENTRIES,
                                    "UNRESOLVED_AN_PLAN_LIMIT")
                            options.append((prev + count, order | choice))
    return [[h, dict(items)] for h in sorted(menu)
            for items in sorted(sorted(order.items()) for _, order in menu[h])]
