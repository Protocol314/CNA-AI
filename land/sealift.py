"""CX. Single personnel window with a bounded port-use certificate from the host."""
from fractions import Fraction
from hashlib import sha256
from math import ceil
import json
import re

from .kernel import SIDES,canonical,digest,integer,require,token
from .terrain import number

name = "CX/sealift-v1"
_EDITIONS = ("SHEET","ERR_BASE","ERR_NET")
_RATIOS = ("supply","cut","threshold","reduce")


def _fraction(r,k):
    return Fraction(*r[k])


def _capacity(p):
    return ceil(Fraction(p["tons"]*p["level"],p["maximum"]))


def _traffic(p):
    return p["landed"]+p["loaded"]


def _check(v):
    require(type(v) is dict and v.keys()=={"edition","os","proof","rules","ports","units","plans"}
            and v["edition"] in (*_EDITIONS,"COMMON") and token(v["proof"])
            and re.fullmatch("[0-9a-f]{64}",v["proof"]) and integer(v["os"],1) and v["os"]<=333
            and all(type(v[k]) is dict for k in ("rules","ports","units","plans"))
            and 2<=len(v["ports"])<=64 and len(v["units"])<=512 and len(v["plans"])<=512,
            "CX_INPUT")
    r = v["rules"]
    require(r.keys()==set(_RATIOS)|{"exception"} and integer(r["exception"],1)
            and all(type(r[k]) is list and len(r[k])==2 and all(integer(x,1) for x in r[k])
            and r[k][0]<r[k][1] for k in _RATIOS),"CX_RULE")
    for k,p in v["ports"].items():
        require(token(k) and type(p) is dict and p.keys()=={"open","side","used","space","obstructed",
                "maximum","incoming","outgoing","tons","landed","loaded","available","level"}
                and p["side"] in SIDES and type(p["open"]) is type(p["used"]) is type(p["obstructed"]) is bool
                and integer(p["maximum"],1) and integer(p["tons"],1)
                and all(integer(p[a]) for a in ("space","loaded","landed","level","available"))
                and all(p[a] is None or integer(p[a]) for a in ("incoming","outgoing"))
                and p["level"]<=p["maximum"] and _traffic(p)<=_capacity(p),"CX_PORT")
    for k,u in v["units"].items():
        require(token(k) and type(u) is dict and u.keys()=={"side","at","start","cpa","spent",
                "load","release","occupy","forced","bombarded","scheduled"} and u["side"] in SIDES
                and all(token(u[a]) and u[a] in v["ports"] for a in ("at","start"))
                and integer(u["cpa"],1) and all(integer(u[a]) for a in ("load","release","occupy"))
                and type(u["bombarded"]) is type(u["scheduled"]) is bool
                and number(u["spent"])>=0 and (not number(u["forced"]) or u["bombarded"]),"CX_UNIT")
    for key,plan in v["plans"].items():
        require(token(key) and type(plan) is list and len(plan)==3 and plan[0]!=plan[1]
                and all(token(p) and p in v["ports"] for p in plan[:2])
                and type(plan[2]) is list and plan[2]
                and all(token(k) and k in v["units"] for k in plan[2])
                and len(set(plan[2]))==len(plan[2]),"CX_PLAN")


def opening(v,*,expected):
    require(digest(v)==expected,"CX_MANIFEST")
    _check(v)
    raw = canonical(v).decode()
    d = json.loads(raw)
    return dict(source=raw,manifest=expected,phase="CONVOY",closed=None,ports=d["ports"],units=d["units"],
                balances={k:_capacity(p)-_traffic(p) for k,p in d["ports"].items()},ledger=[])


def validate_initial(s):
    require(canonical(s)==canonical(opening(json.loads(s["source"]),expected=s["manifest"])),
            "CX_INITIAL")


def _window(p,r):
    return (p["side"]=="CW" and p["open"] and not p["used"] and p["level"]>0
            and (not p["obstructed"] or p["level"]>=ceil(p["maximum"]*_fraction(r,"threshold"))))


def _limits(a,b,load,r,edition):
    if a["outgoing"] is None or b["incoming"] is None:
        return None
    out,inc = a["outgoing"],b["incoming"]
    tons = _capacity(b)
    if edition=="SHEET" or not a["obstructed"]:
        out = out*a["level"]//a["maximum"]
    if edition=="SHEET" or not b["obstructed"]:
        inc = inc*b["level"]//b["maximum"]
    if edition!="SHEET":
        factor = 1-load*_fraction(r,"cut")
        if factor<0:
            return None
        net = ceil(tons*factor)
        basis = net if edition=="ERR_NET" else tons
        if inc>r["exception"] and b["landed"] and b["landed"]>=basis*_fraction(r,"supply"):
            inc -= ceil(inc*_fraction(r,"reduce"))
        tons = net
    if load>min(out,inc,a["available"],b["available"]) or _traffic(b)>tons:
        return None
    return tons-_traffic(b)


def _assess(s,v,key):
    a,b,team = v["plans"][key]
    start,end = s["ports"][a],s["ports"][b]
    units = [s["units"][k] for k in team]
    denied = dict(status="ILLEGAL")
    if (not all(_window(p,v["rules"]) for p in (start,end)) or
            not all(u["side"]=="CW" and u["at"]==u["start"]==a and not u["scheduled"]
                    and not number(u["spent"]) for u in units)):
        return denied
    occupy = sum(u["occupy"] for u in units)
    if occupy>end["space"] or end["incoming"]==0 and len(team)!=1:
        return denied
    release = sum(u["release"] for u in units)
    load = sum(u["load"] for u in units)
    forced = any(number(u["forced"]) for u in units)
    options = _EDITIONS if v["edition"]=="COMMON" else [v["edition"]]
    candidates = {None if forced and e=="SHEET" else
                  _limits(start,end,load,v["rules"],e) for e in options}
    if len(candidates)>1:
        return dict(status="UNRESOLVED",reason="UNRESOLVED_CX_EDITION")
    balance, = candidates
    if balance is None:
        return denied
    return dict(status="OFFER",key=key,os=v["os"],sequence=len(s["ledger"]),load=load,
                space={a:release,b:-occupy},balances={a:s["balances"][a],b:balance},
                excess={k:str(number(s["units"][k]["forced"])) for k in team
                        if number(s["units"][k]["forced"])})


def assess(s,key):
    """Host-only quote. A split outcome cannot be submitted in the common profile."""
    v = json.loads(s["source"])
    require(token(key) and key in v["plans"] and s["phase"]=="CONVOY","CX_WINDOW")
    return _assess(s,v,key)


def _menu(s,v,status):
    for key in sorted(v["plans"]):
        if _assess(s,v,key)["status"]==status:
            yield key


def choices(s,actor):
    if actor=="CW" and s["phase"]=="CONVOY":
        v = json.loads(s["source"])
        for key in _menu(s,v,"OFFER"):
            yield "TRANSFER",[key]
        yield "END",[]


def observe(s,actor):
    if actor!="CW":
        return {}
    v = json.loads(s["source"])
    own = {p:x for p,x in s["ports"].items() if x["side"]=="CW"}
    return dict(phase=s["phase"],os=v["os"],ports=own,ledger=s["ledger"],
                units={k:u for k,u in s["units"].items() if u["side"]=="CW"},
                balances={p:s["balances"][p] for p in own},
                offers={k:v["plans"][k] for k in _menu(s,v,"OFFER")} if s["phase"]=="CONVOY" else {},
                held=list(_menu(s,v,"UNRESOLVED")) if s["phase"]=="CONVOY" else [])


def _land(s,v,key):
    q = _assess(s,v,key)
    require(q["status"]=="OFFER","CX_DENIED")
    _,b,team = v["plans"][key]
    for k,delta in q["space"].items():
        p = s["ports"][k]
        p["available"] -= q["load"]
        p["used"] = True
        p["space"] += delta
    s["balances"].update(q["balances"])
    for k in team:
        u = s["units"][k]
        u.update(at=b,spent=str(u["cpa"]+number(u["forced"])))
    s["ledger"].append(q)


def apply(s,actor,op,args,roll):
    require((op,args) in choices(s,actor),"CX_ORDER")
    if op=="END":
        s["phase"] = "DONE"
        s["closed"] = digest([s["manifest"],s["ledger"]])
    else:
        _land(s,json.loads(s["source"]),args[0])


def validate(s):
    require(type(s) is dict and set(s)=={"source","manifest","phase","closed","ports","units","balances","ledger"}
            and s["phase"] in ("CONVOY","DONE") and type(s["ledger"]) is list
            and type(s["source"]) is str and sha256(s["source"].encode()).hexdigest()==s["manifest"],
            "CX_STATE")
    v = json.loads(s["source"])
    other = opening(v,expected=s["manifest"])
    for row in s["ledger"]:
        require(type(row) is dict and token(row.get("key")) and row["key"] in v["plans"],"CX_RECEIPT")
        _land(other,v,row["key"])
    if s["phase"]=="DONE":
        apply(other,"CW","END",[],None)
    require(canonical(other)==canonical(s),"CX_CONSERVATION")
