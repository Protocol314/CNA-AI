"""AH. Reconcile the private P2-B readings, then compare directed step quotes.

Only aggregate counts and a commitment leave this process by default. The
returned local records use a dictionary of price pairs and refusal codes.
"""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from land.kernel import canonical, digest, require


LAND = ("clear", "gravel", "salt", "vegetation", "rough", "mountain", "delta",
        "desert", "city", "swamp")
EDGES = ("ridge", "up", "down", "cliff_up", "cliff_down", "wadi", "major", "minor")
LINKS = [("", "")] + [(link, mode) for link in ("road", "track", "rail") for mode in ("", link)]
UNITS = [("line", False), ("line", True), ("light_truck", True), ("recon", True)]


def _read(label, pin):
    raw = (ROOT / f"reference_pack/.local/p2-b/{label}.json").read_bytes()
    require(sha256(raw).hexdigest() == pin, "AH_READING")
    return json.loads(raw, parse_float=lambda n: str(Fraction(n)))


def _tables():
    a = _read("A", "9eb9d7924e6cbcf4a706ee020fa96ac4e62a8fa4cd6225c1ff6553eb63d3dbde")
    b = _read("B", "710f27256d3fcac79cf19258258cca11d55593f7398f1abdc2d549fc9da4b20b")
    rows = b["terrain"]["rows"]
    require(set(a["terrain"]) == set(LAND) and set(a["crossing"]) == set(EDGES), "AH_KEYS")
    for i, name in enumerate(LAND[:-1]):
        require(a["terrain"][name] == rows[i][1:5], "AH_LAND")
    require(rows[9][1:3] == ["LINK", "LINK"] and a["terrain"]["swamp"][3] == rows[9][4],
            "AH_LINK_ONLY")
    require(a["road"] == rows[12][1:4] and a["route_stack"] == rows[12][4] == rows[13][4],
            "AH_ROUTE")
    for i, name in enumerate(EDGES, 14):
        values = [None if value in ("-", "P") else int(value) for value in rows[i][1:4]]
        require(a["crossing"][name] == values, "AH_CROSSING")
    raw = (ROOT / "reference_pack/.local/p2-ah/weather-v1.json").read_bytes()
    require(sha256(raw).hexdigest() ==
            "5822bc679a40f9945df7fd4d75f1827ad1218faa138773370dc63801618a567d", "AH_WEATHER")
    weather = json.loads(raw)
    # Track scaling remains the D10 development interpretation.
    return dict(a, dev_d10=True, sand_factor=weather["sand_factor"]), rows


def _reference(rows, rules, motor, target, obstacle, way):
    """Read B directly for the arithmetic on a legal edge, not its eligibility."""
    def price(row):
        return Fraction(row[1 + int(motor)]), Fraction(row[3]) if motor else Fraction(0)

    if way == "road":
        return price(rows[12])
    cp, bp = price(rows[LAND.index(target)])
    cp_edge = bp_edge = Fraction(0)
    if obstacle and not (way == "rail" and motor and obstacle == "major"):
        cp_edge, bp_edge = price(rows[14 + EDGES.index(obstacle)])
    if way != "track":
        return cp + cp_edge, bp + bp_edge
    factor = Fraction(rules["track_factor"])
    edge_factor = 1 if motor and obstacle == "cliff_down" else factor
    return cp * factor + cp_edge * edge_factor, bp * factor + bp_edge * edge_factor


def _attempt(fn, *args):
    try:
        result = fn(*args)
    except ValueError as exc:
        return str(exc)
    require(type(result) is tuple and len(result) == 2 and all(type(x) is Fraction for x in result),
            "AH_INEXACT")
    return result


def run():
    rules, rows = _tables()
    path = ROOT / "archive/p2/p2-b/terrain.py"
    require(sha256(path.read_bytes()).hexdigest()
            == "40e0a3b4ab331b3eba6d904d070055d4337d573bf62a5aa555cdeec71d5ccfaf", "AH_PRIOR")
    old = runpy.run_path(str(path))["quote"]
    from land.terrain import quote

    outcomes, records, counts = {}, [], Counter()
    wet_rows = []

    def code(value):
        return outcomes.setdefault(value, len(outcomes))

    cells = {name: SimpleNamespace(land=name, rain=False, west=False, mine="") for name in LAND}
    for side, (kind, motor), start, end, obstacle in product(
            ("AX", "CW"), UNITS, LAND, LAND, ("", *EDGES, "sea", "lake")):
        unit = SimpleNamespace(side=side, kind=kind, motor=motor)
        values = []
        for link, way in LINKS:
            edge = SimpleNamespace(obstacle=obstacle, way=link)
            expected = _attempt(old, unit, cells[start], cells[end], edge, way, rules)
            args = (rules, side, kind, motor, start, end, obstacle, link, way)
            observed = _attempt(quote, *args, "normal")
            counts["boundaries"] += 1
            if isinstance(expected, str):
                require(isinstance(observed, str), "AH_REFUSAL")
                counts["blocked"] += 1
                counts["different_reason"] += int(expected != observed)
                values.extend((code(expected), code(observed), None))
                continue
            require(observed == expected, "AH_LEGACY")
            direct = _reference(rows, rules, motor, end, obstacle, way)
            require(observed == direct, "AH_READER")
            counts["legal"] += 1
            counts[way or "ordinary"] += 1
            storm = _attempt(quote, *args, "sand")
            factor = 1 if end == "delta" else rules["sand_factor"]
            require(storm == (factor * direct[0], direct[1]), "AH_STORM")
            counts["sand"] += 1
            if way == "road" and obstacle == "" and end != "swamp":
                wet = _attempt(quote, *args, "rain")
                require(wet == _reference(rows, rules, motor, end, "", "track"), "AH_RAIN")
                wet_rows.append([side, kind, motor, start, end, code(wet)])
                counts["wet_road"] += 1
            values.extend((code(expected), code(observed), code(storm)))
        records.append([side, kind, motor, start, end, obstacle, values])
    legend = [v if type(v) is str else list(map(str, v)) for v in outcomes]
    records.insert(0, dict(links=[list(v) for v in LINKS], legend=legend, rain_road=wet_rows,
                           columns=["B", "normal", "sand"], sand_factor=rules["sand_factor"]))
    require(len(canonical(records)) < 2 * 1024 * 1024, "AH_SIZE")
    return dict(counts, anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
