"""AW. Isolated same-row probes, retaining both labels of an overlap.

Two explicit internal edges are needed. A preview does not promote a P1
record or infer diagonal neighbors, road continuity or authority to deploy.
"""
import re

from . import atlas
from .kernel import canonical, digest, require, token

_LABEL = re.compile(r"[A-E](?:0[1-9]|[1-5][0-9]|60)(?:0[1-9]|[12][0-9]|3[0-4])")


def held_edge(d):
    """An undirected correction cannot tell the movement engine which way is up."""
    require(d.get("local_applied") is True and d.get("strict_approved") is False
            and d.get("propagate") is False and d.get("scope") == "UNDIRECTED_EDGE"
            and d.get("guard") == "NO_DIRECTION" and d.get("value") == "ESCARPMENT"
            and token(d.get("target")), "AW_HOLD")
    pair = d["target"].split("/")
    require(len(set(pair)) == len(pair) == 2 and all(_LABEL.fullmatch(k) for k in pair)
            and pair[0][0] == pair[1][0], "AW_PHYSICAL_EDGE")
    require(atlas.printed_neighbors(*pair), "AW_PHYSICAL_EDGE")
    return sorted(pair)


def fragment(obs, rules):
    require(type(obs) is list and len(obs) == 6 and all(type(v) is str for v in obs)
            and "?" not in obs, "UNRESOLVED_AW_MARK")
    a, b, x, y, obstacle, link = obs
    require(_LABEL.fullmatch(a) and _LABEL.fullmatch(b) and a[:3] == b[:3]
            and int(a[3:])+1 == int(b[3:]), "AW_ROW_ORDER")
    # Directional features require independent directional records in atlas.
    require(obstacle in ("", "ridge", "wadi", "major", "minor"), "UNRESOLVED_AW_DIRECTION")
    cells = {}
    for i, (k, kind) in enumerate(((a,x), (b,y))):
        row = rules["terrain"].get(kind)
        require(type(row) is list and len(row) >= 4, "UNRESOLVED_AW_LIMIT")
        cells[k] = dict(sheet=k[0], number=k[1:], q=i, r=0, land=kind, limit=row[3])
    return dict(cells=cells, edges=[[a,b,obstacle,link], [b,a,obstacle,link]])


def preview(row, first, second, rules):
    key = row.get("id")
    require(token(key) and re.fullmatch(r"(?:AB|BC|CD|DE)[0-9]{2}", key)
            and row.get("hold") == "H01" and row.get("strict") == "UNRESOLVED"
            and row.get("decision") == "ALIAS" and all(row.get(k) is False for k in
            ("placement", "movement", "merge", "create_cell")), "UNRESOLVED_AW_RIM")
    labels = [key[0]+key[2:]+suffix for suffix in ("33", "34")]
    labels.extend(key[1]+key[2:]+suffix for suffix in ("01", "02"))
    require(row["slots"] == labels[:3] and type(first) is list and len(first) == 2
            and canonical(first) == canonical(second), "UNRESOLVED_AW_READINGS")
    pieces = [atlas.build(fragment(a, rules), fragment(b, rules))
              for a,b in zip(first, second, strict=True)]
    require(first[0][:2]+first[1][:2] == labels and first[0][3] == first[1][2],
            "UNRESOLVED_AW_OVERLAP")
    payload = dict(labels=labels, pieces=pieces, strict=False, rules=digest(rules))
    return payload | dict(seal=digest(payload))


def _checked(x):
    require(x["strict"] is False and digest({k:v for k,v in x.items() if k != "seal"})
            == x["seal"], "AW_PREVIEW")
    labels = x["labels"]
    require(type(labels) is list and len(labels) == 4 and all(token(k) and _LABEL.fullmatch(k)
            for k in labels) and type(x["pieces"]) is list and len(x["pieces"]) == 2,
            "AW_PREVIEW")
    a,b,c,d = labels
    require(a[0]+c[0] in ("AB", "BC", "CD", "DE") and a[:3] == b[:3] and c[:3] == d[:3]
            and a[1:3] == d[1:3] and [k[3:] for k in labels] == ["33","34","01","02"],
            "AW_OVERLAP")
    (west, ew), (east, ee) = [atlas._checked(p) for p in x["pieces"]]
    require(set(west) == {a,b} and set(east) == {c,d} and (a,b) in ew and (c,d) in ee
            and all(west[b][k] == east[c][k] for k in ("limit","land","west","air_slots")),
            "AW_OVERLAP")
    return labels


def traverse(x, rules, side, motor, origin, *, ways=None, weather="normal"):
    a, b, c, d = _checked(x)
    require(origin in (a,d) and digest(rules) == x["rules"], "AW_APPROACH")
    ways = ["", ""] if ways is None else ways
    require(type(ways) is list and len(ways) == 2, "AW_LINKS")
    require(ways == ["", ""], "UNRESOLVED_AW_ROUTE_JOIN")
    west, east = x["pieces"]
    edges = [(west, a,b), (east, c,d)] if origin == a else [(east, d,c), (west, b,a)]
    prices = [atlas.quote(piece, rules, side, "line", motor, start, end, way, weather)
              for (piece,start,end),way in zip(edges, ways, strict=True)]
    return tuple(map(sum, zip(*prices)))


def place(x, units, route_limit, company_max):
    """Combine occupants at equivalent labels before the capacity test."""
    a, b, c, d = _checked(x)
    west, east = x["pieces"]
    require(type(units) is dict, "AW_COUNTERS")
    left, right = {}, {}
    for uid, u in units.items():
        require(type(u) is dict and u.get("at") in (a,b,c,d), "AW_COUNTER")
        at = u["at"]
        if at == d:
            right[uid] = u
        else:
            require(at == a or u.get("on_route") is False, "UNRESOLVED_AW_ROUTE_JOIN")
            moved = dict(u, at=b if at == c else at)
            if moved.get("garrison") == c:
                moved["garrison"] = b
            left[uid] = moved
    return (atlas.placement(west, left, route_limit, company_max)
            | atlas.placement(east, right, route_limit, company_max))
