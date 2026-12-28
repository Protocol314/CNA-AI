"""EJ. Extra reconnaissance points and disabled tanks in an opening deployment."""
from copy import deepcopy
from hashlib import sha256
import json

from . import characteristics,counter_sizes,initial,opening_stacks,site_limits,weapon_profiles
from .kernel import SIDES,canonical,digest,integer,require,token


name="EJ/opening-armor-v1"


def _recon(r):
    require(type(r) is dict and "printed" in r and r.get("role")=="REB"
            and canonical(r)==canonical(characteristics._profile("IT",r["printed"])),"EJ_RECON")
    return r["code"]


def _compile(v):
    require(type(v) is dict and v.keys()=={"layout","stop","proof","policy","armored","broken",
                                            "tanks","profile","regular"}
            and initial._hash(v["proof"]) and v["policy"] in ("CELL","MODEL","POINT")
            and type(v["tanks"]) is dict,"EJ_PACKET")
    w=v["layout"]
    stop=opening_stacks.review(w,expected=digest(w))
    require(v["stop"]==stop["seal"],"EJ_STOP")
    require(all(r["status"] in ("FIT","BOX") for r in stop["sites"].values()),"EJ_BASE")
    sites=site_limits.classify(w["ground"],expected=digest(w["ground"]))["sites"]
    ax,cw=v["armored"],v["broken"]
    code,regular=_recon(v["profile"]),_recon(v["regular"])
    require(type(ax) is dict and ax.keys()=={"type","code","location","quantity","trained","fueled",
                                             "mixed","distinct"}
            and code!=regular and code.isalpha() and code.upper()==ax["code"]
            and token(ax["type"]) and token(ax["location"])
            and integer(ax["quantity"]) and ax["quantity"]==2 and ax["mixed"] is None
            and all(ax[k] is True for k in ("distinct","trained","fueled")),"EJ_EXTRA")
    require(type(cw) is dict and cw.keys()=={"models","counts","city","per_type","split"}
            and cw["per_type"] is True and cw["split"] is None and all(type(cw[k]) is list
            and len(cw[k])==2 for k in ("models","counts","city")) and all(map(token,cw["models"]))
            and all(integer(x,1) for x in cw["counts"]) and all(map(token,cw["city"]))
            and len(set(cw["models"]))==len(v["tanks"])==2 and set(cw["models"])==v["tanks"].keys()
            and len(set(cw["city"]+[ax["location"]]))==3,"EJ_BROKEN")
    for model,record in v["tanks"].items():
        u=weapon_profiles.at(record,1,1)
        require(u and u["nation"]=="CW" and u["role"]=="TK" and u["model"]==model,"EJ_TANK")
    army=w["army"]
    at=ax["location"]
    units=army["units"]
    targets={}
    for k,u in units.items():
        if u["side"]!="AX":
            continue
        root=k
        while units[root]["attached"] is not None:
            root=units[root]["attached"]
        targets[k]=dict(physical=u["physical"],at=u["at"],root=root,pending=bool(u["holds"]))
    for loc in [at,*cw["city"]]:
        side="AX" if loc==at else "CW"
        require(loc in sites and sites[loc]["city"] is True and all(
                u["side"]==side for u in units.values() if u["at"]==loc),"EJ_CITY")
    weight=counter_sizes.auxiliary(army["weights"],0,ax["quantity"])["replacement"]
    row=stop["sites"].get(at,dict(outcomes=[[0,0]],status="FIT"))
    fit=row["status"]=="FIT" and all(n+weight<=min(sites[at]["limits"]) for n,_ in row["outcomes"])
    require(fit or len(targets)>=ax["quantity"],"EJ_NO_ROUTE")
    pool=dict(type=ax["type"],code=code,printed=ax["code"],regular=regular,qty=ax["quantity"],
              at=at,weight=weight,trained=True,fueled=True)
    return dict(targets=targets,pool=pool,fits=fit,city=sorted(cw["city"]),policy=v["policy"],
                models=cw["models"].copy(),counts=cw["counts"].copy(),stop=v["stop"])


def _next(d,cw):
    i=len(cw)
    for model,n in zip(d["models"],d["counts"],strict=True):
        blocks=n if d["policy"]=="POINT" else 1
        if i<blocks:
            return model,n//blocks
        i-=blocks
    return None


def _legal(d,orders,actor):
    if actor=="AX":
        if orders==[[]]:
            return
        left=d["pool"]["qty"]-len(orders)
        if not orders and d["fits"]:
            yield "reserve",[]
        if left:
            ids=sorted(k for k in d["targets"] if not orders or k>orders[-1][0])
            for k in ids[:max(0,len(ids)-left+1)]:
                yield "assign",[k]
    elif pair:=_next(d,orders):
        for at in d["city"]:
            if orders and (at!=orders[0][1] if d["policy"]=="CELL"
                           else orders[-1][0]==pair[0] and at<orders[-1][1]):
                continue
            yield "station",[pair[0],at]


def _phase(d,orders):
    more=False
    for side in SIDES:
        history=[]
        require(type(orders[side]) is list,"EJ_LIST")
        for op in orders[side]:
            require(any(q==op for _,q in _legal(d,history,side)),"EJ_HISTORY")
            history.append(op)
        if next(_legal(d,history,side),None):
            more=True
    return "OPEN" if more else "PLACED"


def opening(v,*,expected):
    require(digest(v)==expected,"EJ_PIN")
    d=_compile(v)
    return dict(data=d,source=canonical(v).decode("ascii"),manifest=expected,seal=digest([expected,d]),
                orders={side:[] for side in SIDES},status="OPEN")


def validate(s):
    require(type(s) is dict and s.keys()=={"data","source","manifest","seal","orders","status"}
            and type(s["orders"]) is dict and s["orders"].keys()==set(SIDES)
            and type(s["source"]) is str and s["source"].isascii()
            and sha256(s["source"].encode()).hexdigest()==s["manifest"]
            and digest([s["manifest"],s["data"]])==s["seal"],"EJ_STATE")
    try:
        require(s["status"]==_phase(s["data"],s["orders"]),"EJ_PHASE")
    except (IndexError,AttributeError,TypeError,KeyError) as exc:
        raise ValueError("EJ_SCHEMA") from exc


def validate_initial(s):
    require(not any(s["orders"].values()) and
            canonical(_compile(json.loads(s["source"])))==canonical(s["data"]),"EJ_ROOT")


def observe(s,actor):
    keys=("pool","targets","fits") if actor=="AX" else ("city","policy","models","counts")
    return deepcopy({k:s["data"][k] for k in keys}|dict(orders=s["orders"][actor]))


def choices(s,actor):
    yield from _legal(s["data"],s["orders"][actor],actor)


def apply(s,actor,op,args,dice):
    require(actor in SIDES and (op,args) in choices(s,actor),"EJ_ORDER")
    s["orders"][actor].append(args.copy())
    s["status"]=_phase(s["data"],s["orders"])


def release(cp,*,expected):
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name,"EJ_DOMAIN")
    s=engine.restore(cp,expected=expected).state
    require(s["status"]=="PLACED","EJ_OPEN")
    d=s["data"]
    reserve=None
    pool=d["pool"]
    attached={}
    for args in s["orders"]["AX"]:
        if not args:
            reserve=pool
        else:
            k,=args
            attached[k]=dict(d["targets"][k],qty=1,type=pool["type"],code=pool["code"])
    broken={}
    history=[]
    for pair in s["orders"]["CW"]:
        model,n=_next(d,history)
        at=pair[1]
        group=broken.setdefault(at,{})
        group[model]=group.get(model,0)+n
        history.append(pair)
    result=dict(manifest=s["manifest"],stop=d["stop"],policy=d["policy"],attached=attached,
                reserve=reserve,broken=broken,activated=False,strict="UNRESOLVED")
    return result|dict(seal=digest(result))
