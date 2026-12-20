"""BJ. Read-only, local costs of independently checked physical hexsides."""
import json
import re

from . import atlas, borders, junctions, terrain
from .kernel import require, token


_KINDS = {"0":"", "t":"track", "r":"road", "w":"wadi", "s":"ridge",
          "u":"up", "d":"down", "U":"cliff_up", "D":"cliff_down"}
_BACK = {"u":"d", "d":"u", "U":"D", "D":"U"}
_SLOTS = {"t":"track", "r":"road"}


def _detail(v, odd):
    cell = r"[CGSVRMDETWX?]"
    link = r"[0trwsuUdDc?lx]"
    pattern = cell*4+link*2 if odd else cell+"-"+cell+"-"+link+"-"
    require(type(v) is str and re.fullmatch(pattern, v), "BJ_FORMAT")


def _segment(x, a, b, labels, sites, mark, masked):
    i,j = sites
    common = dict(start=labels[i], end=labels[j])
    if x.source in junctions._HOLD or i == 0 and masked:
        return common | dict(reason="NUMBER_OR_COAST")
    for k in ((0,2) if mark is None else (i,j,1,2)):
        if (a[k] != b[k] or a[k] not in junctions._GROUND
                or a[k] not in (x.first[k],x.second[k])):
            return common | dict(reason="TERRAIN")
    if mark is not None and a[1] != a[2]:
        return common | dict(reason="OVERLAP")
    pos = 4 if mark is None else mark
    f = a[pos]
    if f != b[pos] or f not in _KINDS:
        return common | dict(reason="MARK")
    expected = "0" if f == "0" else "1"
    if expected not in (x.first[pos],x.second[pos]):
        return common | dict(reason="PRIOR_MARK")
    return common | dict(origin=junctions._GROUND[a[i]], destination=junctions._GROUND[a[j]],
                         symbol=f, reason="")


def segments(x, first, second):
    """Canonical stops use the western label for the shared central hex."""
    require(type(x) is junctions.Junction and type(x.evidence) is bytes, "BJ_PROOF")
    proof = json.loads(x.evidence)
    require(type(proof) is list and len(proof) == 3 and x == junctions.inspect(*proof)
            and x.reason and x.source != "OUTSIDE", "BJ_COHORT")
    odd = int(x.key[2:]) % 2
    for v in (first,second):
        _detail(v, odd)
    row = proof[0]
    masked = (x.source == "PAIR_ONLY" and row["history"][-1]["adjacent_labels"][0] == "?"
              or x.source == "CLOSED_PAIR"
              and row["history"][-1]["cells"][0]["number"] == "MASKED")
    labels = row["slots"] + [x.key[1]+x.key[2:]+"02"]
    if not odd:
        return [_segment(x, first, second, labels, (0,2), None, masked)]
    return [_segment(x, first, second, labels, (0,1), 4, masked),
            _segment(x, first, second, labels, (1,3), 5, masked)]


def step(x, first, second, rules, side, motor, start, end, *, way="", kind="line"):
    """One side only. No claim of route continuity, clearance or attached strength."""
    require(token(start) and token(end), "BJ_ENDPOINT")
    for row in segments(x, first, second):
        if {row["start"], row["end"]} == {start, end}:
            require(not row["reason"], "UNRESOLVED_BJ_" + row["reason"])
            a,b = row["origin"], row["destination"]
            f = row["symbol"]
            if start == row["end"]:
                a,b,f = b,a,_BACK.get(f,f)
            obstacle = "" if f in _SLOTS else _KINDS[f]
            return terrain.quote(rules, side, kind, motor, a,b, obstacle,
                                 _SLOTS.get(f, ""), way, "normal")
    raise ValueError("BJ_NO_EDGE")


def cliff(correction, flanks, a, b):
    """Both flank readings face the second lexically sorted endpoint."""
    require(type(correction) is dict, "BJ_CORRECTION")
    pair = borders.held_edge(correction)
    require(type(flanks) is list and len(flanks) == 2
            and all(token(k) and borders._LABEL.fullmatch(k) and
                    all(atlas.printed_neighbors(k, t) for t in pair) for k in flanks)
            and flanks[0] != flanks[1] and all(token(s) and re.fullmatch(r"[UD?]{2}", s)
                                                for s in (a,b)), "BJ_FLANKS")
    high = None
    if a == b and a in ("UU","DD"):
        high = pair[int(a == "UU")]
    return dict(pair=pair, flanks=sorted(flanks), candidate=high, approved=False)
