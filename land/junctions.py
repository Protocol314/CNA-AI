"""BI. Same-row DEV checks from two independently recorded boundary strips.

Identifiers, source provenance and any map permissions belong to the host.
An accepted row describes geometry, not a unit's right to enter the hex.
"""
from dataclasses import dataclass, replace
from fractions import Fraction
import json
import re

from . import stacking, terrain
from .kernel import canonical, integer, require, token


_GROUND = dict(zip("CGSVRMDETW", terrain.LAND, strict=True))
_JOIN = ("ALIAS", "CLOSED_PAIR", "OPEN_PAIR", "CANDIDATE", "PAIR_ONLY")
_HOLD = ("OUTSIDE", "COAST", "OBSCURED", "OPEN_SCAN", "OUTLINE_ONLY", "KEEP_SEPARATE")
_SIMPLE = "PROVISIONAL_ADJACENCY"


@dataclass(frozen=True)
class Junction:
    key: str
    source: str
    first: str
    second: str
    stops: tuple
    ground: tuple
    reason: str
    evidence: bytes = b""


def _decode(key, source, a, b):
    require(token(key) and re.fullmatch(r"(?:AB|BC|CD|DE)(?:0[1-9]|[1-5][0-9]|60)", key),
            "BI_ID")
    odd = int(key[2:]) % 2
    pattern = r"[CGSVRMDETWX?]"
    pattern = (pattern*4 + r"[01?X]{2}" if odd else
               pattern + "-" + pattern + r"-[01?X]-")
    require(all(type(x) is str and re.fullmatch(pattern, x) for x in (a,b)), "BI_STRIP")
    require(source in (*_JOIN, *_HOLD, _SIMPLE)
            and (source != _SIMPLE if odd else source not in _JOIN), "BI_PARITY")
    common = key, source, a, b
    if source in _HOLD:
        return Junction(*common, (), (), source)
    if a[:4] != b[:4] or any(c in a[:4] for c in "?X"):
        return Junction(*common, (), (), "TERRAIN")
    if odd and a[1] != a[2]:
        return Junction(*common, (), (), "DIFFERENT_SURFACE")
    west, east = key[0]+key[2:], key[1]+key[2:]
    labels = (west+"33", west+"34", east+"02") if odd else (west+"33", east+"01")
    grounds = tuple(_GROUND[a[i]] for i in ((0,1,3) if odd else (0,2)))
    flags = a[4:] + b[4:]
    reason = "FEATURE" if any(c in flags for c in "1?X") else ""
    return Junction(*common, labels, grounds, reason)


def inspect(row, a, b):
    require(type(row) is dict and row.get("hold") == "H01" and row.get("strict") == "UNRESOLVED"
            and all(row.get(k) is False for k in ("placement", "movement", "merge", "create_cell")),
            "BI_P1_STATUS")
    key, source = row.get("id"), row.get("decision")
    x = _decode(key, source, a, b)
    labels = [key[i]+key[2:]+tail for i,tail in ((0,"33"), (0,"34"), (1,"01"))]
    require(row.get("slots") == labels, "BI_SLOTS")
    masked = False
    if source in ("PAIR_ONLY", "CLOSED_PAIR"):
        history = row.get("history")
        require(type(history) is list and history and type(history[-1]) is dict
                and history[-1].get("id") == key, "BI_LINEAGE")
        last = history[-1]
    if source == "PAIR_ONLY":
        require(last.get("printed_pair") is True and last.get("review") == source
                and last.get("reader") in (["YCL","YCL","Y?L"], ["?CL","YCL","Y?L"])
                and last.get("adjacent_labels") == last["reader"][0][0]+"Y",
                "BI_PAIR")
        masked = last["reader"][0] != "YCL"
    elif source == "CLOSED_PAIR":
        cells = last.get("cells")
        require(last.get("decision") == source and last.get("review") == "PRINT_PAIR"
                and type(cells) is list and len(cells) == 3 and all(
                    type(c) is dict and c.get("slot") == labels[i]
                    and c.get("closure") == "C" and c.get("surface") == "L"
                    and (c.get("number") == "BOTH" or
                         i == 0 and c.get("number") in ("CORROBORATED","MASKED"))
                    for i,c in enumerate(cells)), "BI_CELLS")
        masked = cells[0]["number"] == "MASKED"
    if x.stops and masked:
        x = replace(x, stops=x.stops[1:], ground=x.ground[1:], reason="UNCERTAIN_NUMBER")
    return replace(x, evidence=canonical([row, a, b]))


def _check(x):
    require(type(x) is Junction and type(x.evidence) is bytes, "BI_CHANGED")
    proof = json.loads(x.evidence)
    require(type(proof) is list and len(proof) == 3 and x == inspect(*proof), "BI_CHANGED")
    require(x.stops, "UNRESOLVED_BI_" + x.reason)


def cross(x, rules, side, motor, origin, *, kind="line", weather="normal"):
    """Ordinary, unmined approaches only. No through-road or diagonal discount."""
    _check(x)
    require(not x.reason, "UNRESOLVED_BI_" + x.reason)
    require(origin in (x.stops[0], x.stops[-1]), "BI_APPROACH")
    path = x.ground if origin == x.stops[0] else x.ground[::-1]
    cp = bp = Fraction()
    for a,b in zip(path, path[1:]):
        c,p = terrain.quote(rules, side, kind, motor, a, b, "", "", "", weather)
        cp += c
        bp += p
    return cp, bp


def stop(x, rules, units):
    """Check only stationary stack limits, combining names before parent resolution."""
    _check(x)
    require(type(units) is dict and type(rules) is dict and type(rules.get("terrain")) is dict,
            "BI_INPUT")
    alias = {k:k for k in x.stops}
    if any(site.endswith("34") for site in x.stops):
        alias[x.key[1]+x.key[2:]+"01"] = x.key[0]+x.key[2:]+"34"
    normalized = {}
    for uid, u in units.items():
        require(type(u) is dict and token(u.get("at")) and u["at"] in alias
                and u.get("on_route") is False and type(u.get("garrison", "")) is str,
                "BI_OCCUPANT")
        p = dict(u, at=alias[u["at"]])
        if u.get("garrison"):
            p["garrison"] = alias.get(u["garrison"], u["garrison"])
        normalized[uid] = p
    placed = {}
    for site, ground in zip(x.stops, x.ground, strict=True):
        if any(u["at"] == site for u in normalized.values()):
            r = rules["terrain"].get(ground)
            require(type(r) is list and len(r) >= 4 and integer(r[3]), "BI_LIMIT")
            placed[site] = stacking.check(normalized, site, r[3], rules.get("route_stack"),
                                          rules.get("company_max"), city=ground == "city")
    return placed
