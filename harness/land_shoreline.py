"""CH. Re-evaluate the retained BJ cases and compare with an independent tariff."""
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import LOCAL, _raw, index
from land_junctions import read
from land_mixed import _read
from land_passages import _BASE
from land_siting import archive
from land_terrain import _tables
from land import passages, shoreline, terrain
from land.kernel import SIDES, digest, require

_PINS = dict(first="d3ee868dab4214d8307da5b199d32d44dc1f7dd47504dd686b2e54af97eafd67",
             second="2bc3fb77b1ad66cdd72d692162e0082fddfcbde6aa075559bea4ceb4b27471c2")
_BJ = "e5c6fd3cdd5823702c5b15c96750e22ab7a210fda6b516f57fe40f41a3643469"


def readings():
    rules, = (LOCAL/"originals").rglob("*LandGameRules*.pdf")
    _raw(rules,index("sources",13)["land-rules"]["sha256"])
    for key,pin in _PINS.items():
        record = _read("p2-ch/"+key,pin)
        require(record["reader"] == key,"CH_READERS")
        yield record["values"]


def _oracle(s,i,rules,motor,back,way):
    land = [terrain.LAND["CGSVRMDETW".index(z)] for z in s[4:8] if z != "-"]
    start,end = (land[0],land[1]) if not i else (land[2],land[3])
    mark = s[8+i]
    if motor and "salt" in (start,end) and "line" not in rules["salt_allowed"]:
        if way == "road":
            return "UNRESOLVED_SALT_ROAD"
        if way != "track":
            return "ILLEGAL_SALT"
    incline = {"j":"U","k":"D","i":"u","h":"d"}.get(mark,mark)
    if back:
        incline = {"U":"D","D":"U","u":"d","d":"u"}.get(incline,incline)
    if motor and (incline == "U" or incline == "D" and way != "track"):
        return "ILLEGAL_ESCARPMENT"
    feature = {"U":"cliff_up","D":"cliff_down","u":"up","d":"down","s":"ridge",
               "w":"wadi"}.get(incline)
    def calc(col):
        if way == "road":
            return str(Fraction(rules["road"][col]))
        base = Fraction(rules["terrain"][start if back else end][col])
        edge = Fraction(rules["crossing"][feature][col]) if feature else 0
        if way == "track":
            base *= Fraction(rules["track_factor"])
            if not (incline == "D" and motor):
                edge *= Fraction(rules["track_factor"])
        return str(base+edge)
    return [calc(int(motor)),calc(2) if motor else "0"]


def _compare(x,prior,a,b,i,rules,r):
    ways = [""]
    allowed = r["basis"] in ("PRINT","SLOT")
    if allowed:
        m = a[8+i]
        require(m == b[8+i],"CH_COMPARE")
        if m in "thijkfl":
            ways.append("track")
        if m in "rg":
            ways.append("road")
        require(r["link"] == ways[-1],"CH_LINK")
    for side,motor,back,way in product(SIDES,(False,True),(False,True),ways):
        if allowed:
            expect = _oracle(a,i,rules,motor,back,way)
        else:
            expect = {"WATER":"ILLEGAL_WATER","ABSENT":"ILLEGAL_OFF_MAP",
                      "HOLD":"UNRESOLVED_CH_"+r["reason"]}[r["basis"]]
        try:
            result = list(map(str,shoreline.quote(x,prior,a,b,i,rules,side,motor,
                                                  reverse=back,way=way)))
        except ValueError as exc:
            result = str(exc)
        require(result == expect,"CH_TARIFF")
        yield [side,motor,back,way,result]


def run():
    a,b = readings()
    before = {r["id"]:r for r in archive("BI",_BASE)}
    edges = {r["key"]:r for r in archive("BJ",_BJ)[1:]}
    pending = {k for k,e in edges.items() if any(v["reason"] for v in e["sides"])}
    require(len(pending) == 33 and set(a) == set(b) == pending,"CH_POPULATION")
    rules,_ = _tables()
    count,reasons,status = Counter(),Counter(),Counter()
    records = []
    for k,x,src,_,_ in read():
        if k not in pending:
            continue
        prior = edges[k]["readings"]
        require(before[k]["previous"] == digest(src) and before[k]["observed"] == [x.first,x.second]
                and passages.segments(x,*prior) == edges[k]["sides"],"CH_PREVIOUS")
        for i,side in enumerate(edges[k]["sides"]):
            if not side["reason"]:
                continue
            r = shoreline.inspect(x,prior,a[k],b[k],i)
            require(not r["access"] and r == shoreline.inspect(x,prior,b[k],a[k],i),"CH_SYMMETRY")
            count[r["basis"]] += 1
            if r["reason"]:
                reasons[r["reason"]] += 1
            checks = list(_compare(x,prior,a[k],b[k],i,rules,r))
            for *_,v in checks:
                status["quote" if type(v) is list else v] += 1
            records.append(dict(key=k,index=i,prior=side,assessment=r,checks=checks,
                                observations=[a[k],b[k]]))
    require(sum(count.values()) == len(records) == 51 and
            sum(reasons.values()) == count["HOLD"],"CH_TOTAL")
    return dict(rows=len(a),differences=sum(a[k]!=b[k] for k in pending),
                sides=len(records),basis=dict(count),reasons=dict(reasons),checks=sum(status.values()),
                outcomes=dict(status),strict_grants=0,anchor=digest(records)),records
