"""DU. Opening combat size, weight bands and independent subset checks."""
from collections import Counter
from itertools import product
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_extra_attachments import inputs as earlier
from land_grades import raw as strength_sources
from land_siting import archive,sources
from land import opening_grades as m,counter_sizes
from land.kernel import canonical,digest,require

_DT="1c8c7883adeef5634d1687373aa9d39d7dde0967310b78077f37583e9baf16e0"
_DS="7b82d0a85ad827dc44919277328abf7f5f2c09edf8836548c812c6a39cb4cb13"
_DR="d5fe763ce7c90d7cb7dc1bc6d97ced2b9cbd31145f178b4954e0774591c16f3f"


def _army(plan,dq,dp,load,single,report,limits,special,base):
    people={}
    book=load["loadout"]["roster"]["catalog"]["index"]
    for k,r in plan["units"].items():
        row={t:r[t] for t in ("physical","level","at","assigned","attached","side")}
        holds=set(r["holds"])
        grade=special if k==base["base"] else dq["units"][k]["grade"]
        kind="hq"
        current=maximum=None
        slots=[]
        if r["hq"]:
            slots=limits[k]
            if len(slots)!=1:
                holds.add("DIVISOR")
            if report["heads"][k]["status"]!="MATCH":
                holds.add("REGULAR")
        elif grade=="company":
            kind="company"
        else:
            source=dp["units"][k]
            profile=book[source["nation"]].get(source["code"])
            kind="single" if k in single else "gun" if dq["units"][k]["role"]=="ARB" else "line"
            if profile is not None and "CODE_REVIEW" not in source["issues"]:
                maximum=profile["maximum"]
                if maximum is not None and source["audit"]!="HELD":
                    current=source["toe"]
            if current is None:
                holds.add("STRENGTH")
            if k in plan["parts"]:
                part=plan["parts"][k]
                require(current==part["total"] and not part["points"],"DU_SPLIT")
                current=[1,current-1]
                holds.add("PART")
        people[k]=dict(row,kind=kind,slots=slots,grade=grade,current=current,
                       maximum=maximum,holds=sorted(holds))
    for part in plan["parts"].values():
        people[part["host"]]["holds"].append("SPLIT_RECEIVER")
    return people


def inputs():
    dt,_,plans,base,dq,dp,load,reports,prepared=earlier()
    require(canonical(dt)==canonical(archive("DT",_DT)[0]),"DU_PRIOR")
    single=strength_sources()["pair"]
    slots=archive("DS",_DS)[3]
    (_,mark)=archive("DR",_DR)[1]["special"]
    matched=re.fullmatch("XH([0-9]+)G",mark)
    w=load["weights"]
    require(matched and int(matched[1])==w["chart"][1],"DU_SPECIAL")
    proof=digest([sources(),single,_DT,_DS,_DR])
    data,assessed={},{}
    for key,plan in plans.items():
        roster=_army(plan,dq,dp,load,single,reports[key],slots,"super",base)
        v=dict(weights=w,singles=single,units=roster,proof=proof)
        data[key]=v
        assessed[key]=m.assess(v,expected=digest(v))
        require(assessed[key]["pieces"].keys()==plan["groups"].keys()
                and set(plan["pending"])<=assessed[key]["pending"].keys(),"DU_ROOTS")
    return assessed,data,plans,base,dq,dp,load,reports,prepared,dt


def _truth(k,units):
    r=units[k]
    if r["kind"]=="company":
        return [False]
    if r["kind"]=="hq":
        if not r["slots"] or 0 in r["slots"]:
            return [False,True]
        division=r["level"]=="division"
        rank="brigade" if division else "battalion"
        live=set()
        for t,u in units.items():
            while u["kind"]!="hq" and t is not None:
                live.add(t)
                t=units[t]["attached"]
        kids=sorted(t for t in live if units[t]["attached"]==k and units[t]["level"]==rank)
        values=set()
        for choice in product(*(_truth(child,units) for child in kids)):
            present=choice.count(False)
            for n in r["slots"]:
                if division:
                    values.add(present<=n//2)
                elif n==2 and present==1 and len(kids)>=2:
                    values.add(False)
                    if len(kids)>2:
                        values.add(True)
                else:
                    values.add(present<(n*2+2)//3)
        return sorted(values)
    n=r["current"]
    if n is None:
        if r["maximum"] is None:
            return [False,True]
        n=[1,r["maximum"]]
    nums=range(n[0],n[1]+1) if type(n) is list else [n]
    if r["kind"]=="single":
        return [False] if min(nums)==r["maximum"] else [False,True]
    by=4 if r["kind"]=="gun" else 2
    return sorted({x<=(r["maximum"]-1)//by for x in nums})


def run():
    assessed,data,plans,base,dq,*_=inputs()
    summaries={}
    trials=[]
    for name,r in assessed.items():
        units=data[name]["units"]
        require(r["seal"]==digest({k:x for k,x in r.items() if k!="seal"}),"DU_RESULT")
        counts=Counter()
        for k,item in r["grades"].items():
            states=_truth(k,units)
            require(item["shell"]==(states[0] if len(states)==1 else None),"DU_TRUTH")
            counts["pending" if len(states)>1 else "shell" if states[0] else "regular"]+=1
            if k==base["base"]:
                continue
            src=dq["units"][k]
            if set(src["issues"])-{"ENGINEER"}:
                continue
            cert=digest(src)
            active=item["active"] if src["hq"] else None
            weights=sorted({counter_sizes.weight(src,expected=cert,shell=x,attached=active)
                            for x in states})
            require(weights==item["weights"],"DU_REWEIGH")
            trials.append([name,k,weights])
        points=r["pieces"]
        dist=[sum(band[i] for band in points.values()) for i in (0,-1)]
        summaries[name]=dict(counts=dict(counts),gross=dist,pieces=len(points),
                             empty=sum(not r["grades"][k]["active"] for k in points),
                             varied=sum(len(vals)>1 for vals in points.values()),
                             pending=len(r["pending"]))
        require(summaries[name]==summaries["0"+name[1]],"DU_LAYOUT")
    records=[assessed,data,trials]
    return dict(anchor=digest(records),reviewed=sum(len(i["grades"]) for i in assessed.values()),
                weights=len(trials),layouts=summaries,strict_grants=0,activated=0),records
