"""BJ. Price new sides in each direction and separate discontinuities."""
from collections import Counter
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_junctions import read
from land_catalog import index, rows, LOCAL, _raw
from land_terrain import _tables
from land_mixed import _read
from land_siting import archive
from land import atlas, borders, passages
from land.kernel import SIDES, digest, require


_FIRST = "259d53b5d0a82f11c757403207bdd1b07398cd2a062bd0a60581a005249f75cc"
_SECOND = "a2cb1e650676ca2eb8159b30bb8476ca75158f818a0ffa078080dedc86185f0c"
_BASE = "ed435f6040972c3de97d93a1f499d659fed69085508e92eebcd86aa99e366159"
_DIRECTION = {
    "u":("up","down"), "d":("down","up"), "w":("wadi","wadi"), "s":("ridge","ridge"),
    "U":("cliff_up","cliff_down"), "D":("cliff_down","cliff_up"),
}


def _expected(edge, rules, motor, reverse, way):
    symbol = edge["symbol"]
    kind = edge["origin" if reverse else "destination"]
    if motor and "salt" in (edge["origin"],edge["destination"]):
        require("line" not in rules["salt_allowed"], "BJ_LINE")
        if way == "road":
            return "UNRESOLVED_SALT_ROAD"
        if way != "track":
            return "ILLEGAL_SALT"
    if motor and symbol in ("U","D"):
        return "ILLEGAL_ESCARPMENT"
    entries = [rules["terrain"][kind]]
    scale = Fraction(1)
    if symbol in _DIRECTION:
        entries.append(rules["crossing"][_DIRECTION[symbol][int(reverse)]])
    elif way == "road":
        entries = [rules["road"]]
    elif way == "track":
        scale = Fraction(rules["track_factor"])
    cp = sum(Fraction(r[int(motor)]) for r in entries) * scale
    wear = sum(Fraction(r[2]) for r in entries) * scale if motor else Fraction()
    return [str(cp),str(wear)]


def _check(x, first, second, rules, edge):
    options = [""] + {"t":["track"],"r":["road"]}.get(edge.get("symbol"), [])
    results = []
    for side,motor,reverse,way in product(SIDES, (False,True), (False,True), options):
        a,b = edge["start"],edge["end"]
        if reverse:
            a,b = b,a
        expected = ("UNRESOLVED_BJ_" + edge["reason"] if edge["reason"]
                    else _expected(edge, rules, motor, reverse, way))
        try:
            charge = list(map(str,passages.step(x,first,second,rules,side,motor,a,b,way=way)))
        except ValueError as exc:
            charge = str(exc)
        require(charge == expected, "BJ_COST")
        results.append([side,motor,a,b,way,charge])
    return results


def _flanks():
    correction, = [r for r in rows("fields") if r["link"] == "MAP-D"]
    u,v = borders.held_edge(correction)
    sites = [u[0]+f"{i:02}{j:02}" for i in range(1,61) for j in range(1,35)]
    adjacent = [s for s in sites if atlas.printed_neighbors(s,u) and atlas.printed_neighbors(s,v)]
    return correction, adjacent


def run():
    for pattern, key in (("*LandGameRules*","land-rules"), ("*ERR*","errata-1979-09")):
        name, = list((LOCAL/"originals").rglob(pattern+".pdf"))
        _raw(name,index("sources",13)[key]["sha256"])
    first, second = _read("p2-bj/detail-a",_FIRST), _read("p2-bj/detail-b",_SECOND)
    earlier = {r["id"]:r for r in archive("BI",_BASE)}
    pending = {k for k,r in earlier.items() if r["reason"] not in ("","OUTSIDE")}
    require(len(earlier) == 240 and len(pending) == 68
            and set(first) == set(second) == pending | {"D_EDGE"}, "BJ_LEDGER")
    correction, adjacent = _flanks()
    cliff = passages.cliff(correction, adjacent, first["D_EDGE"], second["D_EDGE"])
    require(not cliff["approved"], "BJ_UNAUTHORIZED")
    records = [cliff]
    rules,_ = _tables()
    holds, counts = Counter(), Counter()
    quoted = denied = blocked = full = partial = links = differing = 0
    for key,x,src,_,_ in read():
        prev = earlier[key]
        require(prev["previous"] == digest(src) and prev["observed"] == [x.first,x.second]
                and prev["reason"] == x.reason, "BJ_PREVIOUS")
        if key not in pending:
            continue
        a,b = first[key],second[key]
        differing += a != b
        results = []
        sides = passages.segments(x,a,b)
        if int(key[2:]) % 2:
            path = src["slots"][:2] + [key[1]+key[2:]+"02"]
        else:
            path = src["slots"][::2]
        require(len(sides) == len(path)-1, "BJ_LENGTH")
        for i,side in enumerate(sides):
            require([side["start"],side["end"]] == path[i:i+2], "BJ_ENDPOINTS")
            if not side["reason"]:
                require(side["symbol"] == a[4+i] == b[4+i]
                        and src["decision"] in ("OPEN_PAIR","ALIAS","PAIR_ONLY","CANDIDATE",
                                                "CLOSED_PAIR","PROVISIONAL_ADJACENCY"),
                        "BJ_UNBACKED")
            tests = _check(x,a,b,rules,side)
            results.append(tests)
            if side["reason"]:
                holds[side["reason"]] += 1
                blocked += len(tests)
            else:
                counts[side["symbol"]] += 1
                quoted += sum(type(t[-1]) is list for t in tests)
                denied += sum(type(t[-1]) is str for t in tests)
                links += sum(bool(t[-2]) for t in tests)
        n = sum(not s["reason"] for s in sides)
        full += int(n == len(sides))
        partial += int(0 < n < len(sides))
        records.append(dict(key=key, readings=[a,b], sides=sides, checks=results))
    require(len(records) == 69 and sum(counts.values())+sum(holds.values()) == 107
            and quoted+denied == 8*sum(counts.values())+links
            and blocked == 8*sum(holds.values()), "BJ_TOTAL")
    return dict(reviewed=len(pending), differences=differing, complete=full, partial=partial,
                stopped=len(pending)-full-partial, sides=sum(counts.values()),
                directional=sum(counts[k] for k in _DIRECTION if k not in ("w","s")),
                priced=quoted, denied=denied, link_checks=links,
                holds=dict(holds), held_checks=blocked, cliff_hypotheses=int(bool(cliff["candidate"])),
                strict_grants=0, anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
