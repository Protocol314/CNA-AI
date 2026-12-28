"""AH. Directed edges and exact CP/BP quotes over the preserved P2-B cost module."""
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import runpy
from types import SimpleNamespace as Row

from .kernel import SIDES, canonical, integer, require, token

name = "AH/terrain-v1"
_BASE = Path(__file__).resolve().parents[1] / "archive/p2" / "p2-b/terrain.py"
require(sha256(_BASE.read_bytes()).hexdigest() ==
        "40e0a3b4ab331b3eba6d904d070055d4337d573bf62a5aa555cdeec71d5ccfaf", "AH_PREVIOUS")
_base_quote = runpy.run_path(str(_BASE))["quote"]
WEATHER = ("normal", "hot", "rain", "sand")
LAND = ("clear", "gravel", "salt", "vegetation", "rough", "mountain",
        "delta", "desert", "city", "swamp")


def number(v):
    require(integer(v) or token(v), "UNRESOLVED_AH_VALUE")
    try:
        n = Fraction(v)
    except (ZeroDivisionError, ValueError) as e:
        raise ValueError("UNRESOLVED_AH_VALUE") from e
    require(n >= 0, "UNRESOLVED_AH_SIGN")
    return n


def quote(rules, side, kind, motor, origin, destination, obstacle, link, way, weather):
    """Use the physical route for eligibility, then its weather-specific tariff."""
    require(weather in WEATHER, "UNRESOLVED_AH_WEATHER")
    require(origin in LAND and destination in LAND, "UNRESOLVED_LAND")
    unit = Row(side=side, kind=kind, motor=motor)
    a = Row(land=origin, rain=False, mine="", west=False)
    b = Row(land=destination, rain=False, mine="", west=False)
    edge = Row(obstacle=obstacle, way=link)
    if weather == "rain":
        if obstacle == "wadi":
            if way in ("road", "rail"):
                raise ValueError("UNRESOLVED_RAIN_WADI_TARIFF")
            raise ValueError("ILLEGAL_RAIN_WADI")
        if obstacle in ("major", "minor") or motor and destination == "delta":
            require(way in ("road", "rail"), "ILLEGAL_RAIN_LINK")
    cp, bp = _base_quote(unit, a, b, edge, way, rules)
    if weather == "rain" and way == "road":
        require(destination != "swamp" and rules.get("dev_d10") is True, "UNRESOLVED_RAIN_TRACK")
        factor = number(rules.get("track_factor"))
        require(0 < factor < 1, "UNRESOLVED_TRACK_FACTOR")
        row = rules["terrain"][destination]
        require(type(row) is list and len(row) >= 3, "UNRESOLVED_RAIN_COLUMNS")
        cp = number(row[int(motor)]) * factor
        bp = number(row[2]) * factor if motor else Fraction()
    if weather == "sand" and destination != "delta":
        require(integer(rules.get("sand_factor"), 2), "UNRESOLVED_SAND")
        cp *= rules["sand_factor"]
    require(cp > 0, "UNRESOLVED_AH_FREE")
    return cp, bp


def opening(*, side, kind, motor, at, limit, rules, cells, edges, delta_hold=False):
    s = dict(side=side, kind=kind, motor=motor, origin=at, at=at, limit=limit, rules=rules,
             cells=cells, edges=edges, delta_hold=delta_hold, legs=[], spent="0", bp="0", done=False)
    validate(s)
    return s


def _leg(s, at, dest, way):
    row = next((r for r in s["edges"] if r[:2] == [at, dest]), None)
    require(row is not None and not s["delta_hold"], "ILLEGAL_AH_DIRECTION")
    _, _, obstacle, link, weather = row
    origin, target = s["cells"][at], s["cells"][dest]
    effective = "normal" if target == "delta" and weather == "sand" else weather
    if s["motor"] and s["legs"]:
        require((effective == "hot") == (s["legs"][0]["weather"] == "hot"),
                "UNRESOLVED_WEAR_MIXED_HEAT")
    cp, bp = quote(s["rules"], s["side"], s["kind"], s["motor"], origin, target,
                   obstacle, link, way, weather)
    # AF receives an already quoted wet road. Do not discount it twice.
    return dict(origin=at, dest=dest, way=way, cp=str(cp), bp=str(bp), road=way == "road",
                track=str(bp), weather=effective)


def validate(s):
    require(s["side"] in SIDES and token(s["kind"]) and type(s["motor"]) is bool
            and s["origin"] in s["cells"] and type(s["delta_hold"]) is bool
            and type(s["done"]) is bool and (not s["delta_hold"] or s["cells"][s["origin"]] == "delta"),
            "AH_UNIT")
    require(type(s["legs"]) is list and all(type(row) is dict and {"dest","way","weather"} <= row.keys()
            for row in s["legs"]), "AH_ROUTE")
    require(all(token(k) and v in LAND and v in s["rules"]["terrain"]
                for k, v in s["cells"].items()), "AH_LAND")
    require(all(len(row) == 5 and row[0] in s["cells"] and row[1] in s["cells"]
                and row[0] != row[1] and row[4] in WEATHER for row in s["edges"])
            and len({tuple(r[:2]) for r in s["edges"]}) == len(s["edges"]), "AH_EDGE")
    loc, cp, bp = s["origin"], Fraction(), Fraction()
    for leg in s["legs"]:
        expected = _leg(s, loc, leg["dest"], leg["way"])
        require(canonical(leg) == canonical(expected), "AH_QUOTE")
        cp += Fraction(leg["cp"])
        bp += Fraction(leg["bp"])
        loc = leg["dest"]
    require(loc == s["at"] and cp <= number(s["limit"]) and str(cp) == s["spent"]
            and str(bp) == s["bp"], "AH_ACCOUNT")


def choices(s, actor):
    if actor != s["side"] or s["done"]:
        return
    for a, b, _, link, _ in s["edges"]:
        if a != s["at"] or s["delta_hold"]:
            continue
        for way in (["", link] if link else [""]):
            try:
                leg = _leg(s, a, b, way)
            except ValueError as error:
                if not str(error).startswith(("ILLEGAL_", "UNRESOLVED_")):
                    raise
                continue
            if number(s["spent"]) + Fraction(leg["cp"]) <= number(s["limit"]):
                yield "STEP", [b, way]
    yield "STOP", []


def observe(s, actor):
    return {k: s[k] for k in ("at", "spent", "bp", "done")} if actor == s["side"] else {}


def apply(s, actor, op, args, roll):
    if op == "STOP":
        s["done"] = True
        return
    leg = _leg(s, s["at"], *args)
    s["legs"].append(leg)
    s["at"] = leg["dest"]
    for k, cost in (("spent", "cp"), ("bp", "bp")):
        s[k] = str(number(s[k]) + number(leg[cost]))
