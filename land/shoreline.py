"""CH. Compare a held physical side. No new map cells or entry rights."""
import re

from . import junctions, passages, terrain
from .kernel import require


# A rail overlay is recorded but never used for a land tariff.
_MULTI = {"h":("d","track",""),"i":("u","track",""),
          "j":("U","track",""),"k":("D","track",""),
          "f":("0","track","rail"),"l":("0","track","unfinished"),
          "g":("0","road","rail")}
_ID = "[YPNO]"
_SURFACE = "[CGSVRMDETWX?]"
_MARK = "[0trwsuUdDchijkflgx?]"


def _check(s, odd):
    fmt = (_ID*4+_SURFACE*4+_MARK*2 if odd else
           (_ID+"-")*2+(_SURFACE+"-")*2+_MARK+"-")
    require(type(s) is str and re.fullmatch(fmt,s) and all(
        v != "O" or s[4+i] in "X?" for i,v in enumerate(s[:4])),"CH_FORMAT")


def inspect(x, previous, a, b, index):
    """The host verifies both source strips and their BJ record before use."""
    require(type(previous) is list and len(previous) == 2,"CH_EARLIER")
    earlier = passages.segments(x,*previous)
    require(type(index) is int and 0 <= index < len(earlier)
            and earlier[index]["reason"],"CH_COHORT")
    odd = len(earlier) == 2
    for s in a,b:
        _check(s,odd)
    # The shared position has two physical impressions, even on the outer leg.
    p,q = (((0,),(1,2)),((1,2),(3,)))[index] if odd else ((0,),(2,))
    relevant = p+q
    def assessment(basis,why="",**fields):
        return dict(basis=basis,reason=why,access=False,**fields)

    def supported(i,c):
        # A single prior match suffices only in the absence of a unanimous conflict.
        readings = [(x.first[i],x.second[i]),(previous[0][i],previous[1][i])]
        return (any(c in pair for pair in readings)
                and all(not (r == t and r not in ("?",c)) for r,t in readings))

    for endpoint in p,q:
        if all(a[i] == b[i] == "O" and supported(i,"X") for i in endpoint):
            return assessment("ABSENT")
        if all("O" not in (a[i],b[i]) and a[i+4] == b[i+4] == "X"
               and supported(i,"X") for i in endpoint):
            return assessment("WATER")
    if any(a[i] not in "YP" or b[i] not in "YP" for i in relevant):
        return assessment("HOLD","NUMBER")
    if any(a[i+4] != b[i+4] or a[i+4] not in junctions._GROUND
           or not supported(i,a[i+4]) for i in relevant):
        return assessment("HOLD","SURFACE")
    if odd and a[5] != a[6]:
        return assessment("HOLD","OVERLAP")
    k = 8+index
    mark = a[k]
    if mark != b[k] or mark not in (*passages._KINDS,*_MULTI):
        return assessment("HOLD","MARK")
    prior = "c" if mark in _MULTI else mark
    if (prior not in [r[k-4] for r in previous]
            or str(int(mark != "0")) not in (x.first[k-4],x.second[k-4])):
        return assessment("HOLD","PREVIOUS_MARK")
    if mark in _MULTI:
        obstacle,link,rail = _MULTI[mark]
        compatible = {"?","c","t" if link == "track" else "r"}
        compatible.add("l" if rail else obstacle)
        if any(r[k-4] not in compatible for r in previous):
            return assessment("HOLD","COMPOUND")
    else:
        link = passages._SLOTS.get(mark,"")
        obstacle,rail = ("0" if link else mark),""
    basis = "PRINT" if all(a[i] == b[i] == "Y" for i in relevant) else "SLOT"
    return assessment(basis,origin=junctions._GROUND[a[4+p[0]]],
                      destination=junctions._GROUND[a[4+q[0]]],
                      obstacle=obstacle,link=link,rail=rail)


def quote(x, previous, a, b, index, rules, side, motor, *, reverse=False, way=""):
    """A cost comparison at a physical slot only. It cannot authorize a move."""
    r = inspect(x,previous,a,b,index)
    require(type(reverse) is bool,"CH_DIRECTION")
    require(r["basis"] != "ABSENT","ILLEGAL_OFF_MAP")
    require(r["basis"] != "WATER","ILLEGAL_WATER")
    require(r["basis"] in ("PRINT","SLOT"),"UNRESOLVED_CH_"+r["reason"])
    start,end,mark = r["origin"],r["destination"],r["obstacle"]
    if reverse:
        start,end,mark = end,start,passages._BACK.get(mark,mark)
    return terrain.quote(rules,side,"line",motor,start,end,passages._KINDS[mark],
                         r["link"],way,"normal")
