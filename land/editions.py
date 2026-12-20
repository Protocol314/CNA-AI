"""BP. Required-link reachability and exact ordered-roll interval comparisons."""
from graphlib import CycleError, TopologicalSorter
import re

from .kernel import digest, integer, require, token
from .schedule import _ids


def scope(v, *, expected):
    require(digest(v) == expected and type(v) is dict and set(v) == {"land","registry","links"}
            and type(v["registry"]) is dict and type(v["links"]) is list,"BP_INDEX")
    reg = v["registry"]
    land = _ids(v["land"])
    require(land and land <= reg.keys() and all(token(k) and type(b) is bool for k,b in reg.items()),
            "BP_DOMAIN")
    graph = {k:set() for k in reg}
    seen = set()
    for edge in v["links"]:
        require(type(edge) is list and len(edge) == 3 and all(token(x) and x in reg for x in edge[:2])
                and type(edge[2]) is bool,"BP_EDGE")
        src,dst,required = edge
        require(src != dst and (src,dst) not in seen,"BP_IDENTITY")
        seen.add((src,dst))
        if required:
            require(not reg[src] or reg[dst],"BP_PREMATURE")
            graph[src].add(dst)
    try:
        order = list(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        raise ValueError("BP_CYCLE") from exc
    result = dict(land=[],other=[],approved=False)
    for src in reversed(order):
        selected = src in land
        if selected:
            land.update(graph[src])
        for dst in graph[src]:
            if not reg[dst]:
                result["land" if selected else "other"].append([src,dst])
    for k in ("land","other"):
        result[k].sort()
    return result


def _rolls(n):
    require(integer(n,2) and n <= 9,"BP_FACES")
    return [10*x+y for x in range(1,n+1) for y in range(1,n+1)]


def _band(t,codes):
    require(type(t) is list and len(t) == 3 and all(integer(x) and x in codes for x in t[:2])
            and t[0] <= t[1] and (type(t[2]) is int or t[2] == "SURRENDER"),"BP_BAND")


def _expand(rows,faces):
    codes = _rolls(faces)
    cells,gaps,conflicts = {},[],[]
    require(type(rows) is dict and rows and all(map(token,rows)),"BP_ROWS")
    for k,bands in sorted(rows.items()):
        require(type(bands) is list and bands,"BP_BANDS")
        for band in bands:
            _band(band,codes)
        require(len({tuple(b) for b in bands}) == len(bands),"BP_DUPLICATE")
        row = cells[k] = {}
        for code in codes:
            choices = [v for lo,hi,v in bands if lo <= code <= hi]
            if not choices:
                gaps.append([k,code])
            elif len(choices) > 1:
                conflicts.append([k,code])
            else:
                row[str(code)] = choices[0]
    return dict(faces=faces,cells=cells,missing=gaps,overlap=conflicts)


def compare(v, *, expected):
    """Reproduce a certified narrowing, without interpolation or authorization."""
    require(digest(v) == expected and type(v) is dict and set(v) == {"faces","proof","rows","fix"}
            and token(v["proof"]) and re.fullmatch("[0-9a-f]{64}",v["proof"]),"BP_SOURCE")
    rows,fix,faces = v["rows"],v["fix"],v["faces"]
    before = _expand(rows,faces)
    require(type(fix) is dict and set(fix) == {"id","row","before","after"} and token(fix["id"])
            and token(fix["row"]) and fix["row"] in rows,"BP_PATCH")
    key,a,b = fix["row"],fix["before"],fix["after"]
    codes = _rolls(faces)
    for t in (a,b):
        _band(t,codes)
    require(a in rows[key] and a[1:] == b[1:] and type(a[2]) is int and a[0] < b[0],"BP_PRIOR")
    affected = [[key,x] for x in codes if a[0] <= x < b[0]]
    require(all(ref in before["overlap"] for ref in affected),"BP_RANGE")
    new = rows | {key:[b if band == a else band for band in rows[key]]}
    local = _expand(new,faces)
    require(before["missing"] == local["missing"]
            and all(str(code) in local["cells"][key] for code in codes if a[0] <= code <= a[1]),"BP_UNRESOLVED")
    return dict(printed=before,local=local,changed=affected,manifest=expected,approved=False)


def lookup(view,key,dice):
    """Read only the host's validated comparison. Missing results have no fallback."""
    require(token(key) and key in view["cells"] and type(dice) is list and len(dice) == 2
            and all(integer(n,1) and n <= view["faces"] for n in dice),"BP_ROLL")
    code = 10*dice[0]+dice[1]
    require([key,code] not in view["overlap"],"UNRESOLVED_BP_OVERLAP")
    require([key,code] not in view["missing"] and str(code) in view["cells"][key],
            "UNRESOLVED_BP_MISSING")
    result = view["cells"][key][str(code)]
    require(type(result) is int or result == "SURRENDER","BP_VALUE")
    return result
