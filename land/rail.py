"""AG, §§8.71-78. One CW rail window on a west-to-east line.

RAIL books one indivisible rider from its OS origin to its final destination.
All bookings in one direction share a single through train, irrespective of
submission order. Edge loads model intermediate pickups and drop-offs.
The host supplies the completed line and converts cargo to common load units.
"""
from collections import Counter
from copy import deepcopy

from .kernel import canonical, integer, require, token

name = "AG/rail-v1"
empty_at_start = ("done", "trips")


def _empty(line):
    return {direction: [0] * (len(line)-1) for direction in ("E", "W")}


def opening(line, closed, hostile, zones, cut, capacity, riders, limits):
    require(type(line) is list and type(riders) is dict
            and all(type(r) is dict and "at" in r for r in riders.values()), "AG_RAIL_INPUT")
    s = deepcopy(dict(line=line, closed=closed, hostile=hostile, zones=zones, cut=cut,
                      capacity=capacity, riders=riders, limits=limits, trips=[], done=False,
                      origins={k: r["at"] for k, r in riders.items()}, loads=_empty(line)))
    validate(s)
    return s


def _sections(s):
    """Only one connected section may be used per direction, even with empty legs."""
    line = s["line"]
    blocked = set(s["closed"] + s["hostile"] + s["zones"])
    last = max((line.index(h) for h in s["cut"]), default=-1)
    section, usable = 0, {}
    for i, h in enumerate(line):
        if i <= last or h in blocked:
            section += 1
        else:
            usable[h] = section
    return usable


def _travel(line, a, b):
    i, j = line.index(a), line.index(b)
    return ("E", range(i, j)) if i < j else ("W", range(j, i))


def validate(s):
    require(type(s) is dict and s.keys() == {"line","closed","hostile","zones","cut",
            "capacity","riders","limits","trips","done","origins","loads"}, "AG_RAIL_SCHEMA")
    line, riders, limits = s["line"], s["riders"], s["limits"]
    require(type(line) is list and len(line) >= 2 and all(token(h) for h in line)
            and len(set(line)) == len(line) and integer(s["capacity"], 1)
            and type(s["done"]) is bool, "AG_RAIL_LINE")
    for key in ("closed", "hostile", "zones", "cut"):
        points = s[key]
        require(type(points) is list and all(h in line for h in points)
                and len(points) == len(set(points)), "AG_RAIL_CLOSURE")
    require(type(limits) is dict and set(limits) == set(line)
            and all(integer(v) for v in limits.values()), "AG_RAIL_STATIONS")
    require(type(riders) is dict and type(s["origins"]) is dict
            and set(riders) == set(s["origins"]) and type(s["trips"]) is list, "AG_RAIL_LIST")
    locations = s["origins"].copy()
    stack = Counter()
    for uid, r in riders.items():
        require(token(uid) and type(r) is dict and r.get("kind") in ("UNIT", "CARGO")
                and r.get("side", "CW") == "CW" and r.get("at") in line
                and locations[uid] in line and token(r.get("start"))
                and integer(r.get("spent")) and integer(r.get("stack"), 1),
                "AG_RAIL_RIDER")
        stack[locations[uid]] += r["stack"]
    require(all(stack[h] <= limits[h] for h in line), "AG_RAIL_START_STACK")

    # Independent reconstruction also checks that booking history never
    # contains a second embarkation or a move through a disconnected span.
    loads, sections, used, train = _empty(line), _sections(s), set(), {}
    for args in s["trips"]:
        require(type(args) is list and len(args) == 2 and all(token(x) for x in args),
                "AG_RAIL_TRIP")
        uid, end = args
        require(uid in riders and uid not in used, "AG_RAIL_DUPLICATE")
        rider, origin = riders[uid], locations[uid]
        require(rider["start"] == origin and not rider["spent"] and origin != end
                and origin in sections and sections[origin] == sections.get(end), "AG_RAIL_PATH")
        direction, edges = _travel(line, origin, end)
        require(train.setdefault(direction, sections[origin]) == sections[origin], "AG_RAIL_TRAIN")
        for edge in edges:
            loads[direction][edge] += rider["stack"]
            require(loads[direction][edge] <= s["capacity"], "AG_RAIL_LOAD")
        stack[origin] -= rider["stack"]
        stack[end] += rider["stack"]
        require(stack[end] <= limits[end], "AG_RAIL_END_STACK")
        locations[uid] = end
        used.add(uid)
    require(canonical(loads) == canonical(s["loads"])
            and all(r["at"] == locations[k] for k, r in riders.items()), "AG_RAIL_BALANCE")


def choices(s, actor):
    if actor != "CW" or s["done"]:
        return
    line, sections = s["line"], _sections(s)
    used, train = set(), {}
    for uid, end in s["trips"]:
        origin = s["origins"][uid]
        direction, _ = _travel(line, origin, end)
        train[direction] = sections[origin]
        used.add(uid)
    stack = Counter()
    for r in s["riders"].values():
        stack[r["at"]] += r["stack"]
    for uid, r in sorted(s["riders"].items()):
        a, n = r["at"], r["stack"]
        if uid in used or r["spent"] or a != r["start"] or a not in sections:
            continue
        for b in line:
            if a == b or sections.get(b) != sections[a] or stack[b] + n > s["limits"][b]:
                continue
            direction, edges = _travel(line, a, b)
            if direction in train and train[direction] != sections[a]:
                continue
            if all(s["loads"][direction][i] + n <= s["capacity"] for i in edges):
                yield "RAIL", [uid, b]
    yield "END_RAIL", []


def apply(s, actor, op, args, roll):
    require((op, args) in choices(s, actor), "AG_RAIL_ORDER")
    if op == "END_RAIL":
        s["done"] = True
        return
    uid, end = args
    r = s["riders"][uid]
    direction, edges = _travel(s["line"], r["at"], end)
    for edge in edges:
        s["loads"][direction][edge] += r["stack"]
    r["at"] = end
    s["trips"].append([uid, end])


def observe(s, actor):
    if actor != "CW":
        return dict(done=s["done"])
    return deepcopy({k: s[k] for k in ("done", "line", "riders", "loads", "trips", "capacity")})
