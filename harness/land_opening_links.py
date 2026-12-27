"""DR. Two readers, two frozen starter choices, two readings of a correction."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_counter_sizes import inputs as earlier
from land_garrison import raw
from land_mixed import _read
from land_siting import index,archive,sources
from land import opening_links as m,stacking
from land.kernel import digest,canonical,require

_DQ="4e03cb5f5428db9166ffd5a3c4743bdb8fe6368d8674a82e100f20acc4cc9341"
_BN="db7d38b94f333c841a2e55fe0d2726fa1f41340e79fcc95bd761b9a08e960fca"
_BK="5ecf86902a8781933ab09b899d50df949041642eca005cf0149da410e89be714"
_PINS={
    "first":"f3434446e3eb5d8dd075b03702d2dd8c77ec9da5116f2ab2dc6dfe2174f18a27",
    "second":"ca3b33e484e8668bd0c3c45fa97255dfdb5f855497bd4506018b50fc021ade26",
}


def _where(loc):
    book,p,t,i=loc
    tag={"charts-axis":"A","charts-cw":"C","errata-1979-09":"E"}[book]
    return f"{tag}{p}.{t}.{i}"


def _nominal(by,rows):
    tables,links=set(),{}
    for line in rows.splitlines():
        table,*groups=line.split()
        require(table not in tables,"DR_TABLE")
        tables.add(table)
        for group in groups:
            h,lower=group.split("=")
            parent=by[table+"."+h]
            for run in lower.split(","):
                nums=list(map(int,run.split("-")))
                require(len(nums)<=2 and 0<nums[0]<=nums[-1],"DR_RANGE")
                for n in range(nums[0],nums[-1]+1):
                    k=by[f"{table}.{n}"]
                    require(k not in links,"DR_REPEAT")
                    links[k]=parent
    require({ref.rsplit(".",1)[0] for ref in by}==tables and len(tables)==32,"DR_TABLES")
    return links


def _readings(source,base):
    by={_where(p["source"]["locator"]):k for k,p in source.items()}
    require(len(by)==len(source)==285 and base["base"] not in source,"DR_SIZE")
    facts,links={},{}
    for name,pin in _PINS.items():
        reader=_read("p2-dr/"+name,pin)
        require(reader["reader"]==name,"DR_ID")
        data=reader["values"]
        links[name]=_nominal(by,data.pop("group"))
        facts[name]=data
    a,b=links.values()
    book=facts["first"]
    require(book==facts["second"] and a==b and len(a)==180
            and len(set(a.values()))==51,"DR_COMPARE")
    special=index("faces")[base["physical"]]
    require(special["subject"]==base["base"] and special["status"]=="SPECIAL_SINGLE"
            and not special["primary"] and special["position"]==book["special"][0],"DR_SPECIAL")
    host=base["base"]
    require({by[r] for r in book["held"]}==set(base["assigned"])
            and {by[r] for r in book["external"]}=={k for k,v in base["units"].items()
                                                   if v["attached"]==host},"DR_SPECIAL_ROWS")
    direct={by[r]:[host,None] for r in book["external"]}
    oa,events=index("oa"),index("events")
    section=book["split"].rsplit(".",1)[0]
    for child,target in book["attach"]:
        k=by[f"{section}.{child}"]
        dst=by[target+".1"]
        alias,=source[k]["source"]["aliases"]
        entry=oa[alias]
        require(entry["subject"]==k and entry["role"]=="ALIAS"
                and entry["alias"]==oa[source[k]["source"]["oa"]]["key"]
                and sum(x["kind"]=="attach" and x["subject"]==k and x["at"]==[1,1]
                        for x in events.values())==1
                and _where(entry["locator"]).rsplit(".",1)[0]==target
                and k not in direct and k in a,"DR_ALIASES")
        if entry["roster"] is not None:
            require(entry["roster"]["original"]==source[k]["source"]["oa"]
                    and entry["roster"]["face"]==source[k]["source"]["physical"],"DR_INSERT")
        direct[k]=[dst,alias]
    require(len(direct)==8,"DR_CROSS")
    return by,book,links,direct


def _build(active,corrected,src,dq,base,proof,reading):
    by,book,links,direct=reading
    people={}
    candidates={by[x] for x in book["exceptions"]}|set(base["assigned"])
    host=base["base"]
    for key,u in active.items():
        d=dq["units"][key]
        s=src[key]["source"]
        require(s["physical"]==u["physical"]==d["face"] and s["side"]==u["side"],"DR_MISMATCH")
        holds=set(d["issues"])
        if key in candidates:
            holds.add("SUPERIOR")
        if u["training"]:
            holds.add("TRAINING")
        part=None
        if u["reserve"] is not None:
            destination,=[k for k,x in active.items() if x["main"]==u["reserve"]["at"]
                          and dq["units"][k]["level"]=="division" and x["side"]==u["side"]]
            require(key==by[book["split"]],"DR_SPLIT")
            part=dict(u["reserve"],host=destination)
        people[key]=dict(physical=d["face"],at=u["main"],side=s["side"],part=part,
                         level=d["level"],hq=d["hq"],origin=s["oa"],holds=sorted(holds),
                         aliases=s["aliases"])
    people[host]=dict(physical=base["physical"],at=base["site"],side="CW",part=None,
                      level="brigade",hq=True,origin=base["base"],holds=["H03"],aliases=[])
    for k,g in base["units"].items():
        u=people[k]
        require(u["at"]==g["site"] and u["level"]==g["level"] and u["physical"]==g["physical"]
                and not any(k in groups for groups in links.values()),"DR_BN")
    rows={name:{k:[u["origin"],host if corrected and k in base["assigned"] else link.get(k)]
                for k,u in people.items()} for name,link in links.items()}
    return dict(people=people,readers=list(_PINS.values()),direct=direct,detached=[],
                proof=proof,**rows)


def inputs():
    v,dq,dp=earlier()
    base=raw()
    require(canonical(dq)==canonical(archive("DQ",_DQ)[0]) and
            canonical(base)==canonical(archive("BN",_BN)[0]),"DR_PRIOR")
    src=v["loadout"]["roster"]["report"]["units"]
    reading=_readings(src,base)
    proof=digest([sources(),_DQ,_BN,_BK])
    plans={}
    for i,layout in enumerate(archive("BK",_BK)):
        for corrected in (False,True):
            key=str(i)+("B" if corrected else "A")
            case=_build(layout["proposed"],corrected,src,dq,base,proof,reading)
            plans[key]=m.project(case,expected=digest(case))
    return plans,base,dq,dp,v,reading[1]


def run():
    plans,base,*_,book=inputs()
    host=base["base"]
    rows={}
    require(len(plans)==4,"DR_SCENARIOS")
    for name,r in plans.items():
        units=r["units"]
        projection={k:dict(at=u["at"],size=u["level"],kind="hq" if u["hq"] else "other",
                           side=u["side"],parent=u["attached"] or "",stack=0,motor=False,
                           combat=not u["hq"],on_route=False) for k,u in units.items()}
        roots=sorted(k for at in {u["at"] for u in units.values()} for k in stacking.roots(projection,at))
        require(roots==sorted(r["groups"]) and len(r["excluded"])==len(r["parts"])==1
                and len(units)==285 and sorted(k for group in r["groups"].values() for k in group)
                ==sorted(units) and not r["uncertain"],"DR_TREE")
        if name.endswith("B"):
            before=plans[name[0]+"A"]
            require(set(r["groups"][host])-set(before["groups"][host])==set(base["assigned"])
                    and set(before["groups"])-set(roots)==set(base["assigned"])
                    and set(roots)<=set(before["groups"]),"DR_VARIANT")
        rows[name]=dict(**r["counts"],pieces=len(roots),pending=len(r["pending"]),
                        special=len(r["groups"][host])-1,
                        sites=len({u["at"] for u in units.values()}))
    records=[plans,book,rows]
    return dict(anchor=digest(records),roster=285,supplement=1,excluded=1,
                split=1,ordinary=180,aliases=5,variants=rows,activated=0,strict_grants=0),records
