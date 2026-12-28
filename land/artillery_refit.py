"""EE. Convert an existing artillery regiment, preserving the start-of-work stock."""
from copy import deepcopy

from . import initial
from .availability import _tick
from .entry_identity import _date
from .kernel import canonical,digest,integer,require,token

name="EE/artillery-refit-v1"


def _date_at(t):
    return [t//3+1,t%3+1] if 0<=t<333 else None


def _record(x,*fields):
    return type(x) is dict and x.keys()==set(fields)


def _frame(v):
    require(_record(v,"proof","terms","limits","start","basis","roster","heads","facts")
            and initial._hash(v["proof"]) and _date(v["start"])
            and v["basis"] in ("CLOSE","HANDOFF","AGREE") and v["roster"]
            and all(type(v[n]) is dict for n in ("roster","heads","facts")),"EE_FRAME")
    lim=v["limits"]
    roster,heads,facts=v["roster"],v["heads"],v["facts"]
    require(_record(lim,"origin","result","cap","weeks","base","early","normal","site","face")
            and all(token(lim[k]) for k in ("origin","result","base","site","face"))
            and lim["origin"]!=lim["result"] and lim["base"] in roster
            and _date(lim["early"]) and _date(lim["normal"]) and lim["early"]<lim["normal"]
            and integer(lim["cap"],1) and integer(lim["weeks"],1) and lim["weeks"]<=111,
            "EE_LIMITS")
    require(not heads.keys()&roster.keys() and facts.keys()==roster.keys(),"EE_CENSUS")
    for k,h in heads.items():
        require(token(k) and _record(h,"parent","role","active") and type(h["active"]) is bool
                and h["role"] in ("GROUP","ARMOUR","INFANTRY") and
                (token(h["parent"]) and h["parent"] in heads if h["role"]=="GROUP"
                 else h["parent"] is None),"EE_HQ")
    for k in heads:
        seen=set()
        while k is not None:
            require(k not in seen,"EE_CYCLE")
            seen.add(k)
            k=heads[k]["parent"]
    used={lim["face"]}
    proofs=set()
    for k,p in roster.items():
        require(token(k) and _record(p,"side","role","first","face","assigned","attached",
                "live","site","stock") and p["side"]=="CW" and p["role"] in ("HORSE","OTHER")
                and token(p["face"]) and p["face"] not in used and _date(p["first"])
                and type(p["live"]) is bool and token(p["site"]) and type(p["stock"]) is dict
                and all(token(t) and integer(n,1) for t,n in p["stock"].items())
                and all(p[t] is None or token(p[t]) and p[t] in heads for t in ("assigned","attached")),
                "EE_UNIT")
        used.add(p["face"])
        rows=facts[k]
        require(type(rows) is list and len(rows)<=3*lim["weeks"],"EE_SPAN")
        amount=p["stock"].get(lim["origin"],0)
        for i,r in enumerate(rows):
            require(_record(r,"unit","at","site","live","loss","proof") and r["unit"]==k
                    and _date(r["at"]) and r["at"]==_date_at(_tick(v["start"])+i)
                    and token(r["site"]) and type(r["live"]) is bool and integer(r["loss"])
                    and r["loss"]<=amount and initial._hash(r["proof"])
                    and r["proof"] not in proofs and r["proof"]==digest([v["proof"],k,
                        p["face"],r["at"],r["site"],r["live"],r["loss"]]),"EE_REPORT")
            amount-=r["loss"]
            proofs.add(r["proof"])
    require(v["terms"]==digest([v["proof"],lim,roster[lim["base"]]["face"]]),"EE_AUTHORITY")


def _window(v):
    last=_tick(v["start"])+3*v["limits"]["weeks"]-1
    return _date_at(last),_date_at(last+1)


def _barrier(v,k):
    p,lim=v["roster"][k],v["limits"]
    if not p["live"] or p["first"]>v["start"] or p["site"]!=lim["site"]:
        return "ABSENT"
    if (p["role"]!="HORSE" or not 0<p["stock"].get(lim["origin"],0)<=lim["cap"]
            or lim["result"] in p["stock"]):
        return "EQUIPMENT"
    host=p["assigned"]
    while host is not None:
        x=v["heads"][host]
        if not x["active"] or x["role"]=="INFANTRY":
            return "ASSIGNMENT"
        if x["role"]=="ARMOUR":
            break
        host=x["parent"]
    if not host:
        return "ASSIGNMENT"
    close,handoff=_window(v)
    if not close or not handoff and v["basis"]!="CLOSE":
        return "HORIZON"
    least=lim["early" if k==lim["base"] else "normal"]
    if v["basis"]=="AGREE" and close<least<=handoff:
        return "BOUNDARY"
    if (handoff if v["basis"]=="HANDOFF" else close)<least:
        return "EARLY"
    return None


def _start(v):
    barriers={k:reason for k in v["roster"] if (reason:=_barrier(v,k))}
    return dict(source=v,barriers=barriers,manifest=digest(v),unit=None,entered=0,
                remaining=0,done=0,status="CHOOSE",log=[],swap=None)


def opening(v,*,expected):
    require(digest(v)==expected,"EE_PIN")
    _frame(v)
    return _start(deepcopy(v))


def choices(s,actor):
    if actor!="CW":
        return
    v=s["source"]
    if s["status"]=="CHOOSE":
        yield "decline",[]
        for k in sorted(v["roster"].keys()-s["barriers"].keys()):
            yield "begin",[k]
    elif s["status"]=="WORK":
        yield "post",[_date_at(_tick(v["start"])+s["done"])]
    elif s["status"]=="READY":
        for take in (False,True):
            yield "finish",[take]


def _step(s,op,args):
    require(any(canonical([op,args])==canonical([verb,data]) for verb,data in choices(s,"CW")),
            "EE_ORDER")
    v=s["source"]
    lim=v["limits"]
    if op=="decline":
        s.update(status="DECLINED")
    elif op=="begin":
        k=args[0]
        n=v["roster"][k]["stock"][lim["origin"]]
        s.update(unit=k,status="WORK",entered=n,remaining=n)
    elif op=="post":
        trail=v["facts"][s["unit"]]
        i=s["done"]
        if i>=len(trail) or not trail[i]["live"] or trail[i]["site"]!=lim["site"]:
            s.update(status="HELD")
        else:
            s["remaining"]-=trail[i]["loss"]
            s["done"]+=1
            if s["done"]==3*lim["weeks"]:
                s["status"]="READY"
    else:
        s.update(swap=args[0],status="COMPLETE")
    s["log"].append([op,deepcopy(args)])


def validate(s):
    require(type(s) is dict and "source" in s and type(s.get("log")) is list,"EE_STATE")
    _frame(s["source"])
    r=_start(s["source"])
    for a in s["log"]:
        require(type(a) is list and len(a)==2,"EE_LOG")
        _step(r,*a)
    require(canonical(r)==canonical(s),"EE_REBUILD")


def validate_initial(s):
    require(not s["log"],"EE_REPLAY_ONLY")


def apply(s,actor,op,args,dice):
    require(actor=="CW","EE_SIDE")
    _step(s,op,args)


def observe(s,actor):
    if actor!="CW":
        return {}
    return {k:deepcopy(s[k]) for k in ("unit","status","entered","remaining","done","barriers")}


def release(bundle,*,expected):
    """No partial or interrupted job can authorize a new issue."""
    from . import engine
    require(type(bundle) is dict and bundle.get("domain")==name,"EE_DOMAIN")
    s=engine.restore(bundle,expected=expected).state
    require(s["status"] in ("COMPLETE","DECLINED"),"EE_INCOMPLETE")
    v,k=s["source"],s["unit"]
    r=dict(proof=s["manifest"],unit=k,spent=0,entered=s["entered"],activated=False,
           strict="UNRESOLVED",restored=s["entered"]-s["remaining"],previous=None,current=None,
           closed=None,available=None,stock=None)
    if k:
        p,lim=v["roster"][k],v["limits"]
        stock=p["stock"].copy()
        issued=stock.pop(lim["origin"])
        require(issued==s["entered"] and 0<=s["remaining"]<=issued<=lim["cap"],"EE_BALANCE")
        stock[lim["result"]]=issued
        closed,handoff=_window(v)
        r.update(previous=p["face"],current=lim["face"] if s["swap"] else p["face"],
                 closed=closed,available=handoff,stock=stock)
    return r|dict(seal=digest(r))
