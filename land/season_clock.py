"""BQ. Run the weather clock against independently authenticated calendar dates."""
from copy import deepcopy
from hashlib import sha256
import json
import re

from . import weather
from .kernel import SIDES, canonical, digest, integer, require, token

name = "BQ/weather-clock-v1"
_ORDER = ("spring","summer","fall","winter")
_POLICIES = ("COMMON","TEXT","EXAMPLE")
_EFFECTS = {"demand","flight","construction","weather"}


def _week(month,n):
    require(integer(month,1) and month <= 12 and integer(n,1) and n <= 4, "BQ_WEEK")
    return (month-1)*4+n-1


def _span(row):
    require(type(row) is list and len(row) == 4,"BQ_SPAN")
    return _week(*row[:2]),_week(*row[2:])


def _seasons(rows):
    require(type(rows) is list and len(rows) == len(_ORDER),"BQ_YEAR")
    result = {}
    for key,x in zip(_ORDER,rows,strict=True):
        first,last = _span(x)
        for n in range((last-first)%48+1):
            week = (first+n)%48
            require(week not in result,"BQ_OVERLAP")
            result[week] = key
        require((last+1)%48 == _span(rows[(_ORDER.index(key)+1)%4])[0],"BQ_SEQUENCE")
    require(len(result) == 48,"BQ_YEAR")
    return result


def _calendar(v,policy):
    require(type(v) is dict and set(v) == {"proof","dates","diff","seasons","examples","locations",
            "rules","calendar","sites","initiative"} and token(v["proof"])
            and re.fullmatch("[0-9a-f]{64}",v["proof"]) and v["diff"] == []
            and type(v["dates"]) is list and 1 <= len(v["dates"]) <= 111
            and type(v["locations"]) is list and len(v["locations"]) == 3
            and all(map(token,v["locations"])) and v["locations"][0] == v["locations"][2]
            and policy in _POLICIES, "BQ_SOURCE")
    rules,body,examples = v["rules"],v["seasons"],v["examples"]
    labels = _seasons(body)
    require(type(examples) is list and len(examples) == 2 and canonical(examples[0]) == canonical(body[0])
            and type(rules) is dict and type(rules["weather"]) is dict
            and set(rules["weather"]) == set(_ORDER),"BQ_EXAMPLE")
    a,b = _span(body[0])
    x,y = _span(examples[1])
    require(x == (a+1)%48 and y == (b+1)%48,"BQ_BOUNDARY")
    candidate = labels | {a:"winter",y:"spring"}
    count = len(v["dates"])
    require(type(v["initiative"]) is list and len(v["initiative"]) == 3*count
            and all(k in SIDES for k in v["initiative"]), "BQ_ACTORS")
    for ranges,end in ((v["calendar"],count),(rules["seasons"],count-1)):
        require(type(ranges) is dict and ranges.keys() <= set(_ORDER),"BQ_DATES")
        for spans in ranges.values():
            require(type(spans) is list and all(type(s) is list and len(s) == 2
                    and integer(s[0],1) and integer(s[1],1) and s[0] <= s[1] <= end
                    for s in spans),"BQ_DATES")
    out,prev = [],None
    for gt,row in enumerate(v["dates"],1):
        require(type(row) is list and len(row) == 3 and integer(row[0],1),"BQ_DATE")
        idx = _week(*row[1:])
        stamp = 48*row[0]+idx
        require(prev is None or prev+1 == stamp,"BQ_CLOCK")
        prev = stamp
        direct,other = labels[idx],candidate[idx]
        require(weather._season(v["calendar"],gt) == direct,"BQ_DATES")
        printed = weather._season(rules["seasons"],gt) if gt < count else None
        chosen = direct if policy == "TEXT" or direct == other else other if policy == "EXAMPLE" else None
        out.append(dict(printed=printed,text=direct,example=other,selected=chosen))
    return out


def _tick(s,v):
    i = s["elapsed"]
    require(integer(i) and i <= 3*len(s["weeks"]),"BQ_CURSOR")
    if i == 3*len(s["weeks"]):
        return "END",None,None
    date = [i//3+1,i%3+1]
    if s["weeks"][i//3]["selected"] is None:
        return "UNRESOLVED",date,None
    return "WEATHER",date,v["initiative"][i]


def opening(v, *, policy, expected):
    require(digest(v) == expected,"BQ_MANIFEST")
    try:
        weeks = _calendar(v,policy)
        # AV reserves its extended representation for fractions grown over successive OS.
        for c in v["sites"].values():
            for k in ("water","fuel","carried","consumed"):
                val = str(c.get(k,0))
                require(len(val) <= 96 and re.fullmatch(r"[0-9]+(?:/[1-9][0-9]*)?",val),
                        "BQ_INITIAL_QUANTITY")
        for season in _ORDER:
            weather.opening(date=[1,1],initiative=v["initiative"][0],rules=v["rules"],
                            sites=v["sites"],dev_season=season)
    except (KeyError,TypeError,IndexError,AttributeError) as exc:
        raise ValueError("BQ_SCHEMA") from exc
    s = dict(source=canonical(v).decode("ascii"),manifest=expected,policy=policy,weeks=weeks,
             seal=digest([expected,policy,weeks]),elapsed=0,last=None,sites=deepcopy(v["sites"]),
             receipts=digest([policy,expected]))
    s["phase"],s["date"],s["actor"] = _tick(s,v)
    return s


def validate(s):
    require(type(s) is dict and set(s) == {"source","manifest","policy","weeks","seal","elapsed",
            "last","sites","receipts","phase","date","actor"} and type(s["source"]) is str
            and sha256(s["source"].encode()).hexdigest() == s["manifest"]
            and s["seal"] == digest([s["manifest"],s["policy"],s["weeks"]]),"BQ_SEAL")
    v = json.loads(s["source"])
    require(type(v) is dict and type(v.get("sites")) is dict and type(v.get("initiative")) is list
            and type(s["weeks"]) is list and 1 <= len(s["weeks"]) <= 111
            and len(v["initiative"]) == 3*len(s["weeks"])
            and all(type(w) is dict and "selected" in w for w in s["weeks"]), "BQ_SCHEMA")
    require(_tick(s,v) == (s["phase"],s["date"],s["actor"])
            and type(s["sites"]) is dict and s["sites"].keys() == v["sites"].keys(),"BQ_STATE")


def validate_initial(s):
    require(canonical(s) == canonical(opening(json.loads(s["source"]),policy=s["policy"],
                                             expected=s["manifest"])),"BQ_REPLAY")


def observe(s, actor):
    return dict(date=s["date"],phase=s["phase"],actor=s["actor"],last=s["last"])


def choices(s, actor):
    if s["phase"] == "WEATHER" and actor == s["actor"]:
        yield "determine",[]


def apply(s, actor, op, args, dice):
    require((op,args) in choices(s,actor),"BQ_ORDER")
    v = json.loads(s["source"])
    row = s["weeks"][s["elapsed"]//3]["selected"]
    sites = {k:{a:b for a,b in c.items() if a not in _EFFECTS} for k,c in s["sites"].items()}
    sky = weather.opening(date=s["date"],initiative=actor,rules=v["rules"],sites=sites,dev_season=row)
    weather.apply(sky,actor,"DETERMINE",[],dice)
    weather.validate(sky)
    s["sites"] = sky["sites"]
    s["last"] = weather.observe(sky,actor) | {"dice":sky["dice"],"policy":s["policy"]}
    s["receipts"] = digest([s["receipts"],actor,s["last"],s["sites"]])
    s["elapsed"] += 1
    s["phase"],s["date"],s["actor"] = _tick(s,v)
