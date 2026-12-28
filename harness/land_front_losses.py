"""FD. Rebuild casualty choices and verify both conserved armies from the FC archive."""
from collections import Counter
from fractions import Fraction
from itertools import product
from math import ceil,floor
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_front_outcome import _FB,stream
from land_siting import archive
from land_strongpoints import _TABLES,_read
from land import engine,front_losses as m
from land.kernel import canonical,digest,require


_FC="bf0bf5c0f8741333eec09cc44c03efd5b59ee320aab60c3dd8f1adc22d7c827b"


def _conflict(secondary):
    a=_read("p2-fd/first","77fcea6abb38f04979f991d09c2bb7736c59bc36aa9994f5fc16d715594301a8")["values"]
    b=_read("p2-fd/second","2eede3c6dc9b2dd020c18ce0ece1a511c88fb5692b7b89b114c3db8c0fb03a16")["values"]
    refs=dict(b["values_by_source"])
    require(b["roll"]==[a["die"]]*3 and a["chart"]==a["rule"]==refs["15.89"]==refs["15.73d"]
            and secondary["prisoners"][a["die"]-1]==a["chart"]
            and refs["example"]==a["example"]!=a["chart"],"FD_CONFLICT")
    return a["die"],a["example"]


def inputs():
    older=(receipt for _,_,runs in archive("FB",_FB) for _,receipt in runs)
    for (idx,seal,starts),receipt in zip(archive("FC",_FC),older,strict=True):
        require(seal==receipt["seal"] and len(starts)==(len(receipt["parts"])
                if receipt["status"]=="BASIC" else 0),"FD_ASSIGNMENT")
        for parent,first in starts:
            p=parent["start"]["plan"]
            require(idx==parent["seed"] and digest(parent)==first["proof"]
                    and canonical(receipt)==canonical(p["receipt"]),"FD_PLAN")
            yield idx,parent,first


def allocations(pool,need):
    # Enumerate a bounded box using the remaining quote per type as a ceiling.
    keys=sorted(pool)
    axes=[range(1+min(pool[k]["steps"],need//pool[k]["close"])) for k in keys]
    options=[]
    for vec in product(*axes):
        if sum(pool[k]["close"]*x for k,x in zip(keys,vec,strict=True))==need:
            options.append([[k,n] for k,n in zip(keys,vec,strict=True) if n])
    return sorted(options)


def _check(parent,first,cp,r,book):
    p=parent["start"]["plan"]
    f=first["report"]
    t=p["commit"]
    k=t["member"]
    marker=t["units"][k]
    raw=p["receipt"]["report"]["fronts"][f["at"]]
    hit=f["result"]
    s=r["settlement"]
    a,b=s["attack"],s["defense"]
    totals=book["rates"]
    history=parent["record"]["events"]+cp["record"]["events"]
    dice=stream(dict(seed=cp["seed"],record=dict(events=history,cursor=cp["record"]["cursor"])))
    require(cp["seed"]==parent["seed"] and len(dice)==8+int(hit["capt_a"])
            and dice[:8]==sum(f["dice"],[]),"FD_CURSOR")
    lost=ceil(Fraction(raw["toe"]*hit["loss_a"],100))
    draw=dice[-1] if hit["capt_a"] else None
    taken=ceil(Fraction(book["prisoners"][draw-1]*lost,100)) if draw else 0
    due=totals["dp"] if lost*100>=raw["toe"]*totals["dp_pct"] else 0
    remaining=marker["steps"]-lost
    require(a["loss"]==lost==a["other"]+a["captives"] and remaining==a["after"]>0
            and a["shell"]==(Fraction(remaining,marker["steps"])<Fraction(book["shell_fraction"]))
            and a["assigned"]==raw["toe"] and a["dp"]==due and a["captives"]==taken
            and a["cohesion"]==f["attack"]["cohesion"]-due and s["die"]==draw
            and a["spent"]==f["attack"]["spent"] and a["member"]==k,"FD_LOSS")
    ticket=dict(owner="CW",captor="AX",unit=k,count=taken,at=t["entry"]["at"],
                target=f["at"],assigned=False)
    require(s["claim"]==(ticket if taken else None) and raw["toe"]<=marker["steps"]
            and a["held"]+a["assigned"]+sum(a["pending"].values())==marker["steps"]
            and a["pending"]=={at:v["toe"] for at,v in p["receipt"]["report"]["fronts"].items()
                               if at!=f["at"]},"FD_CAPTURE")
    pool={uid:x for uid,x in t["units"].items() if x["origin"]==f["at"]}
    claims=dict(cp["record"]["events"][0]["args"])
    borne=sum(pool[key]["close"]*n for key,n in claims.items())
    require(borne==b["raw"]==floor(Fraction(hit["loss_d"]*raw["raw"][1],100))
            and pool.keys()==b["units"].keys() and b["spent"]==f["defense"]["posted"]
            and sum(claims.values())==b["loss"]==b["assigned"]-b["after"]
            and b["dp"]==0 and not any(b["cohesion"].values()),"FD_CONSERVED")
    for uid,u in pool.items():
        n=b["units"][uid]["after"]
        require(n>0 and n+claims.get(uid,0)==u["steps"] and
                b["units"][uid]["shell"]==(2*n<u["steps"]),"FD_TROOP")
    require(s["engaged"]==hit["engaged"] and s["contact"]==(not f["attack"]["probe"]
            and not hit["engaged"]),"FD_RELATION")


def run():
    secondary=_read("p2-e/reading-B",_TABLES)
    face,example=_conflict(secondary)
    rows=[]
    counts=Counter()
    for i,(idx,parent,receipt) in enumerate(inputs()):
        h=engine.Engine(m.name,m.opening(parent,expected=digest(parent)),idx)
        p=parent["start"]["plan"]
        f=receipt["report"]
        t=p["commit"]
        pool={k:x for k,x in t["units"].items() if x["origin"]==f["at"]}
        due=sum(x["close"]*x["steps"] for x in pool.values())*f["result"]["loss_d"]//100
        options=allocations(pool,due)
        require(canonical(receipt)==canonical(h.state["receipt"]) and not h.candidates("CW")
                and h.candidates("AX")==[["REMOVE",items] for items in options],"FD_MENU")
        h.submit("assign",0,"AX","REMOVE",options[i%len(options)])
        cp=h.checkpoint()
        r=m._inspect(parent,cp,expected=digest(cp))
        require(canonical(r["settlement"])==canonical(h.state["settlement"])
                and r["prior"]==receipt["seal"] and not r["activated"],"FD_RECEIPT")
        _check(parent,receipt,cp,r,secondary)
        result=r["settlement"]
        a,d=result["attack"],result["defense"]
        if result["die"]==face:
            alternative=ceil(Fraction(example*a["loss"],100))
            counts["conflicting_rolls"]+=1
            counts["changed_counts"]+=int(alternative!=a["captives"])
        counts["defense_options"]+=len(options)
        counts["nonunique"]+=int(len(options)>1)
        counts["captures"]+=int(result["claim"] is not None)
        counts["captives"]+=a["captives"]
        counts["attacker_losses"]+=a["loss"]
        counts["defender_losses"]+=d["loss"]
        counts["dp_events"]+=int(a["dp"]>0)
        counts["spent_share"]+=int(a["assigned"]==a["loss"])
        counts["pending"]+=int(bool(a["pending"]))
        counts["additional_bytes"]+=cp["record"]["cursor"]-parent["record"]["cursor"]
        counts["engaged" if result["engaged"] else "contact" if result["contact"]
               else "separate"]+=1
        rows.append([receipt["seal"],cp,r])
    require(len(rows)==320 and counts["nonunique"] and counts["captures"],"FD_EXECUTION")
    return dict(anchor=digest(rows),first_choices=len(rows),commands=len(rows),counts=dict(counts),
                assigned_guards=0,second_resolved=0,activated=0,strict_grants=0),rows
