"""DJ. One CW personnel manifest, between completion and the OS receipt.

Line order is west to east. Host evidence is sealed before play. Orders do
not see later CP consumption. A held result may not be exported as a move.
"""
from collections import Counter
from copy import deepcopy
import json
import re

from . import accounts,axis_pool,infrastructure,rail,schedule
from .kernel import canonical,digest,integer,require,token

name = "DJ/rail-service-v1"
empty_at_start = ("ledger",)
_FIELDS = ("proof dates date outage line track origin works route hostile zones combat limits "
           "riders after offers rules cap capacity recovery")
_PERSON = "at start sp cpa spent training working pin cohesion side"
_RULES = "bonus_limit collapse idle_gain vacate_gain static_cpa"


def _source(v):
    """Bind a train window to the last construction opening, if supplied."""
    cp = v["works"]
    if cp is None:
        return []
    from .engine import restore
    require(type(cp) is dict and cp.get("domain")==infrastructure.name,"DJ_WORKS")
    parent = restore(cp,expected=digest(cp)).state
    src,b = parent["source"],parent["base"]
    line = v["line"]
    require(b["actor"]=="CW" and b["phase"]=="C" and b["date"]==v["date"]
            and not b["current"] and not b["used"] and not b["locked"]
            and all(y in src["adjacent"][x] for x,y in zip(line,line[1:]))
            and set(line)=={k for k,tile in b["sites"].items() if tile["rail"]!="none"}
            and (not src["line"] or line==src["line"][::-1])
            and all(b["sites"][x]["rail"]==v["track"][x] for x in line),"DJ_BUILD")
    # Close the identity gap even for a crew member omitted from this train.
    events = b["windows"][b["index"]]["events"]
    for uid in src["setup"]["workers"].keys() & v["riders"].keys():
        w = b["workers"].get(uid)
        r = v["riders"][uid]
        require(w and w["steps"]>0 and w["side"]==r["side"]
                and w["at"]==r["start"]==r["at"],"DJ_CREW")
        require(not any(events.get(uid,{}).values()),"UNRESOLVED_DJ_CREW_WINDOW")
    fresh = set()
    for row in b["history"]:
        if row[0]==b["date"] and row[2]=="COMPLETE":
            job = row[1]
            if b["jobs"][job]["kind"]=="rail":
                fresh.update(x for x in src["targets"][job] if src["setup"]["sites"][x]["rail"]=="gap")
    return sorted(fresh)


def _calendar(v):
    axis_pool._dates(v["dates"])
    schedule._date(v["date"])
    if v["outage"] is not None:
        schedule._date(v["outage"])
        a,b = v["date"],v["outage"]
        require(v["dates"][a[0]-1][:2]==v["dates"][b[0]-1][:2],"DJ_MONTH")


def _track(v):
    stops = schedule._ids(v["line"])
    require(len(stops)>=2 and type(v["track"]) is dict and set(v["track"])==stops
            and all(k in ("intact","damaged","gap") for k in v["track"].values())
            and v["route"] in ("ACTIVE","HISTORICAL") and schedule._ids(v["zones"])<=stops
            and schedule._ids(v["combat"])<=schedule._ids(v["hostile"])<=stops
            and type(v["limits"]) is dict and v["limits"].keys()==stops and
            all(type(row) is list and len(row)==2 and all(integer(n) for n in row)
                and row[0]<=row[1] for row in v["limits"].values()),"DJ_TRACK")


def _balance(v,positions):
    count = Counter({k:p[0] for k,p in v["limits"].items()})
    for uid,at in positions.items():
        count[at]+=v["riders"][uid]["sp"]
    require(all(n<=v["limits"][h][1] for h,n in count.items()),"DJ_STATION")


def _account(r):
    return accounts._points["Account"](r["cpa"],r["cohesion"],accounts._cost(r["spent"]),r["training"])


def _prepare(v):
    require(axis_pool._keys(v,_FIELDS) and token(v["proof"]) and re.fullmatch("[a-f0-9]{64}",v["proof"])
            and v["origin"] in ("START","OPEN","COMMON") and v["capacity"] in ("PEAK","TOTAL","COMMON")
            and v["recovery"] in ("BODY","SEP","COMMON") and integer(v["cap"],1)
            and axis_pool._keys(v["rules"],_RULES) and type(v["riders"]) is dict
            and v["riders"] and type(v["after"]) is dict and v["after"].keys()==v["riders"].keys()
            and type(v["offers"]) is dict,"DJ_INPUT")
    _calendar(v)
    _track(v)
    for k,r in v["riders"].items():
        require(token(k) and axis_pool._keys(r,_PERSON) and r["at"] in v["line"] and token(r["start"])
                and r["at"] not in v["hostile"]
                and r["side"]=="CW" and integer(r["sp"],1) and integer(r["cpa"])
                and type(r["cohesion"]) is int and all(type(r[t]) is bool
                    for t in ("training","working","pin")),"DJ_RIDER")
        accounts._points["_validate"](_account(r),v["rules"])
        if v["after"][k] is not None:
            accounts._cost(v["after"][k])
    for tag,items in v["offers"].items():
        require(token(tag) and type(items) is dict and items and items.keys()<=v["riders"].keys()
                and all(stop in v["line"] for stop in items.values()),"DJ_OFFER")
    positions = {k:r["at"] for k,r in v["riders"].items()}
    _balance(v,positions)
    return positions


def _sections(v):
    return rail._sections(dict(line=v["line"],closed=[h for h,status in v["track"].items()
                          if status!="intact"],cut=v["combat"],hostile=v["hostile"],zones=v["zones"]))


def _book(v,fresh,items):
    require(v["date"]!=v["outage"] and v["route"]=="ACTIVE","DJ_CLOSED")
    issues = set() if v["outage"] is not None else {"UNRESOLVED_DJ_WATER"}
    sections = _sections(v)
    loads,train,boarded = rail._empty(v["line"]),{},Counter()
    positions = {k:r["at"] for k,r in v["riders"].items()}
    for uid,stop in items.items():
        r = v["riders"][uid]
        at = r["at"]
        require(r["start"]==at and r["spent"]=="0" and not (r["training"] or r["working"] or r["pin"])
                and r["cohesion"]>v["rules"]["collapse"] and at!=stop and at in sections
                and sections[at]==sections.get(stop),"DJ_MOVEMENT")
        if not r["cpa"]:
            issues.add("UNRESOLVED_DJ_STATIC")
        if at in fresh:
            require(v["origin"]!="START","DJ_FIRST")
            if v["origin"]=="COMMON":
                issues.add("UNRESOLVED_DJ_HEAD")
        d,edges = rail._travel(v["line"],at,stop)
        require(train.setdefault(d,sections[at])==sections[at],"DJ_CONNECT")
        for i in edges:
            loads[d][i]+=r["sp"]
            require(loads[d][i]<=v["cap"],"DJ_LOAD")
        boarded[d]+=r["sp"]
        if boarded[d]>v["cap"]:
            require(v["capacity"]!="TOTAL","DJ_TOTAL")
            if v["capacity"]=="COMMON":
                issues.add("UNRESOLVED_DJ_THROUGH")
        positions[uid]=stop
    _balance(v,positions)
    return positions,loads,sorted(issues)


def _routes(s):
    v = s["plan"]
    for k,items in sorted(v["offers"].items()):
        try:
            _book(v,s["fresh"],items)
        except ValueError:
            continue
        yield k,items


def _review(v,trips):
    issues,results = set(),{}
    for k in trips:
        r = v["riders"][k]
        if v["after"][k]!="0":
            issues.add("UNRESOLVED_DJ_LATER")
            continue
        before = r["cohesion"]
        ordinary = accounts._points["close"](_account(r),v["rules"]).cohesion
        if v["recovery"]=="COMMON" and ordinary!=before:
            issues.add("UNRESOLVED_DJ_RECOVERY")
        results[k] = ordinary if v["recovery"]=="BODY" else before
    return sorted(issues),{} if issues else results


def _initial(v,pin,fresh,positions):
    return dict(plan=v,pin=pin,fresh=fresh,positions=positions,phase="TRAIN",ledger=[],
                trips={},reasons=[],loads=rail._empty(v["line"]),cohesion={})


def opening(v,*,expected):
    require(digest(v)==expected,"DJ_MANIFEST")
    v = json.loads(canonical(v))
    try:
        positions = _prepare(v)
        return _initial(v,expected,_source(v),positions)
    except (AttributeError,KeyError,TypeError,IndexError) as exc:
        raise ValueError("DJ_SCHEMA") from exc


def validate_initial(s):
    require(canonical(s)==canonical(opening(s["plan"],expected=s["pin"])),"DJ_INITIAL")


def choices(s,actor):
    if actor!="CW":
        return
    if s["phase"]=="TRAIN":
        for k,_ in _routes(s):
            yield "RUN",[k]
        yield "PASS",[]
    if s["phase"]=="CHECK":
        yield "CLOSE",[]


def _step(s,actor,op,a):
    v = s["plan"]
    require(actor=="CW" and type(a) is list,"DJ_ACTOR")
    if s["phase"]=="TRAIN":
        if op=="PASS":
            require(not a,"DJ_PASS")
            s["phase"]="DONE"
        else:
            require(op=="RUN" and len(a)==1 and token(a[0]) and a[0] in v["offers"],"DJ_ORDER")
            targets = v["offers"][a[0]]
            positions,loads,reasons = _book(v,s["fresh"],targets)
            if reasons:
                s.update(phase="UNRESOLVED",reasons=reasons)
            else:
                s.update(positions=positions,loads=loads,trips=targets.copy(),phase="CHECK")
    else:
        require(s["phase"]=="CHECK" and op=="CLOSE" and not a,"DJ_END")
        reasons,values = _review(v,s["trips"])
        s.update(phase="UNRESOLVED" if reasons else "DONE",cohesion=values,reasons=reasons)
    s["ledger"].append([actor,op,a.copy()])


def apply(s,actor,op,args,roll):
    _step(s,actor,op,args)


def validate(s):
    try:
        v = s["plan"]
        require(type(s["ledger"]) is list and schedule._ids(s["fresh"])<=set(v["line"]),"DJ_RECORD")
        check = _initial(v,digest(v),_source(v),_prepare(v))
        for row in s["ledger"]:
            _step(check,*row)
        require(canonical(s)==canonical(check),"DJ_REPLAY")
    except (TypeError,KeyError,IndexError,AttributeError) as exc:
        raise ValueError("DJ_STATE") from exc


def observe(s,actor):
    if actor!="CW":
        return {}
    out = {k:s[k] for k in ("positions","loads","reasons","phase","cohesion")}
    out.update(date=s["plan"]["date"],line=s["plan"]["line"])
    if s["phase"]=="TRAIN":
        out["options"]=dict(_routes(s))
    return deepcopy(out)


def release(cp,*,expected):
    from .engine import restore
    h = restore(cp,expected=expected)
    s = h.state
    require(cp["domain"]==name and s["phase"]=="DONE","DJ_INCOMPLETE")
    plan = s["plan"]
    work = digest(plan["works"]) if plan["works"] is not None else None
    return dict(proof=expected,works=work,strict=False,ranked=False,date=plan["date"],
                **{k:s[k] for k in ("positions","loads","trips","cohesion")})
