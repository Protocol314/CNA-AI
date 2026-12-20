"""AW. Read-only P1 seam scan and separate, short DEV geometry probes."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_catalog import LOCAL, rows, index
from land_mixed import _read
from land_terrain import _tables
from land import atlas, borders
from land.kernel import SIDES, digest, require


def _load():
    raw = next((LOCAL / "originals").rglob("*Maps*.pdf")).read_bytes()
    require(sha256(raw).hexdigest() == index("sources", 13)["maps"]["sha256"], "AW_SOURCE")
    fragments = [_read("p2-aw/reader-" + k,
                  "26b933d7450a4d23acb979452edf72b27a1d09f098d86729232e04b739fadfea")
                 for k in "ab"]
    check = [_read("p2-aw/reader-seam-" + k,
             "56e074d0e128c86b09e842c38da12792cbbe3868d8463ade3b9792c289175222")
             for k in "ab"]
    review = _read("p2-aw/recheck-r",
                   "3089d3956eab8fab62aefd7730524b49cc52b45809c354d40a2cdd55ff0996fd")
    a = _read("p2-aw/reader-joins-a",
              "eb461f4b4a5fb99cedd930cf4ff9991b655d7cb9dd888c6c3552829a48697b10")
    b = _read("p2-aw/reader-joins-b",
              "5e8351e740d8bf71f067b3da718692a6910ca20f6d289cbe85ddc070c223a10f")
    require(all(check[0][i] in a and check[1][i] in b for i in range(2)), "AW_SAMPLE")
    return fragments, review, a, b


def _piece(at, stack, side="AX"):
    return dict(at=at, side=side, size="battalion", kind="infantry", motor=False,
                on_route=False, stack=stack, parent="", combat=True)


def _ledger(source, candidates):
    common = {}
    require(len(source) == 2*len(candidates), "AW_LENGTH")
    for w, e in zip(source[::2], source[1::2], strict=True):
        key = w[0][0]+e[0][0]+w[0][1:3]
        require(key not in common and key in candidates and
                w[:2]+e[:1] == candidates[key]["slots"], "AW_LABEL")
        common[key] = [w,e]
    return common


def _cross(x, rules):
    a,b,c,d = x["labels"]
    quotes = []
    for start, side, motor in product((a,d), SIDES, (False, True)):
        price = borders.traverse(x, rules, side, motor, start)
        middle, end = (b,d) if start == a else (c,a)
        kinds = {k:r["land"] for p in x["pieces"] for k,r in p["cells"].items()}
        fee = [rules["terrain"][kinds[k]] for k in (middle, end)]
        require(price == (sum(row[int(motor)] for row in fee),
                          sum(row[2] for row in fee) if motor else 0), "AW_DIRECT")
        quotes.append([start, side, motor, *map(str, price)])
    cap = x["pieces"][0]["cells"][b]["limit"]
    for n in (0,1):
        units = {"u":_piece(b,cap-1), "v":_piece(c,1+n)}
        try:
            result = borders.place(x, units, rules["route_stack"], rules["company_max"])
        except ValueError as e:
            require(n and str(e) == "ILLEGAL_STACK_CAPACITY", "AW_STACK")
        else:
            require(not n and list(result) == [b] and result[b]["stack"] == cap, "AW_ALIAS")
    return quotes


def run():
    rules, _ = _tables()
    fragments, review, a, b = _load()
    old = index("seams")
    expected = {prefix + f"{n:02}" for prefix in ("AB","BC","CD","DE") for n in range(1,61)}
    require(set(old) == expected and {k for k,x in old.items() if x["last"] == 6}
            == set(review["rim"]), "AW_INVENTORY")
    candidates = {k:x for k,x in old.items() if x["decision"] == "ALIAS"}
    left, right = _ledger(a, candidates), _ledger(b, candidates)
    details, results, reasons = [], [], Counter()
    for key, x in sorted(old.items()):
        require(x["strict"] == "UNRESOLVED" and x["hold"] == "H01" and all(
                x[k] is False for k in ("movement", "placement", "merge", "create_cell")),
                "AW_UNAUTHORIZED")
        try:
            projection = borders.preview(x, left.get(key), right.get(key), rules)
        except ValueError as exc:
            code = str(exc)
            require(code.startswith("UNRESOLVED_AW_"), "AW_UNEXPECTED")
            reasons[code] += 1
            require((key not in candidates) == (code == "UNRESOLVED_AW_RIM"), "AW_GATE")
            details.append([key, digest(x), code, review["rim"].get(key)])
        else:
            require(not projection["strict"] and key in candidates, "AW_PROMOTION")
            details.append([key, digest(x), projection["seal"], _cross(projection, rules)])
    for fr, other in zip(*fragments, strict=True):
        site = atlas.build(borders.fragment(fr, rules), borders.fragment(other, rules))
        for side, motor, direction in product(SIDES, (False, True), (0,1)):
            src, dest = fr[direction], fr[1-direction]
            cp, bp = atlas.quote(site, rules, side, "line", motor, src, dest)
            stack = atlas.placement(site, {"u":_piece(dest, 1, side)}, rules["route_stack"],
                                    rules["company_max"])
            require(stack[dest]["stack"] == 1, "AW_INSIDE")
            results.append([src,dest,side,motor,str(cp),str(bp),site["seal"]])
    example = review["explicit"]
    # The deployment labels were checked in the scenario independently of
    # the terrain readings. There is no roster or stack grant for those hexes.
    require(example[0][:3] == example[1][:3] and review["source"].split(":")[0] in
            index("sources",13), "AW_PRINTED")
    correction, = [v for v in rows("fields") if v["link"] == "MAP-D"]
    edge = borders.held_edge(correction)
    reverse = dict(correction, target="/".join(reversed(edge)))
    require(edge == borders.held_edge(reverse), "AW_REVERSE")
    records = [details, results, review, edge]
    return dict(rows=len(old), held_rims=len(review["rim"]), inside=len(results),
                candidates=len(candidates), previews=len(old)-sum(reasons.values()),
                disputed=len(candidates)-len(old)+sum(reasons.values()), strict_grants=0,
                reasons=dict(reasons), anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
