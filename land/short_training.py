"""EY. A stationary opening class on the same clock as a moving column."""
from copy import deepcopy

from . import academy,initial,opening_ready,short_column
from .kernel import SIDES,canonical,digest,integer,require


name="EY/short-training-v1"


def _group(b,s,at,root,keys):
    target=s["units"][root]["morale"]
    ceiling,base=target
    steps=maximum=0
    rates=[]
    infantry=False
    for k in keys:
        row=b["units"][k]
        u=row["unit"]
        a=s["units"][k]
        hq=u["kind"]=="hq"
        require(row["controller"]==root and u["at"]==at and u["side"]=="CW"
                and a["nation"]=="CW" and a["morale"]==target and integer(a["pace"],1)
                and a["armed"] is False and not any(row["received"]),"EY_COHORT")
        if k!=root or len(keys)>1:
            require(a["pending"]==["TRAINING"] and u["holds"]==["TRAINING"]
                    and (u["assigned"]==u["attached"]),"EY_MEMBERSHIP")
        if hq:
            require(a["role"]=="HQ" and set(a["issues"])<={"NO_CEILING"},"EY_HQ")
        else:
            require(u["kind"]=="line" and u["level"]=="battalion" and a["role"] in ("INB","REB")
                    and not a["issues"] and integer(u["current"],1) and integer(u["maximum"],1)
                    and u["current"]<=u["maximum"],"EY_STRENGTH")
            infantry|=a["role"]=="INB"
            steps+=u["current"]
            maximum+=u["maximum"]
        rates.append(a["pace"])
    sizes=b["roots"][root]
    require(infantry and len(sizes)==1 and integer(sizes[0],1),"EY_SIZE")
    return dict(side="CW",at=at,kind="infantry",level=b["units"][root]["unit"]["level"],
                steps=steps,maximum=maximum,base=base,ceiling=ceiling,spent="0",progress=0,
                cpa=min(rates),cohesion=0,training=False,combat=True,has_tanks=False,role="line",
                stack=sizes[0])


def _eligible(b,s,k,r):
    row=b["units"][k]
    u=row["unit"]
    a=s["units"][k]
    num,den=r["instructor_ratio"]
    return (u["side"]=="CW" and opening_ready._foot(row,a,s["roots"][k]["members"])
            and not u["holds"] and u["attached"] is None and a["morale"][0]==a["morale"][1]
            and integer(u["current"],1) and integer(u["maximum"],1)
            and u["current"]<=u["maximum"] and u["current"]*den>=u["maximum"]*num)


def _program(v,p,expected):
    ticket=v["trial"]["ticket"]
    q=ticket["source"]["source"]
    b=q["base"]
    s=opening_ready.screen(q,expected=digest(q))
    course=s["course"]
    require(course and s["seal"]==ticket["source"]["review"],"EY_REGISTER")
    head=course["root"]
    students=course["students"]
    at=s["roots"][head]["at"]
    r=v["rules"]
    academy._rates(r)
    tariffs=p["march"]["area"]["rules"]
    require(all(canonical(r[k])==canonical(tariffs[k]) for k in r.keys()&tariffs.keys()),
            "EY_RATES")
    ground=ticket["stacks"]["ground"]
    site=ticket["stop"]["sites"][at]
    limit=ground["scale"]["city"]
    require(at in r["schools"]["CW"] and at not in p["march"]["area"]["board"]["cells"]
            and ground["first"][at][0]==ground["second"][at][0]=="CITY"
            and site["limits"]==[limit] and site["status"]=="FIT" and len(site["outcomes"])==1
            and site["pending"]==[head],"EY_SITE")
    used=site["outcomes"][0][0]
    require(all(len(b["roots"][k])==1 for k in site["pieces"])
            and sum(b["roots"][k][0] for k in site["pieces"])==used,"EY_DISCOUNTS")
    members={head:_group(b,s,at,head,students)}
    require(members[head]["base"]<members[head]["ceiling"],"EY_COMPLETE")
    plans={}
    for k in site["pieces"]:
        if k!=head and _eligible(b,s,k,r):
            members[k]=_group(b,s,at,k,[k])
            plans[k]={head:k}
    fixed=used-sum(u["stack"] for u in members.values())
    w=p["window"]
    course=dict(side="CW",proof=digest([expected,s["seal"],v["proof"]]),first=w["start"],rules=r,
                units=members,pools={},sites={at:[limit,fixed,True]},arrivals={},
                costs=[{} for _ in range(w["length"])],plans=plans,
                policy={k:"COMMON" for k in academy._POLICIES})
    return dict(column=p,classroom=course,students=students,head=head,proof=expected)


def bind(v,*,expected):
    require(type(v) is dict and v.keys()=={"trial","proof","rules"} and initial._hash(v["proof"])
            and digest(v)==expected,"EY_PIN")
    try:
        p=short_column.bind(v["trial"],expected=digest(v["trial"]))
        body=deepcopy(_program(v,p,expected))
        academy.opening(body["classroom"],expected=digest(body["classroom"]))
        return body|dict(seal=digest(body))
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError("EY_INPUT") from exc


def opening(p,*,expected):
    require(opening_ready._sealed(p) and expected==p["seal"],"EY_SEAL")
    c=short_column.opening(p["column"],expected=p["column"]["seal"])
    a=academy.opening(p["classroom"],expected=digest(p["classroom"]))
    return dict(column=c,classroom=a,students=deepcopy(p["students"]),head=p["head"],
                proof=p["proof"],pin=expected,phase=c["phase"],actor=c["actor"],
                selected=None,reports=[])


def validate_initial(s):
    short_column.validate_initial(s["column"])
    require(s["selected"] is None and not s["reports"] and s["classroom"]["i"]==0,"EY_REPLAY")


def choices(s,actor):
    if actor!=s["actor"] or actor not in SIDES:
        return
    if s["phase"]=="COURSE":
        yield from academy.choices(s["classroom"],actor)
    else:
        yield from short_column.choices(s["column"],actor)


def _summary(s,i):
    a=s["classroom"]
    v=a["plan"]
    t=v["units"][s["head"]]
    at=t["at"]
    c=s["column"]
    row=a["reports"][i]
    reserved=sum(g["reserve"] for wave in c["plan"]["admission"]["waves"][:i+1]
                 for g in wave if g["at"]==at)
    low,high=row["capacity"][at]
    limit,other,_=v["sites"][at]
    total=other+sum(u["stack"] for u in v["units"].values())
    require(low==high and total+reserved<=limit and row["at"]==c["periods"][i]["date"]
            and not row["costs"],"EY_WINDOW")
    log=row["log"]
    teacher=log[0]["instructor"] if log else None
    require(low==total-(v["units"][teacher]["stack"] if teacher else 0),"EY_EXEMPTION")
    period=v["rules"]["morale_period"]
    credit=sum(bool(r["log"]) for r in a["reports"][:i+1])
    gains,progress=divmod(credit,period)
    base=t["base"]+gains
    remain=(t["ceiling"]-base)*period-progress
    require(remain>=0 and (not log or len(log)==1 and log[0]["student"]==s["head"]
            and log[0]["base"]==base and log[0]["progress"]==progress),"EY_CREDIT")
    return dict(at=row["at"],teacher=teacher,base=base,progress=progress,remaining=remain,
                occupied=low+reserved,reserved=reserved)


def apply(s,actor,op,args,roll):
    require((op,args) in choices(s,actor),"EY_ORDER")
    c=s["column"]
    if s["phase"]=="COURSE":
        require(op in ("STUDY","WAIT"),"EY_MODE")
        s["selected"]=[op,deepcopy(args)]
    else:
        close=op=="STOP" and c["second"]
        short_column.apply(c,actor,op,args,roll)
        if op=="WEATHER":
            s.update(actor="CW",phase="COURSE")
            return
        if close:
            a=s["classroom"]
            academy.apply(a,"CW",*s["selected"],roll)
            require(a["phase"]!="UNRESOLVED","EY_UNRESOLVED")
            s["reports"].append(_summary(s,a["i"]-1))
            s["selected"]=None
    s.update(phase=c["phase"],actor=c["actor"])


def validate(s):
    c,a=s["column"],s["classroom"]
    short_column.validate(c)
    academy.validate(a)
    p=dict(column=c["plan"],classroom=a["plan"],proof=s["proof"],students=s["students"],
           head=s["head"])
    i=a["i"]
    require(digest(p)==s["pin"] and i==len(c["periods"])==len(s["reports"])
            and (a["phase"]=="DONE")==(c["phase"]=="END") and a["phase"]!="UNRESOLVED"
            and s["head"] in s["students"] and p["classroom"]["first"]==c["plan"]["window"]["start"]
            and len(p["classroom"]["costs"])==c["plan"]["window"]["length"],"EY_CLOCK")
    middle=c["phase"] in ("ARRIVE","PORTION")
    if s["phase"]=="COURSE":
        require(middle and s["actor"]=="CW" and not c["steps"] and not c["second"]
                and s["selected"] is None and (c["phase"]=="ARRIVE" or not short_column._wave(c)),
                "EY_COURSE")
    else:
        require(s["phase"]==c["phase"] and s["actor"]==c["actor"]
                and (s["selected"] in [[op,args] for op,args in academy.choices(a,"CW")]
                     if middle else s["selected"] is None),"EY_SELECTED")
    require(canonical(s["reports"])==canonical([_summary(s,j) for j in range(i)]),"EY_HISTORY")


def observe(s,actor):
    view=short_column.observe(s["column"],actor)
    view.update(phase=s["phase"],actor=s["actor"])
    if actor=="CW":
        view.update(students=s["students"],training=academy.observe(s["classroom"],actor),
                    selected=s["selected"],reports=s["reports"])
    return deepcopy(view)


def release(v,cp,*,expected):
    """Carry a separately replayable EW checkpoint without any course orders."""
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name,"EY_DOMAIN")
    p=bind(v,expected=digest(v))
    start=opening(p,expected=p["seal"])
    require(canonical(cp.get("start"))==canonical(start),"EY_REBIND")
    s=engine.restore(cp,expected=expected).state
    require(s["phase"]=="END","EY_PARTIAL")
    h=engine.Engine(short_column.name,start["column"],cp["seed"])
    for e in cp["record"]["events"]:
        if e["action"] not in ("WAIT","STUDY"):
            h.submit(e["id"],h.version,e["actor"],e["action"],e["args"])
    require(canonical(h.state)==canonical(s["column"])
            and h.record()["cursor"]==cp["record"]["cursor"],"EY_CONSERVATION")
    end=s["reports"][-1]
    out=dict(column=h.checkpoint(),proof=expected,students=s["students"],stop=s["column"]["date"],
             morale={k:end["base"] for k in s["students"]},reports=s["reports"],
             activated=False,strict="UNRESOLVED")
    return out|dict(seal=digest(out))
