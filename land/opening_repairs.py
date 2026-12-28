"""EK. A local major repair turn linked to the opening armor checkpoint."""
from copy import deepcopy
from hashlib import sha256
import json

from . import counter_sizes,initial,opening_armor,opening_stacks,workshop
from .kernel import canonical,digest,integer,require,token


name="EK/opening-repairs-v1"


def _rules(r):
    require(type(r) is dict and r.keys()=={"faces","price","MAJOR","no_single","single_rows",
                                           "correction"}
            and integer(r["faces"],2) and r["faces"]<=256
            and integer(r["no_single"],1) and r["no_single"]<=100
            and type(r["price"]) is list and len(r["price"])==2
            and all(integer(n,1) for n in r["price"]),"EK_TABLE")
    shift,chart,mark=r["correction"],r["MAJOR"],r["single_rows"]
    require(type(shift) is list and len(shift)==4 and all(integer(n) for n in shift)
            and shift[0]==0 and shift==sorted(shift) and type(chart) is list
            and len(chart)==r["faces"]+max(shift) and all(integer(n) and n<=100 for n in chart)
            and type(mark) is dict and mark.keys()=={"MAJOR"} and type(mark["MAJOR"]) is list
            and all(integer(i,1) and i<=len(chart) and chart[i-1]==r["no_single"]
                    for i in mark["MAJOR"]) and mark["MAJOR"]==sorted(set(mark["MAJOR"])),"EK_MARKS")
    return [i for i,n in enumerate(chart,1) if n==r["no_single"]]


def _compile(v):
    require(type(v) is dict and v.keys()=={"prior","pin","proof","rules","damage","mode"}
            and initial._hash(v["proof"]) and initial._hash(v["pin"])
            and v["mode"] in ("HOLD","TEXT","STARS") and type(v["damage"]) is dict,"EK_PACKET")
    r=deepcopy(v["rules"])
    exceptions=_rules(r)
    prior=v["prior"]
    plan=opening_armor.release(prior,expected=v["pin"])
    lots=plan["broken"]
    require(v["damage"].keys()==lots.keys() and all(integer(n) and n<len(r["correction"])
            for n in v["damage"].values()),"EK_DAMAGE")
    w=json.loads(prior["start"]["source"])["layout"]
    stop=opening_stacks.review(w,expected=digest(w))
    require(stop["seal"]==plan["stop"],"EK_STOP")
    room={}
    initial_credit={}
    withhold=[]
    conflicts=set(exceptions)-set(r["single_rows"]["MAJOR"])
    for at,group in sorted(lots.items()):
        site=stop["sites"].get(at,dict(outcomes=[[0,0]]))
        room[at]=w["ground"]["scale"]["city"]-max(n for n,_ in site["outcomes"])
        require(all(n<=256 for n in group.values()),"EK_LOT_BOUND")
        initial_credit[at]=[sum(group.values())*unit for unit in r["price"]]
        shift=r["correction"][v["damage"][at]]
        if v["mode"]=="HOLD" and any(shift<i<=shift+r["faces"] for i in conflicts):
            withhold.extend([at,k] for k in sorted(group))
    if v["mode"]=="TEXT":
        r["single_rows"]["MAJOR"]=exceptions
    return dict(prior=v["pin"],seal=plan["seal"],stop=plan["stop"],lots=lots,room=room,
                initial=initial_credit,weights=w["army"]["weights"],rules=r,mode=v["mode"],
                damage=v["damage"].copy(),withheld=withhold)


def _quote(d,at,model,n,die):
    require(integer(die,1) and die<=d["rules"]["faces"],"EK_DIE")
    view=dict(site=dict(damage=d["damage"][at]),rules=d["rules"],lots=[dict(family="TANK")])
    q=workshop._quote(view,[0],"MAJOR",n,die)
    return dict(at=at,model=model,**{k:q[k] for k in ("qty","cost","die","adjusted","capacity")})


def _debit(d,balances,at,model,n,visited):
    require(token(at) and token(model) and at in d["lots"] and model in d["lots"][at]
            and integer(n,1) and n<=d["lots"][at][model] and (at,model) not in visited
            and (n!=1 or [at,model] not in d["withheld"]),"EK_REQUEST")
    due=[n*x for x in d["rules"]["price"]]
    balances[at]=[x-y for x,y in zip(balances[at],due,strict=True)]
    require(all(integer(x) for x in balances[at]),"EK_PAY")


def opening(v,*,expected):
    require(digest(v)==expected,"EK_PIN")
    d=_compile(v)
    return dict(source=canonical(v).decode("ascii"),manifest=expected,data=d,seal=digest([expected,d]),
                balances=deepcopy(d["initial"]),attempts=[],pending=None,status="OPEN")


def validate(s):
    require(type(s) is dict and s.keys()=={"source","manifest","data","seal","balances","attempts",
                                           "pending","status"}
            and type(s["source"]) is str and s["source"].isascii()
            and sha256(s["source"].encode()).hexdigest()==s["manifest"]
            and digest([s["manifest"],s["data"]])==s["seal"] and type(s["attempts"]) is list
            and s["status"] in ("OPEN","RETURN","DONE")
            and (s["pending"] is not None)==(s["status"]=="RETURN"),"EK_STATE")
    d=s["data"]
    try:
        balances=deepcopy(d["initial"])
        visited=set()
        rows=s["attempts"]+([s["pending"]] if s["pending"] is not None else [])
        for q in rows:
            at,model,n=q["at"],q["model"],q["qty"]
            _debit(d,balances,at,model,n,visited)
            visited.add((at,model))
            require(canonical(q)==canonical(_quote(d,at,model,n,q["die"])),"EK_RESULT")
        require(canonical(s["balances"])==canonical(balances),"EK_COST")
    except (AttributeError,IndexError,TypeError,KeyError) as exc:
        raise ValueError("EK_SCHEMA") from exc


def validate_initial(s):
    require(not s["attempts"] and s["status"]=="OPEN" and
            canonical(_compile(json.loads(s["source"])))==canonical(s["data"]),"EK_ROOT")


def observe(s,actor):
    if actor!="CW":
        return {}
    d=s["data"]
    return deepcopy(dict(lots=d["lots"],balances=s["balances"],pending=s["pending"],
                         attempts=s["attempts"],withheld=d["withheld"],status=s["status"]))


def _visited(s):
    return {(q["at"],q["model"]) for q in s["attempts"]}


def choices(s,actor):
    if actor!="CW" or s["status"]=="DONE":
        return
    q=s["pending"]
    if q is not None:
        yield "return",[q["at"],q["model"],q["capacity"]]
        return
    yield "finish",[]
    d=s["data"]
    visited=_visited(s)
    for at,group in sorted(d["lots"].items()):
        for model,n in sorted(group.items()):
            if (at,model) not in visited:
                for count in range(1+int([at,model] in d["withheld"]),n+1):
                    yield "attempt",[at,model,count]


def apply(s,actor,op,args,dice):
    require(any(op==label and canonical(args)==canonical(row)
                for label,row in choices(s,actor)),"EK_ORDER")
    if op=="finish":
        s["status"]="DONE"
    elif op=="return":
        s["attempts"].append(s["pending"])
        s.update(status="OPEN",pending=None)
    else:
        d=s["data"]
        saved=s["balances"][args[0]]
        _debit(d,s["balances"],*args,_visited(s))
        try:
            quote=_quote(d,*args,dice(d["rules"]["faces"]))
        except BaseException:
            s["balances"][args[0]]=saved
            raise
        s.update(status="RETURN",pending=quote)


def release(cp,*,expected):
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name,"EK_DOMAIN")
    s=engine.restore(cp,expected=expected).state
    require(s["status"]=="DONE","EK_INCOMPLETE")
    d=s["data"]
    remaining=deepcopy(d["lots"])
    pools={}
    spent={}
    room={}
    for q in s["attempts"]:
        n=q["capacity"]
        if n:
            at,k=q["at"],q["model"]
            remaining[at][k]-=n
            pools.setdefault(at,{})[k]=dict(qty=n,trained=True,fueled=False,assigned=False)
    for at,initial_credit in d["initial"].items():
        spent[at]=[x-y for x,y in zip(initial_credit,s["balances"][at],strict=True)]
        returned=sum(r["qty"] for r in pools.get(at,{}).values())
        weight=counter_sizes.auxiliary(d["weights"],0,returned)["replacement"]
        room[at]=dict(before=d["room"][at],weight=weight,fit=weight<=d["room"][at])
    result=dict(armor=d["seal"],stop=d["stop"],parent=d["prior"],manifest=s["manifest"],
                mode=d["mode"],attempts=s["attempts"],withheld=d["withheld"],remaining=remaining,
                pools=pools,spent=spent,capacity=room,activated=False,strict="UNRESOLVED")
    return result|dict(seal=digest(result))
