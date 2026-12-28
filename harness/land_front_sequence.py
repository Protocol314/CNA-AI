"""FF. Audit the second combat by continuing FD bytes and both original shares."""
from collections import Counter
from fractions import Fraction
from math import ceil,floor
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_front_guards import _FD
from land_front_losses import allocations
from land_front_outcome import sources,stream,_table,_limit,_independent
from land_siting import archive
from land import engine,front_sequence as m
from land.kernel import canonical,digest,require


_FE="6c9af236175d14db6aa60100d2d58d0e79e15cff13758b6425c0c90a6472051e"


def inputs():
    losses=archive("FD",_FD)
    posts=archive("FE",_FE)
    for (_,loss,a),(key,post,b,hold) in zip(losses,posts,strict=True):
        require(key==a["seal"]==b["prior"] and b["proof"]==digest(post)
                and not b["held"] and b["phase"] in ("CLEAR","TRANSFERRED")
                and a["proof"]==digest(loss) and bool(hold)==bool(a["settlement"]["claim"]),
                "FF_LINK")
        yield loss,a,post,b


def _total(entry,rate,points):
    return ceil(Fraction(points*rate,100)) if entry else floor(Fraction(points*rate,100))


def _dice(parent,cp):
    fc=parent["start"]["parent"]
    events=[e for item in (fc,parent,cp) for e in item["record"]["events"]]
    last=cp["record"]["cursor"]
    seed=parent["seed"]
    require(seed==fc["seed"]==cp["seed"] and
            cp["record"]["events"][0]["draws"][0]["index"]==parent["record"]["cursor"],"FF_INDEX")
    values=stream(dict(seed=seed,record=dict(events=events,cursor=last)))
    prior=parent["record"]["events"][0]["draws"]
    return values[8+int(bool(prior)):]


def _verify(data,parent,one,post,guard,cp,r,c):
    base,mm,price,_=data
    p=parent["start"]["parent"]["start"]["plan"]
    t=p["commit"]
    first=one["settlement"]
    earlier=first["attack"]
    at,=earlier["pending"]
    parts=p["receipt"]["report"]["fronts"]
    share=parts[at]
    report=r["report"]
    now=r["settlement"]
    v=_dice(parent,cp)
    i,size,terrain,grade,charge=_table(data,p,at)
    level=charge["cohesion"]-earlier["dp"]
    require(report["at"]==at and not report["pending"] and report["size"]==[grade,"division"]
            and report["terrain"]==terrain and report["attack"]==charge|dict(cohesion=level,price=0)
            and sum(report["dice"],[])==v[:8] and level==earlier["cohesion"],"FF_COHESION")
    rated=[]
    for j,(start,row) in enumerate(((p["base"],level),(p["sites"][at]["base"],0))):
        pair=v[2*j]*10+v[2*j+1]
        raw=next(x for low,x in reversed(mm[str(row)]) if pair>=low)
        value=_limit(base,start,raw)
        rated.append(value)
        require(report["morale"][j]==dict(surrender=False,shift=raw,rating=value),"FF_MORALE")
    col=max(0,i+rated[0]-rated[1])
    diff=report["differential"]
    require(diff["column"]==col and diff["size"]==size and base["bands"][col]==diff["final"]
            and diff["final"]<=price["threshold"] and report["defense"]["net"]==price["reduced"]
            and set(now["defense"]["spent"].values())=={price["reduced"]},"FF_COLUMN")
    result=_independent(base,None,col,v[4:6],v[6:8])
    require(result and not result["capt_d"] and not result["retreat"]
            and all(x==report["result"][k] for k,x in result.items())
            and len(v)==8+int(result["capt_a"]),"FF_CRT")
    pool={k:u for k,u in t["units"].items() if u["origin"]==at}
    due=_total(False,result["loss_d"],share["raw"][1])
    menu=allocations(pool,due)
    choices=cp["record"]["events"][1]["args"]
    spent=dict(choices)
    require(cp["record"]["events"][1]["action"]=="REMOVE" and choices in menu
            and now["defense"]["loss"]==sum(spent.values()),"FF_ALLOCATION")
    rate=base["rates"]
    lost=_total(True,result["loss_a"],share["toe"])
    taken=_total(True,base["prisoners"][v[-1]-1],lost) if len(v)==9 else 0
    dp=rate["dp"] if lost*100>=share["toe"]*rate["dp_pct"] else 0
    after=earlier["before"]-earlier["loss"]-lost
    b=now["attack"]
    require(b["member"]==earlier["member"] and b["before"]==earlier["after"]
            and b["loss"]==lost and b["other"]+taken==lost and b["captives"]==taken
            and b["assigned"]==share["toe"] and b["dp"]==dp and b["after"]==after>0
            and b["cohesion"]==level-dp and b["spent"]==earlier["spent"],"FF_LOSS")
    ledger=r["ledger"]
    joint=ledger["attack"]
    sites=ledger["sites"]
    require(sites[first["at"]]["guard"]==guard["handoff"]
            and joint["after"]==after and joint["captives"]==taken+earlier["captives"]
            and joint["other"]+joint["captives"]+after==earlier["before"]
            and joint["shell"]==(2*after<earlier["before"]),"FF_TOTAL")
    guard2=sites[at]["guard"]
    require(bool(guard2)==bool(taken),"FF_NEW")
    expected={k:u["steps"]-spent.get(k,0) for k,u in pool.items()}
    if taken:
        uid=cp["record"]["events"][2]["args"][0]
        require(pool[uid]["role"]=="line" and expected[uid]>1 and guard2["donor"]["unit"]==uid
                and guard2["prisoners"]["count"]==taken and guard2["prisoners"]["spent"]==0
                and guard2["route"]==[t["entry"]["at"],at]
                and guard2["guard"]["spent"]==price["reduced"],"FF_GUARD")
        expected[uid]-=1
        if guard["handoff"]:
            require(guard2["guard"]["id"]!=guard["handoff"]["guard"]["id"],"FF_DISTINCT")
    require(sites[at]["field"]==expected and len(sites)==2,"FF_FIELD")
    c["first_dp"]+=int(earlier["dp"]>0)
    c["first_engaged"]+=int(first["engaged"])
    c["engaged_exhausted"]+=int(first["engaged"] and earlier["loss"]==earlier["assigned"])
    c["second_dp"]+=int(dp>0)
    c["first_claim"]+=int(bool(first["claim"]))
    c["second_claim"]+=int(bool(taken))
    c["both_claims"]+=int(bool(first["claim"] and taken))
    c["ending_shell"]+=int(joint["shell"])
    c["second_attacker_loss"]+=lost
    c["second_defender_loss"]+=sum(spent.values())
    c["second_captives"]+=taken
    c["second_choices"]+=len(menu)
    c["new_bytes"]+=cp["record"]["cursor"]-parent["record"]["cursor"]
    c["accepted"]+=len(v)
    c["commands"]+=len(cp["record"]["events"])


def run():
    _,data=sources()
    counts=Counter()
    rows=[]
    singles=0
    index={}
    for i,(loss,record,post,handoff) in enumerate(inputs()):
        if not record["settlement"]["attack"]["pending"]:
            singles+=1
            continue
        state=m._new(loss,post)
        h=engine.Engine(m.name,state,loss["seed"])
        h.submit("second",0,"CW","FIGHT",[state["at"]])
        if h.state["phase"]=="LOSSES":
            options=h.candidates("AX")
            h.submit("casualties",1,"AX",*options[i%len(options)])
        if h.state["phase"]=="TRANSFER":
            options=h.candidates("AX")
            h.submit("escort",2,"AX",*options[i%len(options)])
        cp=h.checkpoint()
        r=m._inspect(loss,post,cp,expected=digest(cp))
        require(r["phase"]=="COMPLETE" and not r["activated"] and not r["reason"],"FF_BLOCK")
        _verify(data,loss,record,post,handoff,cp,r,counts)
        key=loss["start"]["parent"]["start"]["plan"]["receipt"]["seal"]
        index.setdefault(key,[]).append([r["report"]["at"],r["ledger"]["attack"]["after"]])
        rows.append([key,cp,r])
    require(singles==96 and len(rows)==224==2*len(index)
            and all(len(x)==2 and x[0][0]!=x[1][0] for x in index.values()),"FF_PAIRS")
    changed=sum(a[1]!=b[1] for a,b in index.values())
    return dict(anchor=digest(rows),orders=len(index),paths=len(rows),excluded_singles=singles,
                distinct_survivals=changed,counts=dict(counts),strict_grants=0,activated=0),rows
