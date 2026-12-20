"""AW. Bounded, explicitly connected land sites for DEV-LAND.

The host authenticates and approves two independent readings. Coordinates are
sheet-local axial integers, never inferred from printed numbers. Matching cells
do not imply a crossing. An unkeyed digest detects accidental edits to the
compiled input, while source authentication stays with the host.
"""
from collections import defaultdict
import re

from . import stacking, terrain
from .kernel import SIDES, digest, integer, require, token


_REVERSE = {"up":"down", "down":"up", "cliff_up":"cliff_down", "cliff_down":"cliff_up"}
_OBSTACLES = ("", "ridge", "wadi", "major", "minor", "lake", "sea", *_REVERSE)
_LINKS = ("", "road", "track", "rail")
_REQUIRED = {"sheet", "number", "q", "r", "land", "limit"}
_OPTIONAL = {"half", "west", "air_slots", "approved", "boundary", "surface",
             "blocked", "unresolved"}


def printed_neighbors(a, b):
    """Same sheet. Odd rows are offset half a hex toward the west."""
    (r,c), (s,d) = [(int(k[1:3]), int(k[3:])) for k in (a,b)]
    return a[0] == b[0] and ((r == s and abs(c-d) == 1) or
            (abs(r-s) == 1 and abs(2*(c-d)-r%2+s%2) == 1))


def _cells(rows):
    require(type(rows) is dict and rows, "AW_CELLS")
    numbers, positions, cells = set(), set(), {}
    for uid, cell in rows.items():
        require(token(uid) and type(cell) is dict and _REQUIRED <= cell.keys()
                and cell.keys() <= _REQUIRED | _OPTIONAL, "AW_SITE")
        ident, sheet = cell["number"], cell["sheet"]
        require(token(sheet) and token(ident) and ident.isascii() and ident.isdecimal()
                and int(ident) > 0, "UNRESOLVED_AW_NUMBER")
        if re.fullmatch(r"[A-E][0-9]{4}", uid) or sheet in tuple("ABCDE"):
            require(len(ident) == 4 and uid[0] == sheet and uid[1:] == ident and 1 <= int(ident[:2]) <= 60
                    and 1 <= int(ident[2:]) <= 34, "UNRESOLVED_AW_LABEL")
        require(cell.get("approved", True) is True and cell.get("half", False) is False
                and cell.get("blocked", False) is False and cell.get("unresolved", False) is False
                and cell.get("surface", "LAND") == "LAND"
                and cell.get("boundary", "CLOSED") == "CLOSED", "UNRESOLVED_AW_SITE")
        q, r = cell["q"], cell["r"]
        require(type(q) is int and type(r) is int and cell["land"] in terrain.LAND
                and integer(cell["limit"]) and integer(cell.get("air_slots", 0))
                and type(cell.get("west", False)) is bool, "AW_CELL_ATTRIBUTES")
        require((sheet, int(ident)) not in numbers and (sheet, q, r) not in positions,
                "UNRESOLVED_AW_ALIAS")
        numbers.add((sheet, int(ident)))
        positions.add((sheet, q, r))
        cells[uid] = dict(sheet=sheet, number=ident, q=q, r=r, land=cell["land"],
                          limit=cell["limit"], half=False, west=cell.get("west", False),
                          air_slots=cell.get("air_slots", 0))
    return {k: cells[k] for k in sorted(cells)}


def _features(obstacle, link):
    require(obstacle in _OBSTACLES and link in _LINKS, "UNRESOLVED_AW_FEATURE")
    require(not link or obstacle not in ("sea", "lake"), "UNRESOLVED_AW_WATER_LINK")
    return obstacle, link


def _reverse(obstacle, link):
    return _REVERSE.get(obstacle, obstacle), link


def _reading(source, *, isolated=False):
    require(type(source) is dict and source.keys() == {"cells", "edges"}
            and type(source["edges"]) is list, "AW_READING")
    cells = _cells(source["cells"])
    require(type(isolated) is bool and (isolated or len({cell["sheet"] for cell in cells.values()}) == 1),
            "UNRESOLVED_AW_SEAM")
    edges = {}
    for edge in source["edges"]:
        require(type(edge) is list and len(edge) == 4, "AW_EDGE")
        a, b, obstacle, link = edge
        require(token(a) and token(b) and a in cells and b in cells and a != b
                and (a, b) not in edges, "AW_ENDPOINTS")
        x, y = cells[a], cells[b]
        require(x["sheet"] == y["sheet"], "UNRESOLVED_AW_SEAM")
        if x["sheet"] in tuple("ABCDE"):
            require(printed_neighbors(a, b), "UNRESOLVED_AW_NEIGHBORS")
        dq, dr = y["q"] - x["q"], y["r"] - x["r"]
        require(max(abs(dq), abs(dr), abs(dq + dr)) == 1, "AW_NOT_ADJACENT")
        edges[a, b] = _features(obstacle, link)
    for (a, b), pair in edges.items():
        require(edges.get((b, a)) == _reverse(*pair), "UNRESOLVED_AW_REVERSE")
    return cells, edges


def _correct(edges, corrections):
    require(type(corrections) is list, "AW_CORRECTIONS")
    changes = {}
    for entry in corrections:
        require(type(entry) is list and len(entry) == 6, "AW_CORRECTION")
        a, b, before, previous, after, route = entry
        require(token(a) and token(b) and (a, b) in edges, "UNRESOLVED_AW_MISSING_EDGE")
        old, new = _features(before, previous), _features(after, route)
        if a > b:
            a, b = b, a
            old, new = _reverse(*old), _reverse(*new)
        require((a, b) not in changes, "AW_DUPLICATE_CORRECTION")
        require(edges[a, b] == old and old != new, "AW_STALE_CORRECTION")
        require(old[0] not in ("sea", "lake") and new[0] not in ("sea", "lake"),
                "UNRESOLVED_AW_COAST")
        changes[a, b] = (old, new)
    log = []
    for a, b in sorted(changes):
        old, new = changes[a, b]
        edges[a, b], edges[b, a] = new, _reverse(*new)
        log.append([a, b, *old, *new])
    return log


def build(left, right, corrections=None, *, isolated=False):
    """Compare directed readings, then apply approved physical-edge corrections once."""
    cells, edges = _reading(left, isolated=isolated)
    require((cells, edges) == _reading(right, isolated=isolated), "UNRESOLVED_AW_READINGS")
    log = _correct(edges, [] if corrections is None else corrections)
    data = dict(cells=cells, edges=[[a, b, *edges[a, b]] for a, b in sorted(edges)],
                corrections=log)
    if isolated:
        data["isolated"] = True
    return data | dict(seal=digest(data))


def _checked(atlas):
    keys = {"cells", "edges", "corrections", "seal"}
    require(type(atlas) is dict and (set(atlas) == keys or
            set(atlas) == keys | {"isolated"} and atlas["isolated"] is True)
            and atlas["seal"] == digest({k:v for k,v in atlas.items() if k != "seal"}),
            "AW_SEAL")
    cells, edges = _reading(dict(cells=atlas["cells"], edges=atlas["edges"]),
                            isolated=atlas.get("isolated",False))
    # Match each canonical correction to the current post-image, then replay.
    # This also catches reverse duplicates in a newly serialized log.
    changes = atlas["corrections"]
    require(type(changes) is list and all(type(c) is list and len(c) == 6 for c in changes),
            "AW_CORRECTIONS")
    if changes:
        _correct(edges, [c[:2] + c[4:] + c[2:4] for c in changes])
        require(_correct(edges, changes) == changes, "AW_CORRECTION_ORDER")
    return cells, edges


def quote(atlas, rules, side, kind, motor, origin, destination, way="", weather="normal"):
    """Quote one direction. The host still checks timed holds, including rain in a delta."""
    cells, edges = _checked(atlas)
    require(token(origin) and token(destination) and (origin, destination) in edges,
            "UNRESOLVED_AW_EDGE")
    require(side in SIDES and token(kind) and type(motor) is bool
            and way in _LINKS and weather in terrain.WEATHER, "AW_TRAVEL")
    source, target = cells[origin], cells[destination]
    require(side != "CW" or not target["west"], "ILLEGAL_WEST")
    obstacle, link = edges[origin, destination]
    return terrain.quote(rules, side, kind, motor, source["land"], target["land"],
                         obstacle, link, way, weather)


def placement(atlas, units, route_limit, company_max):
    """Project the complete opening roster onto approved sites and check AI limits."""
    cells, edges = _checked(atlas)
    require(type(units) is dict and integer(route_limit) and integer(company_max), "AW_PLACEMENT")
    road = {a for (a, _), (_, link) in edges.items() if link in ("road", "track")}
    local = defaultdict(dict)
    for uid, u in units.items():
        require(token(uid) and type(u) is dict and token(u.get("at")) and u["at"] in cells,
                "UNRESOLVED_AW_LOCATION")
        at = u["at"]
        require(u.get("side") != "CW" or not cells[at]["west"], "ILLEGAL_WEST")
        require(not u.get("on_route") or at in road, "UNRESOLVED_AW_ROUTE")
        local[at][uid] = u
    return {h: stacking.check(local[h], h, cells[h]["limit"], route_limit, company_max,
                              city=cells[h]["land"] == "city", air_slots=cells[h]["air_slots"])
            for h in sorted(local)}
