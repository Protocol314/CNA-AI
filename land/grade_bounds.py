"""CM. Sensitivity of the size shift to unresolved shell classifications.

The host supplies the current strengths and complete *structural* history.
This projection neither allocates losses nor authorizes participation.
"""
from copy import deepcopy
from itertools import groupby, product

from . import encounter, grades, hierarchy
from .kernel import SIDES, digest, integer, require, token

_INPUT = {"proof","units","pair","events","at","attacker","parties","points","sizes"}
_RANK = {"company":1,"battalion":2,"brigade":3,"brigade2":3,"brigade3":3,"division":4}
_CELLS = {("division",s) for s in ("brigade2","brigade3","battalion","company")} | {
    ("brigade","battalion"), ("brigade","company"), ("battalion","company"),
}


def _structural(v):
    selected = hierarchy.snapshot(v["units"],v["events"],v["at"])
    # AO validates all atomic operations, including future timestamps. Check
    # BO-specific invariants even in batches not visible at the given time.
    data = dict(units=deepcopy(v["units"]),pair=v["pair"],proof=v["proof"])
    grades._check(data)
    for _,batch in groupby(v["events"],lambda e:e["time"]):
        for e in batch:
            data["units"][e["unit"]][e["relation"]] = e["after"]
        grades._check(data)
    data["units"] = selected
    return selected,grades.assess(data,expected=digest(data))


def _largest(party,side,units,by_unit,points):
    require(type(party) is list and party and all(token(k) and k in units
            and units[k]["side"] == side and units[k]["attached"] is None for k in party)
            and len(set(party)) == len(party),"CM_PARTY")
    options = []
    for k in party:
        level,shell = units[k]["level"],by_unit[k]["shell"]
        sizes = set()
        if shell is not True:
            sizes.add("brigade"+str(points[k]) if k in points else level)
        if shell is not False:
            sizes.add(grades._DOWN[level])
        options.append(sizes)
    # The direct roots have disjoint attachment trees. Select a possible
    # maximum iff every other tree admits an equal or lower candidate.
    floor = max(min(_RANK[s] for s in group) for group in options)
    return sorted({s for group in options for s in group if _RANK[s] >= floor})


def compare(v, *, expected):
    require(digest(v) == expected,"CM_MANIFEST")
    require(type(v) is dict and set(v) == _INPUT and v["attacker"] in SIDES
            and type(v["parties"]) is dict and set(v["parties"]) == set(SIDES),"CM_INPUT")
    rows = v["sizes"]
    require(type(rows) is list and len(rows) == len(_CELLS)
            and all(type(r) is list and len(r) == 3 and token(r[0]) and token(r[1])
                    and integer(r[2],1) for r in rows)
            and {(a,b) for a,b,_ in rows} == _CELLS,"CM_TABLE")
    units,report = _structural(v)
    points = v["points"]
    require(type(points) is dict and all(k in units and units[k]["level"] == "brigade"
            and integer(n) and n in (2,3) for k,n in points.items()),"CM_POINTS")
    by_unit = report["grades"]
    direct = {k:[] for k,u in units.items() if u["role"] == "hq"}
    for uid in sorted(units):
        parent = units[uid]["attached"]
        if parent is not None and units[uid]["level"] == grades._DOWN[units[parent]["level"]]:
            direct[parent].append(uid)
    largest = {side:_largest(v["parties"][side],side,units,by_unit,points) for side in SIDES}
    attack = v["attacker"]
    other, = (k for k in SIDES if k != attack)
    shifts,missing = set(),[]
    for a,b in product(largest[attack],largest[other]):
        if {a,b} == {"division","brigade"}:
            missing.append([a,b])
            continue
        shifts.add(encounter.clash["_size"](a,b,v))
    agreed = next(iter(shifts)) if len(shifts) == 1 and not missing else None
    return dict(largest=largest,direct=direct,shifts=sorted(shifts),missing=missing,
                pending=report["unresolved"],agreed=agreed,snapshot=report["manifest"],
                approved=False,strict="UNRESOLVED")
