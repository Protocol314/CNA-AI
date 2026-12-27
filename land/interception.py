"""CT. One sealed desert raid after the host has adjudicated contact and supply."""
from hashlib import sha256
from itertools import permutations
import json
import re

from .kernel import SIDES, canonical, digest, integer, require, token
from .schedule import _date
from .terrain import number

name = "CT/interception-v1"
_KINDS = ("dump","convoy","pipe")
_GOODS = ("water","fuel","stores","ammo","empty")
_RP = ("replacement","infantry")
_KEYS = {"faces","allowance","cost","reach","extra","truck","dump","pipe","divisor",
         "modifier","fatal","second"}


def _amount(v):
    require(integer(v) or token(v) and re.fullmatch("[0-9]+(?:/[1-9][0-9]*)?",v),"CT_CP")
    return number(v)


def _history(rows):
    require(type(rows) is list,"CT_HISTORY")
    used,convoys = set(),set()
    for row in rows:
        require(type(row) is list and len(row)==3 and row[0] in _KINDS and token(row[1]),
                "CT_ENTRY")
        kind,key,convoy = row
        index = kind,None if kind=="pipe" else key
        require(index not in used,"CT_REPEAT")
        used.add(index)
        if kind=="convoy":
            require(token(convoy) and convoy not in convoys,"CT_CONVOY_REPEAT")
            convoys.add(convoy)
        else:
            require(convoy is None,"CT_CONVOY_ID")
    return used,convoys


def _cargo(t):
    require(t.keys()=={"key","escort","remaining","trucks"} and token(t["key"])
            and type(t["escort"]) is bool and _amount(t["remaining"])>=0
            and type(t["trucks"]) is dict and t["trucks"],"CT_TRUCKS")
    types = {}
    for key,row in t["trucks"].items():
        require(token(key) and type(row) is list and len(row)==3
                and row[0] in ("light","medium","heavy") and row[1] in _GOODS+_RP
                and integer(row[2]) and (row[1]=="empty")==(row[2]==0)
                and types.setdefault(tuple(row[:2]),row[2])==row[2],"CT_LOAD")


def _contact(v):
    require(type(v) is dict and v.keys()=={"proof","side","date","unit","origin","at","prior",
            "rules","major","spent","approach","exit","fee","kind","mode","target","policy"}
            and token(v["proof"]) and re.fullmatch("[0-9a-f]{64}",v["proof"])
            and v["side"] in SIDES and all(token(v[k]) for k in ("unit","origin","at"))
            and v["at"]!=v["origin"] and type(v["major"]) is bool and v["kind"] in _KINDS
            and v["policy"] in ("COMMON","TEXT","CHART") and v["fee"] in ("COMMON","CAP")
            and (v["mode"]=="move" or v["mode"]=="truck" and v["kind"]=="convoy"),"CT_ROUTE")
    _date(v["date"])
    r,t = v["rules"],v["target"]
    require(type(r) is dict and r.keys()==_KEYS and all(integer(x,1) for x in r.values())
            and 2<=r["faces"]==r["fatal"]<=256 and r["second"]<=r["faces"]
            and max(r["truck"],r["dump"],r["pipe"],r["modifier"])<r["fatal"]
            and r["divisor"]>=2 and type(t) is dict,"CT_RULES")
    leave = v["exit"]
    require(leave is None or v["mode"]=="truck" and type(leave) is list and len(leave)==2
            and token(leave[0]) and leave[0]!=v["at"] and _amount(leave[1])>0,"CT_EXIT")
    used,convoys = _history(v["prior"])
    origin,approach = _amount(v["spent"]),_amount(v["approach"])
    require(approach>0 and origin<=r["allowance"],"CT_DISTANCE")
    require(origin>=len(v["prior"])*r["cost"],"CT_HISTORY_COST")
    total = origin+approach+r["cost"]
    require(token(str(origin)) and token(str(total)) and
            (leave is None or token(str(total+_amount(leave[1])))),"CT_PRECISION")
    key = v["kind"],None if v["kind"]=="pipe" else v["at"]
    offer = not v["major"] and total<=r["allowance"] and key not in used
    if v["kind"]=="convoy":
        _cargo(t)
        return offer and not t["escort"] and t["key"] not in convoys and (
            v["mode"]=="move" or approach<=r["reach"])
    require(type(t.get("guards")) is list and all(_amount(x)>=0 for x in t["guards"]),"CT_GUARDS")
    if v["kind"]=="pipe":
        require(t.keys()=={"rail","guards"} and type(t["rail"]) is bool,"CT_PIPE")
        return offer and not t["guards"]
    require(t.keys()=={"guards","identity","stock"} and t["identity"] in ("real","dummy","absent")
            and integer(t["stock"]) and (t["identity"]=="real")==(t["stock"]>0),"CT_DUMP")
    return offer


def opening(v,*,expected):
    require(digest(v)==expected,"CT_MANIFEST")
    offer = _contact(v)
    raw = canonical(v)
    src = json.loads(raw)
    t = src["target"]
    return dict(source=raw.decode(),manifest=expected,offer=offer,phase="RAID",reason=None,
                at=src["origin"],prior=src["prior"],spent=str(_amount(src["spent"])),
                alive=True,revealed=False,notice=None,weight=None,lost=None,
                stock=t.get("stock"),rail=t.get("rail"),pipe=src["kind"]=="pipe",
                remaining=t.get("remaining"),trucks=t.get("trucks",{}))


def validate_initial(s):
    require(canonical(s)==canonical(opening(json.loads(s["source"]),expected=s["manifest"])),
            "CT_REPLAY")


def validate(s):
    require(type(s) is dict and set(s)=={"source","manifest","offer","phase","reason","at",
            "prior","spent","alive","revealed","notice","weight","lost","stock","rail","pipe",
            "remaining","trucks"} and type(s["source"]) is str
            and sha256(s["source"].encode()).hexdigest()==s["manifest"]
            and s["phase"] in ("RAID","CLASS","CARGO","EXIT","DONE","UNRESOLVED")
            and (s["phase"]=="UNRESOLVED")==bool(s["reason"])
            and all(type(s[k]) is bool for k in ("alive","revealed","offer","pipe"))
            and (s["alive"] or s["phase"] in ("DONE","UNRESOLVED")),"CT_STATE")
    v = json.loads(s["source"])
    require(type(v) is dict and type(v.get("target")) is dict and type(v.get("rules")) is dict,
            "CT_STATE")
    t,r = v["target"],v["rules"]
    history = list(v["prior"])
    paid = _amount(v["spent"])
    at = v["origin"]
    if s["revealed"]:
        require(s["offer"] and s["phase"]!="RAID","CT_REVEAL")
        history.append([v["kind"],v["at"],t.get("key")])
        at = v["at"]
        paid += _amount(v["approach"])+r["cost"]
        if s["at"]!=at:
            require(s["phase"]=="DONE" and s["alive"] and v["exit"] is not None,"CT_DEPART")
            at = v["exit"][0]
            paid += _amount(v["exit"][1])
    else:
        require(s["phase"] in ("RAID","DONE") and s["alive"] and not s["lost"],"CT_PASS")
    _history(history)
    require(at==s["at"] and history==s["prior"] and paid==_amount(s["spent"])<=r["allowance"]
            and s["rail"] is t.get("rail") and (not s["pipe"] or v["kind"]=="pipe"),"CT_ACCOUNT")
    cargo = t.get("trucks",{}).copy()
    if s["lost"] is not None:
        require(token(s["lost"]) and s["lost"] in cargo and s["phase"] in ("EXIT","DONE")
                and s["weight"]==cargo[s["lost"]][0] and s["alive"],"CT_LOSS")
        del cargo[s["lost"]]
    require(canonical(cargo)==canonical(s["trucks"]),"CT_CARGO")
    if v["kind"]=="convoy":
        balance = _amount(t["remaining"])
        if s["revealed"] and v["mode"]=="truck" and s["reason"]!="FEE":
            balance = max(0,balance-r["cost"])
        require(balance==_amount(s["remaining"]),"CT_FEE")
    if v["kind"]=="dump":
        require(integer(s["stock"]) and s["stock"]<=t["stock"]
                and s["notice"] in (None,t["identity"]),"CT_DUMP_ACCOUNT")


def observe(s,actor):
    v = json.loads(s["source"])
    if actor!=v["side"]:
        if not s["revealed"]:
            return {}
        # The defender can see the initial encounter and its own casualties.
        return dict(contact=v["at"],lost=s["lost"],stock=s["stock"],remaining=s["remaining"])
    return dict(at=s["at"],spent=s["spent"],alive=s["alive"],notice=s["notice"])


def choices(s,actor):
    v = json.loads(s["source"])
    if s["phase"]=="CLASS" and actor!=v["side"]:
        for weight in sorted({x[0] for x in s["trucks"].values()}):
            yield "SELECT",[weight]
    if actor!=v["side"]:
        return
    if s["phase"]=="RAID":
        yield "PASS",[]
        if s["offer"]:
            yield "STRIKE",[]
    elif s["phase"]=="CARGO":
        # A complete preference list has constant size for every hidden manifest.
        for goods in permutations(_GOODS):
            for points in permutations(_RP):
                yield "PREFER",list(goods+points)
    elif s["phase"]=="EXIT":
        yield "STAY",[]
        yield "LEAVE",[]


def _finish(v,s):
    leave = v["exit"]
    free = v["rules"]["allowance"]-_amount(s["spent"])
    s["phase"] = "EXIT" if (s["alive"] and leave and
                            _amount(leave[1])<=min(free,v["rules"]["extra"])) else "DONE"


def _hold(s,reason):
    s.update(phase="UNRESOLVED",reason=reason)


def _dump(s,v,die):
    t,r,policy = v["target"],v["rules"],v["policy"]
    if t["guards"]:
        margin = die()+die()-sum(_amount(x) for x in t["guards"])
        if not margin and policy=="COMMON":
            return _hold(s,"TIE")
        if margin<0 or not margin and policy=="TEXT":
            s.update(alive=False,phase="DONE")
            return
    d = die()
    if t["guards"] and d==r["fatal"]:
        s.update(phase="DONE",alive=False)
        if t["identity"]=="dummy":
            if policy=="TEXT":
                s["notice"] = "dummy"
            if policy=="COMMON":
                return _hold(s,"NOTICE")
        return
    s["notice"] = t["identity"]
    if d<=r["dump"] and t["identity"]=="real":
        loss,left = divmod(s["stock"],r["divisor"])
        if left:
            return _hold(s,"FRACTION")
        s["stock"] -= loss
    _finish(v,s)


def _convoy(s,v,die):
    r,policy = v["rules"],v["policy"]
    if v["mode"]=="truck":
        balance = _amount(s["remaining"])
        if balance<r["cost"] and v["fee"]=="COMMON":
            return _hold(s,"FEE")
        debit = max(balance-r["cost"],0)
        s["remaining"] = int(debit) if debit==int(debit) else str(debit)
    types = {x[1] for x in s["trucks"].values()}
    pure,foot = types<=set(_RP),types=={"infantry"}
    if pure!=foot and policy=="COMMON":
        return _hold(s,"RP_SCOPE")
    if foot or pure and policy=="TEXT":
        s["alive"] = False
        return _finish(v,s)
    d = die()
    high = r["fatal"]
    adjusted = d+r["modifier"] if types.intersection(_RP) else d
    body = ("OVER" if adjusted>high else "DEAD" if adjusted==high and d!=adjusted
            else "HIT" if adjusted<=r["truck"] else "NONE")
    chart = ("SECOND" if d==high and "infantry" in types
             else "HIT" if d<=r["truck"] else "NONE")
    if policy=="COMMON" and body!=chart:
        return _hold(s,"RP_RESULT")
    result = chart if policy=="CHART" else body
    if result=="OVER":
        return _hold(s,"MODIFIED")
    if result=="HIT":
        s["phase"] = "CLASS"
        return
    if result=="DEAD" or result=="SECOND" and die()>=r["second"]:
        s["alive"] = False
    _finish(v,s)


def apply(s,actor,op,args,roll):
    require((op,args) in choices(s,actor),"CT_ORDER")
    v = json.loads(s["source"])
    if op=="PASS":
        s["phase"] = "DONE"
    elif op=="STRIKE":
        r = v["rules"]
        def die():
            return roll(r["faces"])
        s.update(at=v["at"],revealed=True,
                 spent=str(_amount(v["spent"])+_amount(v["approach"])+r["cost"]))
        s["prior"].append([v["kind"],v["at"],v["target"].get("key")])
        if v["kind"]=="dump":
            _dump(s,v,die)
        elif v["kind"]=="convoy":
            _convoy(s,v,die)
        else:
            s.update(pipe=die()>r["pipe"],phase="DONE")
    elif op=="SELECT":
        s.update(weight=args[0],phase="CARGO")
    elif op=="PREFER":
        _,key = min((args.index(load),k) for k,(weight,load,_) in s["trucks"].items()
                    if weight==s["weight"])
        s["lost"] = key
        del s["trucks"][key]
        _finish(v,s)
    else:
        if op=="LEAVE":
            s.update(at=v["exit"][0],spent=str(_amount(s["spent"])+_amount(v["exit"][1])))
        s["phase"] = "DONE"


def from_approach(checkpoint,v,*,expected):
    """Continue an AU approach with no earlier draws, retaining its seed."""
    from . import engine,raiders
    require(digest([checkpoint,v])==expected and type(checkpoint) is dict
            and checkpoint.get("domain")==raiders.name,"CT_PARENT")
    h = engine.restore(checkpoint,expected=digest(checkpoint))
    s = h.state
    require(_contact(v) and not v["prior"] and v["mode"]=="move" and v["side"]==s["side"]
            and v["date"][0]==s["turn"] and v["origin"]==s["at"] and s["supplied"]
            and s["alive"] and not s["done"] and h.record()["cursor"]==0
            and _amount(v["spent"])==number(s["spent"]),"CT_WINDOW")
    r,a,t,k = v["rules"],s["rules"],v["target"],v["kind"]
    require(r["faces"]==6 and all(r[key]==a[key] for key in ("fatal","cost","allowance"))
            and r["divisor"]==a["fraction"] and r["truck"]==a["limits"]["convoy"]
            and all(r[key]==a["limits"][key] for key in ("pipe","dump")),"CT_PARENT_RULES")
    require(any(i==s["at"] and j==v["at"] and number(q)==_amount(v["approach"])
                for i,j,q in s["legs"]),"CT_LEG")
    cell = s["sites"][v["at"]]
    require(not cell.get("zoc") and k in raiders._targets(cell)
            and ["RAID",[v["at"],k]] in h.candidates(s["side"]),"CT_TARGET")
    if k=="convoy":
        points = sum(x[1] in _RP for x in t["trucks"].values())
        require(cell["convoy"]==len(t["trucks"]) and cell.get("replacements",0)==points
                and t["escort"] is cell.get("escorted",False),"CT_PARENT_CARGO")
    elif k=="dump":
        require(bool(t["guards"])==bool(cell.get("guards"))
                and sum(map(_amount,t["guards"]))==cell.get("guards",0)
                and ((t["identity"]=="dummy" and cell.get("dummy")) or
                     (t["identity"]=="real" and not cell.get("dummy") and cell["dump"]==t["stock"])),
                "CT_PARENT_STOCK")
    elif "rail" in cell:
        require(type(cell["rail"]) in (bool,int) and cell["rail"] in (0,1)
                and t["rail"] is bool(cell["rail"]),"CT_PARENT_RAIL")
    linked = v | dict(proof=expected)
    return engine.Engine(name,opening(linked,expected=digest(linked)),checkpoint["seed"])
