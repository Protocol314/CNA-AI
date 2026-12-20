"""BI. Compare two independent strips with P1 and reprice accepted approaches."""
from collections import Counter
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_borders import _load, _piece, _ledger, index
from land_mixed import _read
from land_terrain import _tables
from land import borders, junctions
from land.kernel import SIDES, digest, require

PAIRS = "523897a48e89e0be5426ab763af2edc7543d09b88ae8fb54c24d20b11c2d2fff"
STRIPS = "092f346e9a6986d775c0720a2818b894bda8cebaf295af0db68ec341e058f51d"


def read():
    _, _, earlier, other = _load()
    source = index("seams")
    tables = (_read("p2-bi/by-pair", PAIRS), _read("p2-bi/by-strip", STRIPS))
    pairs = {"AB", "BC", "CD", "DE"}
    require(all(set(t) == pairs and all(type(row) is list and len(row) == 60
                for row in t.values()) for t in tables)
            and set(source) == {s+f"{i:02}" for s in pairs for i in range(1,61)},
            "BI_CENSUS")
    subset = {k:r for k,r in source.items() if r["decision"] == "ALIAS"}
    prev, alt = _ledger(earlier, subset), _ledger(other, subset)
    for k, r in sorted(source.items()):
        require(k == r["id"], "BI_INDEX")
        x = junctions.inspect(r, *(t[k[:2]][int(k[2:])-1] for t in tables))
        yield k, x, r, prev.get(k), alt.get(k)


def _check_stops(x, rules):
    checks = []
    for k,g in zip(x.stops, x.ground, strict=True):
        other = x.key[1]+x.key[2:]+"01" if k.endswith("34") else k
        cap = rules["terrain"][g][3]
        for extra in (0,1):
            u = {"first":_piece(k,cap-1), "last":_piece(other,1+extra)}
            try:
                placement = junctions.stop(x, rules, u)
            except ValueError as e:
                require(extra and str(e) == "ILLEGAL_STACK_CAPACITY", "BI_REJECT")
            else:
                require(not extra and set(placement) == {k}
                        and placement[k]["stack"] == cap, "BI_OVERLAP")
            checks.append([k,other,cap+extra,not extra])
    return checks


def _check_moves(x, rules, preview):
    charges = []
    for side, motor, reverse in product(SIDES, (False,True), (False,True)):
        path = list(reversed(x.ground)) if reverse else x.ground
        origin = x.stops[-1 if reverse else 0]
        expected = motor and "salt" in path and "line" not in rules["salt_allowed"]
        try:
            price = junctions.cross(x, rules, side, motor, origin)
        except ValueError as e:
            require(expected and str(e) == "ILLEGAL_SALT", "BI_DENIAL")
            charges.append([side, motor, origin, str(e)])
        else:
            cols = [rules["terrain"][g] for g in path[1:]]
            require(not expected and price == (sum(Fraction(row[int(motor)]) for row in cols),
                    sum(Fraction(row[2]) for row in cols) if motor else 0), "BI_TARIFF")
            if preview is not None:
                require(price == borders.traverse(preview, rules, side, motor, origin), "BI_AW")
            charges.append([side, motor, origin, *map(str, price)])
    return charges


def run():
    rules, _ = _tables()
    records, reasons = [], Counter()
    previews = checked = priced = refused = limits = shared = disagreements = stops = 0
    for k, x, r, a, b in read():
        if x.first != x.second:
            disagreements += 1
        previous = None
        if a is not None:
            if x.stops:
                west, common, east = x.ground
                for left,right in (a,b):
                    require(all(v in (expected, "?") for v, expected in zip(
                        left[2:4]+right[2:4], (west,common,common,east), strict=True)),
                        "BI_PRIOR_SURFACE")
                    require(x.reason or all(v in ("","?") for v in left[4:]+right[4:]),
                            "BI_PRIOR_FEATURE")
            try:
                previous = borders.preview(r, a, b, rules)
            except ValueError as exc:
                require(str(exc).startswith("UNRESOLVED_AW_"), "BI_PREVIOUS")
            else:
                previews += 1
                if not x.reason:
                    require(tuple(a[0][2:4]+[a[1][3]]) == x.ground
                            and all(z[4:] == ["",""] for z in a), "BI_AW_CONFLICT")
                    checked += 1
        costs, places = [], []
        if x.stops:
            places = _check_stops(x, rules)
            stops += 1
            limits += len(places)
            shared += int(any(s.endswith("34") for s in x.stops))
        if x.reason:
            reasons[x.reason] += 1
            for start in (r["slots"][0], k[1]+k[2:]+("02" if int(k[2:])%2 else "01")):
                try:
                    junctions.cross(x, rules, "AX", False, start)
                except ValueError as e:
                    require(str(e) == "UNRESOLVED_BI_" + x.reason, "BI_HELD")
                else:
                    raise ValueError("BI_LEAK")
        else:
            costs = _check_moves(x, rules, previous)
            refused += sum(len(c) == 4 for c in costs)
            priced += sum(len(c) == 5 for c in costs)
        records.append(dict(id=k, previous=digest(r), observed=[x.first,x.second],
                            reason=x.reason, stops=list(x.stops), ground=list(x.ground),
                            charges=costs, stack=places))
    count = len(records)
    ordinary = count-sum(reasons.values())
    require(previews == 16 and priced+refused == ordinary*8, "BI_TOTALS")
    return dict(rows=count, ordinary=ordinary, disagreements=disagreements, priced=priced,
                illegal=refused, previous_checked=checked, previous_held=previews-checked,
                shared_rows=shared, capacity_rows=stops,
                capacity_tests=limits, holds=dict(reasons), strict_grants=0,
                anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
