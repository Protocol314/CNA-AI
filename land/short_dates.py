"""CB. Resolve a pair of short windows without changing the source or earlier runs.

A splice in the short clause is evidence of an extra string only. A dated
end in the longer clause and a stop on the game track remain independent.
"""
from copy import deepcopy

from . import scenarios
from .calendar import _date
from .kernel import SIDES, canonical, digest, integer, require


def _index(v):
    require(type(v) is list and len(v) == 3 and all(integer(x,1) for x in v)
            and v[1] <= 12 and v[2] <= 4,"CB_WEEK")
    return v[0]*48+4*(v[1]-1)+v[2]-1


def reconcile(v,*,expected):
    """Host-only reading shared by both scenarios and both initiative policies."""
    require(type(v) is dict and set(v) == {"weeks","start","duration","first","final",
            "track","holder","campaign","later"} and digest(v) == expected,"CB_SOURCE")
    weeks = v["weeks"]
    require(type(weeks) is list and 1 <= len(weeks) <= 111,"CB_LIMIT")
    stamps = [_index(row) for row in weeks]
    require(stamps == list(range(stamps[0],stamps[0]+len(stamps))),"CB_GAP")
    start,first,final,track = (v[k] for k in ("start","first","final","track"))
    require(_date(start) and start[1] == 1 and _date(v["campaign"]) and
            v["campaign"] == [len(weeks),3] and integer(v["duration"],1)
            and v["holder"] == "AX?" and v["later"] == "NORMAL","CB_HEADERS")
    require(type(track) is list and len(track) == 3 and all(map(_date,track)) and
            track[0] == start <= track[1] < track[2] < v["campaign"] and
            type(first) is list and len(first) == 2 and all(_date(d) and
            start <= d <= v["campaign"] for d in first) and first[0] < first[1],
            "CB_TRACK")
    short = [start[0]+v["duration"]-1,3]
    require(short in first and short == track[1],"UNRESOLVED_CB_WEEK")
    require(type(final) is list and len(final) == 4 and _index(final[:3]) in stamps
            and integer(final[3],1) and final[3] <= 3,"CB_DATED_END")
    text = [weeks.index(final[:3])+1,final[3]]
    require(short < text < v["campaign"],"CB_ORDER")
    # Preserve both strings even when one coincides with the other scenario.
    row = dict(input=v,source=expected,short=short,unsupported=[d for d in first if d != short],
               long={"TEXT":text,"CALENDAR":track[2]},strict=False)
    return deepcopy(row) | dict(seal=digest(row))


def choose(plan,case,*,policy="",roll):
    require(type(plan) is dict and {"input","source"} <= plan.keys() and
            canonical(plan) == canonical(reconcile(plan["input"],expected=plan["source"])),
            "CB_PLAN")
    v = plan["input"]
    require(case in ("63.91","63.92") and type(roll) is bool,"CB_CASE")
    if case == "63.91":
        require(not policy and type(policy) is str,"CB_DURATION")
        ends,stop,policy = v["first"],plan["short"],"CALENDAR"
    else:
        ends,stop = [plan["long"]["TEXT"]],plan["long"]["CALENDAR"]
        require((ends == [stop] and policy == "") or
                (ends != [stop] and policy in ("TEXT","CALENDAR")),"UNRESOLVED_CB_END")
    return scenarios.window(case,v["start"],ends,[v["start"],stop],v["holder"],v["start"],
                            mode="COMBINED",roll=roll,select=policy,later=v["later"])


def _hash(value):
    return type(value) is str and len(value) == 64 and not set(value).difference("0123456789abcdef")


def _check_record(plan,r,policy):
    require(type(r) is dict and r.keys() == {"window","seed","origin","close","reason"}
            and type(r["window"]) is dict and "roll" in r["window"] and integer(r["seed"])
            and r["seed"] < 2**63 and _hash(r["origin"]) and
            r["reason"] == "UNRESOLVED_BE_INVENTORY","CB_RECORD")
    w = choose(plan,"63.92",policy=policy,roll=r["window"]["roll"])
    rows = r["close"]
    require(canonical(w) == canonical(r["window"]) and type(rows) is list
            and len(rows) == w["length"],"CB_WINDOW")
    previous = ""
    for i,row in enumerate(rows):
        slot = scenarios.at(w,i)
        date = slot["date"]
        require(type(row) is dict and row.keys() == {"at","holder","first","effects","commands","draws"}
                and _date(row["at"]) and row["at"] == date and row["first"] in SIDES
                and row["holder"] in SIDES and all(_hash(row[k]) for k in ("effects","commands","draws")),
                "CB_RECEIPT")
        if slot["initiative"] in SIDES:
            require(row["holder"] == slot["initiative"],"CB_FIRST")
        elif date[1] > 1:
            require(row["holder"] == previous,"CB_CARRY")
        previous = row["holder"]


def commands(events):
    return (digest([[e[k] for k in ("version","id","actor","action","args")] for e in events]),
            digest([e["draws"] for e in events]))


def boundary(plan,text,calendar,*,expected):
    """Compare closed trials with an external receipt for the full pair."""
    require(type(plan) is dict and "seal" in plan and digest([plan["seal"],text,calendar])
            == expected,"CB_WITNESS")
    _check_record(plan,text,"TEXT")
    _check_record(plan,calendar,"CALENDAR")
    require(text["seed"] == calendar["seed"] and text["origin"] == calendar["origin"] and
            text["window"]["roll"] == calendar["window"]["roll"],"CB_PAIR")
    a,b = text["close"],calendar["close"]
    shared = min(len(a),len(b))
    require(canonical(a[:shared]) == canonical(b[:shared]),"CB_DIVERGENCE")
    longer = "TEXT" if len(a) > len(b) else "CALENDAR"
    tail = (a if len(a)>len(b) else b)[shared:]
    extra = [r["at"].copy() for r in tail]
    return dict(status="UNRESOLVED",shared=shared,extra=extra,longer=longer,
                prefix=digest(a[:shared]),tail=digest(tail),witness=expected,strict=False)
