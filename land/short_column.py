"""EW. One independently movable column, dated reinforcements and a shared OS clock."""
from copy import deepcopy

from . import accounts,initial,opening_march,opening_ready,opening_stacks,orders
from . import scenarios,season_clock,sheet_distance,short_placement,weather
from .kernel import SIDES,canonical,digest,integer,require,token


name="EW/short-column-v1"


def _window(w):
    scenarios.validate(w)
    require(w["case"]=="60.22" and w["start"]==[1,1] and w["stop"][1]==3
            and w["mode"]=="COMBINED" and w["through"]==[1,3] and w["holder"]=="AX"
            and w["later"]=="NORMAL" and not w["roll"] and not w["conflict"],"EW_CLOCK")


def _entry(v):
    a,p=v["admission"],v["march"]
    e=v["entry"]
    b=e["base"]
    w=v["window"]
    _window(w)
    ticket=v["ticket"]
    march=opening_march.bind(ticket,expected=p["proof"])
    require(canonical(march)==canonical(p) and canonical(ticket["source"]["source"]["base"])==
            canonical(b) and canonical(ticket["grid"])==canonical(e["grid"])
            and canonical(ticket["stacks"])==canonical(e["stacks"]),"EW_ET")
    fresh=short_placement.plan(e,expected=digest(e),style=a["style"],budget=a["budget"])
    require(canonical(fresh)==canonical(a) and a["status"]=="FOUND"
            and len(a["waves"])==w["length"] and a["manifest"]==p["manifest"]==b["seal"]
            and a["window"]==w["seal"],"EW_DEPLOY")
    k=p["member"]
    row=b["units"][k]
    u=row["unit"]
    require(u["at"]==p["origin"] and row["controller"]==k and u["side"]=="CW"
            and u["kind"]=="line" and u["assigned"] is u["attached"] is None
            and not u["holds"] and row["service"]["motor"] is not True
            and all(canonical(row[t])==canonical([0,0,0]) for t in ("received","controlled"))
            and canonical(b["roots"][k])==canonical([p["size"]]),"EW_UNIT")
    region=p["area"]["board"]["cells"]
    grid=e["grid"]
    stop=opening_stacks.review(e["stacks"],expected=digest(e["stacks"]))
    free=opening_march._stops(b,stop,grid,region,k,p["side"],p["size"],p["area"]["rules"])
    require(free==p["free"] and len({at[0] for at in region})==1 and
            all(sheet_distance.distance(grid,at,t)>0 for t in a["free"] for at in region),
            "EW_NEIGHBORHOOD")
    return len(b["units"])


def bind(v,*,expected):
    require(type(v) is dict and v.keys()=={"entry","ticket","march","window","admission","climate","table"}
            and digest(v)==expected,"EW_PROOF")
    try:
        initial_count=_entry(v)
        w,a=v["window"],v["admission"]
        c=v["climate"]
        count=w["stop"][0]
        weeks=season_clock._calendar(c,"COMMON")[:count]
        rates=[orders.ratings(v["table"],gt,leader=False,german=False) for gt in range(1,count+1)]
        tariffs=v["march"]["area"]["rules"]
        require(all(k not in tariffs or canonical(tariffs[k])==canonical(v["table"][k])
                    for k in ("ax","cw","faces")),"EW_RATINGS")
        body=deepcopy(dict(proof=expected,window=w,admission=a,march=v["march"],
                           weeks=weeks,ratings=rates,weather=c["rules"],initial=initial_count,
                           strict="UNRESOLVED",activated=False))
        plan=body|dict(seal=digest(body))
        _check(plan)
        return plan
    except (KeyError,TypeError,IndexError,AttributeError) as exc:
        raise ValueError("EW_INPUT") from exc


def _sky(p,date,holder):
    source=p["march"]["origin"]
    site=dict(kind="land",section=source[0],well=0,capacity=0)
    season=p["weeks"][date[0]-1]["selected"]
    return weather.opening(date=date,initiative=holder,rules=p["weather"],
                           sites={"sector":site},dev_season=season)


def _check(p):
    require(opening_ready._sealed(p) and p.keys()=={"proof","window","admission","march","weeks",
            "ratings","weather","initial","strict","activated","seal"}
            and initial._hash(p["proof"]) and p["activated"] is False
            and p["strict"]=="UNRESOLVED" and integer(p["initial"],1),"EW_UNSEALED")
    _window(p["window"])
    a=p["admission"]
    w=p["window"]
    opening_march._check(p["march"])
    require(opening_ready._sealed(a) and a["manifest"]==p["march"]["manifest"]
            and a["window"]==w["seal"] and a["status"]=="FOUND"
            and a["activated"] is False and a["strict"]=="UNRESOLVED"
            and len(a["waves"])==len(a["trucks"])==w["length"]
            and len(p["weeks"])==len(p["ratings"])==w["stop"][0],"EW_CHAIN")
    for i,(r,week) in enumerate(zip(p["ratings"],p["weeks"],strict=True)):
        require(r.keys()==set(SIDES) and all(type(n) is int for n in r.values())
                and token(week["selected"]) and week["text"]==week["example"]==week["selected"],
                "EW_DATE")
        _sky(p,[i+1,1],"AX")


def _new(p):
    return dict(plan=deepcopy(p),date=[1,1],phase="FIRST",actor="AX",holder="AX",
                first="",second=False,sky=None,scores=[],arrived={},received=[0,0,0],
                at=p["march"]["origin"],spent="0",cohesion=0,steps=[],periods=[])


def opening(plan,*,expected):
    require(plan["seal"]==expected,"EW_SEAL")
    _check(plan)
    return _new(plan)


def validate_initial(s):
    _check(s["plan"])
    require(canonical(s)==canonical(_new(s["plan"])),"EW_USE_REPLAY")


def _wave(s):
    return s["plan"]["admission"]["waves"][len(s["periods"])]


def _receipt(p,index):
    a=p["admission"]
    incoming={}
    for group in a["waves"][index]:
        for k in group["members"]:
            target=a["assigned"][k]
            attached=target if k in group["attached"] else None
            require(k not in incoming and (attached is None or attached in group["members"]),
                    "EW_COHORT")
            incoming[k]=dict(at=group["at"],entered=index,assigned=target,attached=attached)
    return incoming


def _sum(stock,add):
    return [x+y for x,y in zip(stock,add,strict=True)]


def _leg(s):
    return dict(plan=s["plan"]["march"],status="MARCH",at=s["at"],spent=s["spent"],
                cohesion=s["cohesion"],sky=s["sky"]["local"],steps=s["steps"])


def choices(s,actor):
    if actor!=s["actor"] or actor not in SIDES:
        return
    phase=s["phase"]
    if phase=="FIRST":
        for side in SIDES:
            yield "FIRST",[side]
    elif phase=="PORTION":
        if actor=="CW":
            yield from opening_march.choices(_leg(s),actor)
        else:
            yield "STOP",[]
    elif phase!="END":
        yield phase,[]


def _other(side):
    return "CW" if side=="AX" else "AX"


def _close(s):
    i=len(s["periods"])
    p=s["plan"]["march"]
    account=opening_march._account(p,s["spent"],s["cohesion"])
    final=accounts.close(account,p["area"]["rules"])[p["member"]]
    report={k:s[k] for k in ("date","first","holder","scores","sky","at","steps","spent")}
    s["periods"].append(report|dict(cohesion=final["cohesion"],arrivals=sorted(_receipt(s["plan"],i))))
    s.update(steps=[],spent=final["spent"],cohesion=final["cohesion"],first="",second=False,
             sky=None,scores=[])
    if i+1==s["plan"]["window"]["length"]:
        s.update(phase="END",actor="")
    else:
        date=[(i+1)//3+1,(i+1)%3+1]
        if date[1]==1:
            s.update(phase="INITIATIVE",date=date,actor="AX",holder="")
        else:
            s.update(phase="FIRST",date=date,actor=s["holder"])


def apply(s,actor,op,args,roll):
    require(actor in SIDES and (op,args) in choices(s,actor),"EW_ORDER")
    p=s["plan"]
    i=len(s["periods"])
    if op=="INITIATIVE":
        check=dict(ratings=p["ratings"][i//3],scores=[])
        orders.apply(check,actor,op,args,roll)
        s.update(phase="FIRST",holder=check["winner"],actor=check["winner"],scores=check["scores"])
    elif op=="FIRST":
        s.update(first=args[0],phase="WEATHER")
    elif op=="WEATHER":
        t=_sky(p,s["date"],s["holder"])
        weather.apply(t,actor,"DETERMINE",[],roll)
        sky={k:t[k] for k in ("weather","season","area","dice")}
        s["sky"]=sky|dict(local=t["sites"]["sector"]["weather"])
        if _wave(s):
            s.update(phase="ARRIVE",actor="CW")
        else:
            s.update(phase="PORTION",actor=s["first"])
    elif op=="ARRIVE":
        incoming=_receipt(p,i)
        require(incoming and not incoming.keys()&s["arrived"].keys(),"EW_ONCE")
        s["arrived"].update(incoming)
        s.update(received=_sum(s["received"],p["admission"]["trucks"][i]),
                 phase="PORTION",actor=s["first"])
    elif op=="STEP":
        leg=_leg(s)
        opening_march._post(leg,*args)
        s.update({k:leg[k] for k in ("at","spent","cohesion")})
    elif op=="STOP" and not s["second"]:
        s.update(second=True,actor=_other(actor))
    else:
        require(op=="STOP" and s["second"],"EW_STOP")
        _close(s)


def validate(s):
    p=s["plan"]
    w=p["window"]
    phase=s["phase"]
    done=len(s["periods"])
    final=done==w["length"]
    require(phase in ("INITIATIVE","FIRST","WEATHER","ARRIVE","PORTION","END")
            and (phase=="END")==final and done<=w["length"] and type(s["second"]) is bool
            and s["date"]==(w["stop"] if final else [done//3+1,done%3+1])
            and opening_ready._sealed(p),"EW_STATE")
    holder=s["holder"]
    first=s["first"]
    require((holder in SIDES if phase!="INITIATIVE" else holder=="" and done%3==0 and done)
            and (done>=3 or holder=="AX") and (first in SIDES if phase in
                 ("WEATHER","ARRIVE","PORTION") else first=="")
            and (phase=="PORTION" or not s["second"] and not s["steps"] and s["spent"]=="0")
            and (s["sky"] is not None)==(phase in ("ARRIVE","PORTION")),"EW_PHASE")
    active=_other(first) if s["second"] else first
    require(s["actor"]=={"INITIATIVE":"AX","FIRST":holder,"WEATHER":holder,
                          "ARRIVE":"CW","PORTION":active,"END":""}[phase]
            and (phase!="ARRIVE" or _wave(s)),"EW_ACTOR")
    people={}
    receipts=[0,0,0]
    for i in range(done+int(phase=="PORTION")):
        add=_receipt(p,i)
        require(not add.keys()&people.keys(),"EW_DUPLICATE")
        people.update(add)
        receipts=_sum(receipts,p["admission"]["trucks"][i])
    require(canonical(people)==canonical(s["arrived"]) and canonical(receipts)==canonical(s["received"])
            and s["at"] in p["march"]["free"] and s["at"] not in p["march"]["encumbered"],
            "EW_ROSTER")
    accounts.validate(opening_march._account(p["march"],s["spent"],s["cohesion"]),
                      p["march"]["area"]["rules"])


def observe(s,actor):
    visible={k:s[k] for k in ("date","phase","actor","holder","first","second","sky","scores")}
    if actor=="CW":
        visible.update({k:s[k] for k in ("at","spent","cohesion","arrived","received")})
    return deepcopy(visible)


def release(v,cp,*,expected):
    """Recreate the complete position overlay from its authenticated host parents."""
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name and "start" in cp,"EW_DOMAIN")
    plan=bind(v,expected=digest(v))
    require(canonical(cp["start"])==canonical(_new(plan)),"EW_REBIND")
    s=engine.restore(cp,expected=expected).state
    a=plan["admission"]
    require(s["phase"]=="END" and s["arrived"].keys()==a["assigned"].keys(),"EW_PARTIAL")
    old={k:z["unit"]["at"] for k,z in v["entry"]["base"]["units"].items()}
    old[plan["march"]["member"]]=s["at"]
    new={k:z["at"] for k,z in s["arrived"].items()}
    require(not old.keys()&new.keys() and len(old)==plan["initial"],"EW_POSITION")
    out=dict(proof=expected,source=plan["proof"],manifest=a["manifest"],admission=a["seal"],
             positions=old|new,entered=s["arrived"],received=s["received"],periods=s["periods"],
             stop=s["date"],portions=2*len(s["periods"]),winner=None,activated=False,
             strict="UNRESOLVED")
    return out|dict(seal=digest(out))
