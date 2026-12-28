"""DT. Private chart normalization, threshold checks and deployment review."""
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_formation_chart import inputs as earlier,tables
from land_mixed import _read
from land_siting import archive,sources
from land import extra_attachments as m
from land.kernel import canonical,digest,require

_DS="7b82d0a85ad827dc44919277328abf7f5f2c09edf8836548c812c6a39cb4cb13"
_PINS={
    "first":"33d475222fd9ef8524218234a8e389374035d198c3001e7afb56fa74e85fc3c8",
    "second":"21cc155d177f66b6b545c4bdbe6ffdc5a580a1e7a4f6426a27e77149d41f9d51",
}
_ROLES=dict(I="infantry",T="tank",R="recce",G="gun")


def _options(n,mark):
    choices=[]
    for entry in str(n).split("|"):
        brigade=int(entry.startswith("B"))
        total=0 if entry=="B" else int(entry.removeprefix("B+"))
        for branch in mark.split("|"):
            limits={}
            for t,v in re.findall(r"([ITRG])(\d+)",branch):
                limits[_ROLES[t]]=int(v)
            if "|" in mark:
                for t in re.findall("[ITRG]",mark):
                    limits.setdefault(_ROLES[t],0)
            choices.append(dict(total=total,brigades=brigade,limits=limits,
                                only="artillery" if mark=="G" else None))
    return choices


def limits():
    src=[_read("p2-dt/"+k,pin) for k,pin in _PINS.items()]
    require([r["reader"] for r in src]==list(_PINS),"DT_READER")
    first,second=[r["values"] for r in src]
    a,b,_=tables()
    rules,checks={},[]
    for nation,limits in b["limits"].items():
        for label,pair,(n,mark) in zip(first["layout"][nation],second[nation],limits,strict=True):
            name,rank,*clock=label.split("/")
            period=list(map(int,clock[0].split("-"))) if clock else [1,111]
            require(period==pair,"DT_PERIOD")
            level={"D":"division","R":"brigade","B":"battalion"}[rank]
            code=f"{nation}.{name}"
            r=rules.setdefault(code,dict(side="CW" if nation=="CW" else "AX",level=level,periods=[]))
            require(r["level"]==level,"DT_RANK")
            r["periods"].append(dict(start=pair[0],stop=pair[1],options=_options(n,mark)))
            checks.append((code,pair,n,mark))
    require(len(checks)==20 and a["extra"]==b["extra"],"DT_ROWS")
    free,ratio=a["extra"]
    return first,rules,checks,free,ratio


def inputs():
    reports,prepared,plans,base,dq,dp,load,*_=earlier()
    require(canonical([reports,prepared])==canonical(archive("DS",_DS)[:2]),"DT_PRIOR")
    first,rules,_,free,ratio=limits()
    out,initial={},{}
    book=load["loadout"]["roster"]["catalog"]["index"]
    types={"inf":"infantry","tank":"tank","mg":"heavy","reg":"artillery","gun":"artillery",
           "rec":"recce","at":"gun","cav":"recce","bike":"recce","eng":"other"}
    for name,prior in prepared.items():
        units={}
        for k,p in prior["units"].items():
            item=dp["units"].get(k)
            code=shell=None
            if p["hq"]:
                host,=p["profiles"] or ["special"]
                code=first["bind"][host]
                role="head"
            elif p["level"]=="brigade":
                role="single"
            else:
                role=types.get(p["kind"])
                profile=book[item["nation"]].get(item["code"])
                if profile and item["toe"] and item["toe"]==profile["maximum"] and not (
                        {"CODE","CODE_REVIEW","SPLIT"}&set(item["issues"])):
                    shell=False
            unit={t:p[t] for t in ("side","level","at","attached","assigned","physical")}
            units[k]=dict(unit,role=role,shell=shell,code=code)
        v=dict(at=prior["at"],ratio=ratio,free=free,units=units,rules=rules,replacements=[],historical=[],
               proof=digest([_PINS,_DS,sources(),reports[name]["proof"]]))
        initial[name]=v
        out[name]=m.audit(v,expected=digest(v))
        require(set(out[name]["reports"])==reports[name]["heads"].keys(),"DT_HOSTS")
    return out,initial,plans,base,dq,dp,load,reports,prepared


def _oracle(n,mark,free,ratio,brigade,roles,light):
    total=len(roles)*ratio+max(0,light-free)
    if isinstance(n,str):
        big,small=n.split("|")
        enough=brigade<=1 and total<=(int(big[-1]) if big[-1].isdigit() else 0)*ratio
        enough|=not brigade and total<=int(small)*ratio
    else:
        enough=not brigade and total<=n*ratio
    if mark=="G":
        return enough and all(x=="artillery" for x in roles) and light==0
    tags=Counter(roles)
    tags["gun"]+=tags["artillery"]
    tags["infantry"]+=light
    if "|" in mark:
        return enough and sum(tags[_ROLES[x]] for x in mark if x in _ROLES)<=1
    if mark=="C":
        return enough
    return enough and all(tags[_ROLES[mark[i]]]<=int(mark[i+1]) for i in range(0,len(mark),2))


def _trials():
    _,rules,checks,bonus,weight=limits()
    rows=[]
    for code,pair,n,mark in checks:
        rule=rules[code]
        free,ratio=(0,1) if rule["level"]=="battalion" else (bonus,weight)
        for turn in sorted(set(pair)):
            for group,kind,number,light in product(range(2),(*m._ROLES,"mixed"),range(8),range(6)):
                if (rule["level"]!="division" and group) or (rule["level"]=="battalion" and number):
                    continue
                roles=[kind]*number if kind!="mixed" else ["tank","infantry"]*(number//2)
                if len(roles)<number:
                    roles.append("recce")
                members=[("brigade","head")]*group+[("battalion",x) for x in roles]
                members+=[("company","infantry")]*light
                units={str(i):dict(role=x,level=y,shell=False) for i,(y,x) in enumerate(members)}
                keys=sorted(units)
                units["head"]=dict(level=rule["level"],code=code)
                fields=dict(at=[turn,1],units=units,rules=rules,ratio=ratio,free=free)
                result=m._inspect(fields,"head",keys)
                explicit=_oracle(n,mark,free,ratio,group,roles,light)
                require(result["pieces"]==explicit and (not explicit or result["equivalents"]),
                        "DT_ORACLE")
                rows.append([code,turn,group,kind,number,light,result["status"]])
    return rows


def run():
    out,initial,plans,base,*_=inputs()
    rows=_trials()
    first=limits()[0]
    notes={}
    for name,r in out.items():
        totals=Counter(v["status"] for v in r["reports"].values())
        active=[k for k,v in r["reports"].items() if v["extras"]]
        members=[x for k in active for x in r["reports"][k]["extras"]]
        require(len(members)==len(set(members))==plans[name]["counts"]["other"]
                and r["seal"]==out["0A"]["seal"],"DT_DR")
        probe=deepcopy(initial[name])
        for k in members:
            require(probe["units"][k]["level"]=="battalion","DT_ABSTRACT")
            probe["units"][k]["shell"]=False
        normal=m.audit(probe,expected=digest(probe))
        part,=plans[name]["parts"].values()
        host=part["host"]
        extra=dict(level="company",role=first["mark"],shell=False,at=part["at"],code=None,
                   physical="unmeasured",attached=host,assigned=None,side=probe["units"][host]["side"])
        require("hypothesis" not in probe["units"] and host in active,"DT_FRAGMENT")
        probe["units"]["hypothesis"]=extra
        variant=m.audit(probe,expected=digest(probe))
        probe["units"]["hypothesis"]["role"]="other"
        untyped=m.audit(probe,expected=digest(probe))
        notes[name]=dict(waived=untyped["reports"][host]["status"],active=len(active),members=len(members),totals=dict(totals),
                         full=normal["reports"][base["base"]]["status"],
                         before=normal["reports"][host]["status"],split=variant["reports"][host]["status"],
                         seals=[normal["seal"],variant["seal"],untyped["seal"]])
    records=[out,notes,rows]
    summary={k:v for k,v in notes["0A"].items() if k!="seals"}
    return dict(anchor=digest(records),rows=20,branches=len(out),opening=summary,
                trials=len(rows),results=dict(Counter(x[-1] for x in rows)),
                strict_grants=0,activated=0),records
