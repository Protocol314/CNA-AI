"""CS. One sealed SAS route, one facility and no independent air operations."""
from copy import deepcopy
from hashlib import sha256
import json
import re

from . import objectives, season_clock, special
from .kernel import canonical, digest, integer, require, token

name = "CS/commando-v1"
_PARAMS = {"base","air_cost","sea_block","sea_cost","supply_duration","raid_gap",
           "raid_cost","escort_cpa","training_period","replacement_cost"}
_METHODS = ("DOWN","UP","NEAREST")


def _check(v):
    require(type(v) is dict and v.keys()=={"proof","dates","rules","first","previous","mode",
            "motor","distance","coastal","stages","air","toe","maximum","reserve","trained",
            "loss","refit"} and token(v["proof"]) and re.fullmatch("[0-9a-f]{64}",v["proof"]),
            "CS_SOURCE")
    r = v["rules"]
    require(type(r) is dict and r.keys()==_PARAMS | {"faces","sas"}
            and all(integer(r[k],1) for k in _PARAMS) and r["base"]<r["escort_cpa"],"CS_RULES")
    # Validate the entire table even for an empty airfield.
    objectives.planes(r,1,{"probe":100})
    require(type(v["air"]) is dict and all(token(t) and type(makes) is dict and makes
            and all(token(m) and integer(n,1) for m,n in makes.items())
            for t,makes in v["air"].items()),"CS_GROUPS")
    require(integer(v["maximum"],1) and integer(v["toe"],1)
            and v["toe"]<=v["maximum"]<=256 and integer(v["reserve"])
            and integer(v["trained"]) and integer(v["loss"]) and v["loss"]<=v["toe"]
            and type(v["refit"]) is bool,"CS_UNIT")
    dates,j,last,stages = v["dates"],v["first"],v["previous"],v["stages"]
    require(type(dates) is list and 1<=len(dates)<=111 and integer(j) and
            (last is None or integer(last) and last<j) and type(stages) is list and stages
            and j+len(stages)<=3*len(dates),"CS_DATES")
    stamp = None
    for d in dates:
        require(type(d) is list and len(d)==3 and integer(d[0],1),"CS_DATE")
        next_stamp = d[0]*48+season_clock._week(*d[1:])
        require(stamp is None or stamp+1==next_stamp,"CS_CALENDAR")
        stamp = next_stamp


def _route(v):
    r = v["rules"]
    quote = special.deploy("SAS",v["mode"],v["distance"],r,coastal=v["coastal"],motor=v["motor"])
    current,plan = None,[]
    for i,w in enumerate(v["stages"]):
        require(type(w) is dict and w.keys()=={"before","after","target","escort",
                "return_home","supplied","train"} and w["target"] in ("guarded","open","away")
                and all(integer(w[k]) for k in ("before","after"))
                and type(w["return_home"]) is bool and type(w["supplied"]) is bool
                and type(w["train"]) is bool,"CS_STAGE")
        automatic = i<quote["supplied"]
        require(automatic or w["supplied"],"UNRESOLVED_CS_SUPPLY")
        group = w["escort"]
        require((group is None or token(group) and not v["motor"])
                and (current is None or current==group),"CS_ESCORT")
        require(current is None or w["target"]=="away","UNRESOLVED_CS_HIDDEN")
        status = special.escort(r,joined=current is None and group is not None,
                                escorted=group is not None,returned=w["return_home"],
                                hidden=current is not None)
        # Join after the attempt. A return is at the end of the escorted leg.
        before = w["before"]+(0 if i else quote["cost"])
        limit = r["base"] if current is None else r["escort_cpa"]
        end = r["base"] if group is None else r["escort_cpa"]
        free = min(limit-before,end-before-w["after"])
        require(free>=0,"UNRESOLVED_CS_COHESION")
        plan.append(dict(automatic=automatic,spent=before+w["after"],free=free,
                         hidden=status["hidden"]))
        current = group if status["hidden"] else None
    require(not v["refit"] or current is None,"CS_ESCORT_REFIT")
    return plan


def opening(v,*,expected):
    require(digest(v)==expected,"CS_MANIFEST")
    _check(v)
    plan = _route(v)
    air = {k:dict(makes) for k,makes in v["air"].items()}
    return dict(source=canonical(v).decode(),manifest=expected,plan=plan,
                seal=digest([expected,plan]),i=0,last=v["previous"],phase="ORDER",held=[],
                hidden=False,spent=0,die=None,air=air,toe=v["toe"],
                reserve=v["reserve"],trained=v["trained"],
                variants={k:deepcopy(air) for k in _METHODS})


def validate(s):
    require(type(s) is dict and set(s)=={"source","manifest","plan","seal","i","last","phase",
            "held","hidden","spent","die","air","toe","reserve","trained","variants"}
            and type(s["source"]) is str and s["seal"]==digest([s["manifest"],s["plan"]])
            and type(s["plan"]) is list and integer(s["i"]) and s["i"]<=len(s["plan"])
            and s["phase"] in ("ORDER","END","UNRESOLVED","REFIT")
            and (s["phase"]=="ORDER")==(s["i"]<len(s["plan"]))
            and all(integer(s[k]) for k in ("reserve","toe","spent","trained"))
            and type(s["held"]) is list and (s["air"] is None)==bool(s["held"])
            and type(s["variants"]) is dict and set(s["variants"])==set(_METHODS)
            and (s["held"] or all(canonical(x)==canonical(s["air"]) for x in s["variants"].values()))
            and sha256(s["source"].encode()).hexdigest()==s["manifest"],"CS_STATE")
    v = json.loads(s["source"])
    require(type(v) is dict and {"toe","first","air","stages","rules","loss","reserve"}<=v.keys()
            and type(v["stages"]) is list and len(s["plan"])==len(v["stages"]),"CS_STATE")
    final = s["i"]==len(s["plan"])
    if s["phase"]=="REFIT":
        require(_eligibility(s,v)>0,"CS_REBUILD")
    if s["phase"] in ("END","UNRESOLVED"):
        require((s["phase"]=="UNRESOLVED")==bool(s["held"]),"CS_DISPUTE")
    gained = s["toe"]-v["toe"]+(v["loss"] if final else 0)
    require(gained>=0 and (gained==0 or v["refit"] and s["phase"] in ("END","UNRESOLVED")
            and v["toe"]>v["loss"] and s["toe"]<=v["maximum"]
            and s["trained"]>=v["rules"]["training_period"])
            and s["reserve"]+gained*v["rules"]["replacement_cost"]==v["reserve"],"CS_POOL")
    end = v["first"]+s["i"]
    attempted = bool(s["i"]) and s["last"]==end-1
    spent = s["plan"][s["i"]-1]["spent"] if s["i"] else 0
    require((integer(s["die"],1) and s["die"]<=v["rules"]["faces"]
             if attempted else s["die"] is None)
            and s["spent"]==spent+int(attempted)*v["rules"]["raid_cost"],"CS_ATTEMPT")
    require(s["hidden"] is (s["plan"][s["i"]-1]["hidden"] if s["i"] else False)
            and (s["last"] is None or integer(s["last"]) and s["last"]<end)
            and all(integer(i,v["first"]) and i<end and s["last"] is not None and i<=s["last"]
                    for i in s["held"]) and s["held"]==sorted(set(s["held"])),"CS_HISTORY")
    for stocks in s["variants"].values():
        require(type(stocks) is dict and stocks.keys()==v["air"].keys() and all(
                type(m) is dict and m.keys()==v["air"][t].keys()
                and all(integer(n) and n<=v["air"][t][k] for k,n in m.items())
                for t,m in stocks.items()),"CS_STOCK")


def validate_initial(s):
    require(canonical(s)==canonical(opening(json.loads(s["source"]),expected=s["manifest"])),
            "CS_REPLAY")


def observe(s,actor):
    if actor!="CW":
        return {}
    v = json.loads(s["source"])
    view = dict(toe=s["toe"],reserve=s["reserve"],hidden=s["hidden"],spent=s["spent"])
    if s["phase"]=="ORDER":
        tick = v["first"]+s["i"]
        view.update(date=[tick//3+1,tick%3+1],automatic=s["plan"][s["i"]]["automatic"])
    return view


def _eligibility(s,v):
    if not v["refit"] or not s["toe"] or s["trained"]<v["rules"]["training_period"]:
        return 0
    return min(v["maximum"]-s["toe"],s["reserve"]//v["rules"]["replacement_cost"])


def _raid(s,v):
    w,p,r = v["stages"][s["i"]],s["plan"][s["i"]],v["rules"]
    last,t = s["last"],v["first"]+s["i"]
    month = last is not None and v["dates"][last//3][:2]==v["dates"][t//3][:2]
    try:
        cost = special.sas_raid(r,facility=w["target"]!="away",guarded=w["target"]=="guarded",
                                used_month=month,elapsed=None if last is None else t-last-1)
    except ValueError as error:
        if str(error)!="ILLEGAL_AU_SAS_RAID":
            raise
        return None
    return cost if cost<=p["free"] else None


def choices(s,actor):
    if actor!="CW":
        return
    v = json.loads(s["source"])
    if s["phase"]=="ORDER":
        yield "PASS",[]
        if _raid(s,v) is not None:
            yield "RAID",[]
    elif s["phase"]=="REFIT":
        for n in range(_eligibility(s,v)+1):
            yield "REFIT",[n]


def _strike(s,r,d):
    # Continue all comparison ledgers on the same draw. Never turn a
    # reconvergence into retroactive approval of an earlier disputed loss.
    disputed = False
    rate = r["sas"][d-1]
    for how,groups in s["variants"].items():
        for makes in groups.values():
            for k,n in makes.items():
                whole,left = divmod(n*rate,100)
                disputed |= bool(left)
                extra = how=="UP" and left>0 or how=="NEAREST" and left>=50
                makes[k] -= whole+int(extra)
    if disputed:
        s["held"].append(s["last"])
        s["air"] = None
    if s["air"] is not None:
        for makes in s["air"].values():
            live = {k:n for k,n in makes.items() if n}
            if live:
                for k,n in objectives.planes(r,d,live).items():
                    makes[k] -= n


def apply(s,actor,op,args,roll):
    require((op,args) in choices(s,actor),"CS_ORDER")
    v = json.loads(s["source"])
    r = v["rules"]
    if op=="REFIT":
        n, = args
        if n:
            cost = special.replenish("SAS",n,r,lost=v["maximum"]-s["toe"],
                                     available=s["reserve"],trained=s["trained"])
            s["toe"] += n
            s["reserve"] -= cost
    else:
        w,p = v["stages"][s["i"]],s["plan"][s["i"]]
        s.update(die=None,hidden=p["hidden"],spent=p["spent"])
        if op=="RAID":
            s["spent"] += _raid(s,v)
            s["last"] = v["first"]+s["i"]
            s["die"] = roll(r["faces"])
            _strike(s,r,s["die"])
        s["trained"] = s["trained"]+1 if w["train"] else 0
        s["i"] += 1
        if s["i"]<len(s["plan"]):
            return
        s["toe"] -= v["loss"]
        if _eligibility(s,v):
            s["phase"] = "REFIT"
            return
    s["phase"] = "UNRESOLVED" if s["held"] else "END"
