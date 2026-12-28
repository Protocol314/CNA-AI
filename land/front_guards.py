"""FE. Optional direct handoff after an opening combat, before the convoy window."""
from copy import deepcopy

from . import custody,front_commitment as fb,front_losses as fd,front_outcome as fc,initial
from . import opening_grades,opening_ready,sheet_distance,terrain
from .kernel import canonical,digest,integer,require,token


name="FE/front-guards-v1"


def _route(a,p):
    t=p["commit"]
    e=t["entry"]
    require(digest(a)==e["source"],"FE_GEOGRAPHY")
    q=a["source"]["source"]
    rules=a["rules"]
    row=q["loads"]["units"][e["member"]]
    card=q["catalog"]["index"][row["nation"]][row["code"]]
    power=card["ratings"]["defense"]
    require(integer(power) and card["role"]=="INB" and not card["conditional"],"FE_DEFENSE")
    require(all(q["army"]["units"][k]["maximum"]==unit["steps"]
                for k,unit in t["units"].items()),"FE_FULL")
    positions={}
    pending=[]
    for at,site in p["sites"].items():
        head=site["head"]
        f=e["support"][at]
        feature,link=f["border"]
        require(site["edge"]==fc._INVERSE[feature] and
                sheet_distance.distance(a["grid"],e["at"],at)==1,"FE_PATH")
        try:
            terrain.quote(rules,"CW","line",False,"clear","clear",site["edge"],link,link,"normal")
        except ValueError as exc:
            if not str(exc).startswith(("ILLEGAL_","UNRESOLVED_")):
                raise
            pending.append(at)
        weights=q["base"]["roots"][head]
        require(min(weights)==f["points"],"FE_STACK")
        positions[at]=max(weights)
    return dict(source=e["source"],proof=t["seal"],size=e["size"],power=power,
                stack=rules["zoc_stack"],cutoff=rules["zoc_strength"],
                limit=rules["terrain"]["clear"][3],positions=positions,
                **({"pending":sorted(pending)} if pending else {}))


def _verify_route(t,route,rules):
    require(opening_ready._sealed(t) and route["proof"]==t["seal"]
            and route["source"]==t["entry"]["source"] and route["size"]==t["entry"]["size"]
            and route["positions"].keys()==set(t["targets"]) and integer(route["size"],1)
            and all(integer(route[k]) for k in ("power","stack","cutoff","limit"))
            and all(integer(i,1) for i in route["positions"].values()),"FE_ROUTE")
    keys={"free","capacity","limit","camp","guard","convoy","infantry"}
    require(rules.keys()==keys|{"proof","timing","stack_cost"} and initial._hash(rules["proof"])
            and rules["timing"] in ("POST","COMMON") and integer(rules["stack_cost"],1)
            and all(integer(rules[k],1) for k in keys) and rules["capacity"]<=rules["limit"]
            and rules["camp"]<=rules["limit"] and rules["infantry"]==1,"FE_TERMS")
    pending=route.get("pending",[])
    require(type(pending) is list and pending==sorted(set(pending))
            and set(pending)<=set(t["targets"]),"FE_PATHS")


def _setup(t,r,route,rules,*,previous=0):
    fb.opening(t,expected=t["seal"])
    require(opening_ready._sealed(r) and r["strict"]=="UNRESOLVED" and r["activated"] is False
            and r["supply"]==r["fuel"]=="ASSUMED" and initial._hash(r["proof"]),"FE_RESULT")
    _verify_route(t,route,rules)
    s=r["settlement"]
    a,d=s["attack"],s["defense"]
    k=t["member"]
    at=s["at"]
    troops={uid:x for uid,x in t["units"].items() if x["origin"]==at}
    require(all(integer(a[x]) for x in ("before","assigned","loss","after","captives","other"))
            and all(integer(d[x]) for x in ("assigned","loss","after","dp"))
            and 0<a["assigned"]<=a["before"] and a["loss"]<=a["assigned"]
            and at in t["targets"] and troops.keys()==d["units"].keys() and a["member"]==k
            and a["after"]+a["loss"]==a["before"] and integer(previous)
            and a["before"]+previous==t["units"][k]["steps"]
            and a["loss"]==a["captives"]+a["other"] and integer(a["captives"])
            and type(s["engaged"]) is type(s["contact"]) is bool,"FE_FORCE")
    for uid,u in troops.items():
        row=d["units"][uid]
        require(integer(row["after"]) and integer(row["loss"]) and row["before"]==u["steps"]
                and canonical(row)==canonical(fd._after(u["steps"],row["loss"]))
                and integer(d["spent"][uid]) and type(d["cohesion"][uid]) is int
                and d["cohesion"][uid]==-d["dp"],"FE_LOSSES")
    require(sum(x["after"] for x in d["units"].values())==d["after"]
            and d["assigned"]==d["loss"]+d["after"]==sum(u["steps"] for u in troops.values()),
            "FE_BALANCE")
    claim=s["claim"]
    if claim is None:
        require(not a["captives"],"FE_UNCLAIMED")
        return [],""
    require(integer(a["captives"],1) and canonical(claim)==canonical(dict(owner="CW",captor="AX",
            unit=k,count=a["captives"],assigned=False,at=t["entry"]["at"],target=at)),"FE_CLAIM")
    if at in route.get("pending",[]):
        return [],"UNRESOLVED_FE_PATH"
    if rules["timing"]!="POST":
        return [],"UNRESOLVED_FE_ESCORT"
    if not d["after"] or s["engaged"]:
        return [],"UNRESOLVED_FE_OCCUPANT"
    if route["size"]>route["stack"] and route["power"]*a["after"]>=route["cutoff"]:
        return [],"UNRESOLVED_FE_CONTROL"
    if route["positions"][at]+rules["stack_cost"]>route["limit"]:
        return [],"UNRESOLVED_FE_STOP"
    if a["captives"]>min(rules["camp"],rules["capacity"],rules["limit"]):
        return [],"UNRESOLVED_FE_GROUP"
    eligible=sorted(uid for uid,u in troops.items() if u["role"]=="line"
                    and d["units"][uid]["after"]>rules["infantry"] and d["spent"][uid]<=rules["guard"])
    return eligible,"" if eligible else "UNRESOLVED_FE_DONOR"


def _plan(t,r,route,rules):
    p=deepcopy(dict(commit=t,receipt=r,route=route,rules=rules))
    donors,held=_setup(t,r,route,rules)
    p.update(donors=donors,held=held,strict="UNRESOLVED",activated=False)
    return p|dict(seal=digest(p))


def bind(v,orders,first,loss,rules,*,expected):
    require(digest([v,orders,first,loss,rules])==expected,"FE_INPUT")
    try:
        r=fd.release(v,orders,first,loss,expected=digest(loss))
        p=first["start"]["plan"]
        return _plan(p["commit"],r,_route(v["commitment"]["approach"],p),rules)
    except (KeyError,IndexError,TypeError,AttributeError) as exc:
        raise ValueError("FE_SCHEMA") from exc


def opening(p,*,expected):
    try:
        require(p["seal"]==expected and canonical(p)==canonical(
                _plan(p["commit"],p["receipt"],p["route"],p["rules"])),"FE_PLAN")
    except (KeyError,IndexError,TypeError,AttributeError) as exc:
        raise ValueError("FE_PLAN") from exc
    phase="BLOCKED" if p["held"] else "TRANSFER" if p["donors"] else "CLEAR"
    return dict(plan=deepcopy(p),phase=phase,handoff=None)


def choices(s,actor):
    if s["phase"]=="TRANSFER" and actor=="AX":
        for k in s["plan"]["donors"]:
            yield "ACCEPT",[k]


def _accept(p,uid):
    record=p["receipt"]
    s=record["settlement"]
    at=s["at"]
    d=s["defense"]
    rules=p["rules"]
    sent=rules["infantry"]
    claim=s["claim"]
    officer="guard/"+digest([record["seal"],uid])
    require(officer not in p["commit"]["units"] and token(officer),"FE_ID")
    guard=dict(id=officer,side="AX",source=uid,at=at,steps=sent,spent=d["spent"][uid],
               cpa=rules["guard"],cohesion=d["cohesion"][uid],assigned=True)
    body=d["units"][uid]
    left=body["after"]-sent
    shell=opening_grades._individual(dict(kind="line",maximum=body["before"],current=left))
    donor=dict(unit=uid,after=left,shell=shell,spent=guard["spent"],cohesion=guard["cohesion"])
    lot=dict(source=claim["unit"],owner=claim["owner"],count=claim["count"],status="held",
             at=at,spent=0,cpa=rules["convoy"],custodian=officer)
    group=custody.sites(dict(guards={officer:guard},lots={"first":lot},
                              rules=dict(threshold=rules["camp"])))[at]
    require(left>0 and left+sent==body["after"] and group["guards"]==sent
            and group["count"]==s["attack"]["captives"] and not group["camp"],"FE_COUNTS")
    return dict(route=[claim["at"],at],donor=donor,guard=guard,prisoners=lot,site=group)


def apply(s,actor,op,args,roll):
    require(type(args) is list and (op,args) in choices(s,actor),"FE_ORDER")
    s.update(phase="TRANSFERRED",handoff=_accept(s["plan"],args[0]))


def validate(s):
    try:
        p=s["plan"]
        other=opening(p,expected=p["seal"])
        if s["handoff"] is not None:
            apply(other,"AX","ACCEPT",[s["handoff"]["donor"]["unit"]],None)
        require(canonical(s)==canonical(other),"FE_STATE")
    except (KeyError,IndexError,TypeError,AttributeError) as exc:
        raise ValueError("FE_STATE") from exc


def validate_initial(s):
    require(s["handoff"] is None,"FE_REPLAY")


def observe(s,actor):
    out=dict(at=s["plan"]["receipt"]["settlement"]["at"])
    if actor=="AX":
        out["phase"]="TRANSFER" if s["phase"]=="TRANSFER" else "CLOSED"
        if s["handoff"]:
            out["guard"]=s["handoff"]["guard"]["id"]
    return out


def _inspect(p,cp,*,expected):
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name and
            canonical(cp.get("start"))==canonical(opening(p,expected=p["seal"])),"FE_REBIND")
    s=engine.restore(cp,expected=expected).state
    require(s["phase"]!="TRANSFER" and not cp["record"]["cursor"],"FE_PENDING")
    r=dict(phase=s["phase"],proof=expected,prior=p["receipt"]["seal"],handoff=s["handoff"],
           plan=p["seal"],held=p["held"],strict="UNRESOLVED",activated=False,
           supply=p["receipt"]["supply"],fuel=p["receipt"]["fuel"])
    return r|dict(seal=digest(r))


def release(v,orders,first,loss,rules,cp,*,expected):
    p=bind(v,orders,first,loss,rules,expected=digest([v,orders,first,loss,rules]))
    return _inspect(p,cp,expected=expected)
