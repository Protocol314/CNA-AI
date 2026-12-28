"""FD. Apply the first combat's losses at a known dice cursor, before custody."""
from copy import deepcopy

from . import encounter,front_outcome as fc,gunnery,opening_grades
from .kernel import _Dice,canonical,digest,integer,require


name="FD/front-losses-v1"


def _parts(p,r):
    t=p["commit"]
    k=t["member"]
    a=t["units"][k]
    at=r["at"]
    d={key:u for key,u in t["units"].items() if u["origin"]==at}
    row=p["receipt"]["report"]["fronts"][at]
    return k,a,d,row


def _menu(points,d):
    pool={k:[u["steps"],u["close"]] for k,u in d.items()}
    out=[]
    for v in gunnery.allocate(points,pool):
        if sum(n*pool[k][1] for k,n in v.items())==points:
            out.append([[k,n] for k,n in sorted(v.items()) if n])
    require(out,"UNRESOLVED_FD_ABSORPTION")
    return sorted(out)


def _quote(p,r):
    t=p["book"]["close"]
    cell=r["result"]
    k,a,d,share=_parts(p,r)
    bound=t["columns"][r["differential"]["column"]]["hi"]
    require(type(bound) is int and bound<=0 and not cell["retreat"] and not cell["capt_d"]
            and a["role"]=="line" and a["close"]==1 and d,"UNRESOLVED_FD_SCOPE")
    require(integer(t["dp"],1) and integer(t["dp_percent"],1) and t["dp_percent"]<=100
            and all(integer(i,1) and i<=100 for i in t["prisoners"]),"FD_TABLE")
    raw_a,raw_d=share["raw"]
    loss=(raw_a*cell["loss_a"]+99)//100
    need=(raw_d*cell["loss_d"])//100
    require(0<=loss<=share["toe"]<=a["steps"] and (loss or not cell["capt_a"]),"FD_ATTACK")
    require(raw_a==share["toe"] and raw_d==sum(u["steps"]*u["close"] for u in d.values()),
            "FD_MASS")
    return dict(loss=loss,need=need,capture=cell["capt_a"],orders=_menu(need,d))


def _after(steps,removed):
    require(integer(steps,1) and integer(removed) and removed<=steps,"FD_DEBIT")
    n=steps-removed
    shell=opening_grades._individual(dict(kind="line",current=n,maximum=steps)) if n else None
    return dict(before=steps,loss=removed,after=n,shell=shell)


def _post(p,r,q,rows,die,*,earlier=None):
    k,a,d,share=_parts(p,r)
    t=p["book"]["close"]
    require(die is not None if q["capture"] else die is None,"FD_ROLL")
    taken=encounter.clash["captured"](q["loss"],die,t) if q["capture"] else 0
    costs=dict(rows)
    require(canonical(rows) in [canonical(x) for x in q["orders"]],"FD_CHOICE")
    prior=0 if earlier is None else earlier["loss"]
    saved=_after(a["steps"],prior+q["loss"])
    saved.update(before=a["steps"]-prior,loss=q["loss"])
    troops={uid:_after(u["steps"],costs.get(uid,0)) for uid,u in d.items()}
    lost=sum(costs.values())
    committed=sum(u["steps"] for u in d.values())
    dp=encounter.clash["dp"]
    da=dp(q["loss"],share["toe"],t)
    dd=dp(lost,committed,t)
    held=p["receipt"]["report"]["held"]
    pending={at:p["receipt"]["report"]["fronts"][at]["toe"] for at in r["pending"]}
    reserved=0 if earlier is None else earlier["assigned"]-prior
    require(saved["after"]==held+reserved+sum(pending.values())+share["toe"]-q["loss"],
            "FD_REMAINDER")
    require(taken<=q["loss"] and sum(d[key]["close"]*n for key,n in rows)==q["need"],
            "FD_RECONCILE")
    other=committed-lost
    alive=saved["after"]>0 and other>0
    claim=None
    if taken:
        claim=dict(owner="CW",captor="AX",at=a["origin"],target=r["at"],
                   unit=k,count=taken,assigned=False)
    cell=r["result"]
    post=r["attack"]
    att=saved|dict(member=k,assigned=share["toe"],held=held,pending=pending,spent=post["spent"],
                   captives=taken,other=q["loss"]-taken,dp=da,cohesion=post["cohesion"]-da)
    dfn=dict(assigned=committed,loss=lost,raw=q["need"],after=other,units=troops,dp=dd,
             spent=deepcopy(r["defense"]["posted"]),cohesion={uid:-dd for uid in d})
    return dict(at=r["at"],attack=att,defense=dfn,claim=claim,die=die,
                engaged=alive and cell["engaged"],contact=alive and cell["provisional_contact"])


def _start(cp,r):
    require(r["phase"]=="ROLLED","FD_UNFINISHED")
    p=cp["start"]["plan"]
    q=_quote(p,r["report"])
    return dict(parent=deepcopy(cp),receipt=deepcopy(r),quote=q,phase="LOSSES",
                rows=None,settlement=None)


def opening(cp,*,expected):
    require(type(cp) is dict and cp.get("domain")==fc.name and digest(cp)==expected,
            "FD_PARENT")
    try:
        r=fc._inspect(cp["start"]["plan"],cp,expected=expected)
        return _start(cp,r)
    except (KeyError,IndexError,TypeError,AttributeError) as exc:
        raise ValueError("FD_SCHEMA") from exc


def initial_cursor(s,seed):
    cp=s["parent"]
    require(cp["seed"]==seed,"FD_SEED")
    return cp["record"]["cursor"]


def validate_initial(s):
    require(s["phase"]=="LOSSES" and canonical(s)==canonical(
            opening(s["parent"],expected=s["receipt"]["proof"])),"FD_REPLAY")


def choices(s,actor):
    if actor=="AX" and s["phase"]=="LOSSES":
        for rows in s["quote"]["orders"]:
            yield "REMOVE",deepcopy(rows)


def apply(s,actor,op,args,roll):
    require(any(canonical([op,args])==canonical([label,x]) for label,x in choices(s,actor)),
            "FD_ORDER")
    p=s["parent"]["start"]["plan"]
    q=s["quote"]
    n=roll(p["book"]["rules"]["faces"]) if q["capture"] else None
    out=_post(p,s["receipt"]["report"],q,args,n)
    s.update(phase="SETTLED",rows=deepcopy(args),settlement=out)


def validate(s):
    try:
        cp=s["parent"]
        r=s["receipt"]
        require(digest(cp)==r["proof"] and digest({k:v for k,v in r.items() if k!="seal"})==r["seal"]
                and cp["domain"]==fc.name and cp["start"]["plan"]["seal"]==r["plan"],"FD_LINK")
        outcome=dict(plan=cp["start"]["plan"],phase=r["phase"],report=r["report"])
        require(digest(outcome)==cp["record"]["state"],"FD_OUTCOME")
        other=_start(cp,r)
        if s["rows"] is not None:
            audit=_Dice(cp["seed"],cp["record"]["cursor"])
            apply(other,"AX","REMOVE",s["rows"],audit)
        require(canonical(s)==canonical(other),"FD_STATE")
    except (KeyError,IndexError,TypeError,AttributeError) as exc:
        raise ValueError("FD_SHAPE") from exc


def observe(s,actor):
    out=dict(phase=s["phase"],at=s["receipt"]["report"]["at"])
    if s["phase"]=="SETTLED":
        post=s["settlement"]
        out["loss"]=post["attack" if actor=="CW" else "defense"]["loss"]
    return out


def _inspect(parent,cp,*,expected):
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name and type(cp.get("start")) is dict
            and canonical(parent)==canonical(cp["start"].get("parent")),"FD_REBIND")
    s=engine.restore(cp,expected=expected).state
    require(s["phase"]=="SETTLED","FD_OUTSTANDING")
    r=dict(settlement=s["settlement"],prior=s["receipt"]["seal"],proof=expected,
           supply=s["receipt"]["supply"],fuel=s["receipt"]["fuel"],strict="UNRESOLVED",activated=False)
    return r|dict(seal=digest(r))


def release(v,assignment,parent,cp,*,expected):
    fc.release(v,assignment,parent,expected=digest(parent))
    return _inspect(parent,cp,expected=expected)
