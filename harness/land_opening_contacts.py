"""EZ. Rebuild the initial and subsequent contact pairs on private printed maps."""
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import LOCAL,_raw
from land_mixed import _read
from land_opening_march import inputs as routes
from land_sheet_distance import _cube,_count
from land_short_column import inputs as starts
from land_siting import archive
from land_terrain import _tables
from land import opening_contacts as m
from land.kernel import canonical,digest,require


_EW="c546a235ed56cce53e34a4681f77237b74ba1ab0a304529824a21200b6462a06"
_LINKS="19e3e4fc529a4427380864a4a2106e11f4c7c07cfe370e4d773e8d3776d89bb9"
_PINS={
    "first": "3f852f03c6a3d1e20ad088d3a8838b1c2eba5dd92aeabaeeddfefae274044fac",
    "second": "1cd00f387e61fd9c056dc181af2b2fcd3eb3f0245166d82db44d7e76492402e9"
}


def inputs():
    a,b=[_read("p2-ez/"+k,h) for k,h in _PINS.items()]
    require(a["reader"]=="first" and b["reader"]=="second","EZ_READERS")
    a,b=a["values"],b["values"]
    r,_=_tables()
    require(a["over"]==b["min"]-1==r["zoc_stack"] and a["raw"]==b["threshold"]==r["zoc_strength"]
            and a["incap"]==b["cut"]==r["collapse"] and a["acting"] and b["who"]=="PHASING"
            and not a["stationary"] and b["trigger"]=="ENTRY","EZ_RULES")
    require(a["roads"]==[["C"+x,"C"+y,"track" if road else ""] for y,x,road in b["edges"]],
            "EZ_GEOGRAPHY")
    lines=_raw(LOCAL/"p2-a/review-001/links-001.jsonl",_LINKS)
    e,=(x for x in map(json.loads,lines.splitlines()) if x["id"]=="SEP-022-1")
    require(e["index_case"]=="10.3" and e["status"]=="SUPPORTED" and e["strict"]=="UNRESOLVED"
            and not e["applied_private"] and e["base"]=="land-rules:18"
            and e["source"]=="errata-1979-09:1","EZ_ERRATA")
    return [[x,y] for x,y,_ in a["roads"]],b["min"],r


def _check(t,front,pairs,minimum,rules):
    q=t["source"]["source"]
    units=q["army"]["units"]
    require(canonical(t["area"]["rules"])==canonical(rules) and front["pairs"]==pairs
            and not front["pending"] and sorted(front["excluded"])==sorted(
            pairs+[list(reversed(edge)) for edge in pairs]),"EZ_ORIENTED")
    require(set(front["fringe"])=={k for edge in pairs for k in edge},"EZ_NEIGHBORS")
    for site,data in front["fringe"].items():
        k,=[k for k,u in units.items() if u["at"]==site]
        row=units[k]
        printed=q["marks"]["units"][k]
        require(data["roots"]==data["members"]==[k] and data["side"]==row["side"]
                and not row["holds"] and not row["attached"] and not printed["issues"]
                and data["upper"]==printed["stack"]<minimum,"EZ_COUNTER")


def _oracle(ticket,expected):
    grid=ticket["grid"]
    units=ticket["source"]["source"]["army"]["units"]
    axis={u["at"] for u in units.values() if u["side"]=="AX" and not u["at"].startswith("BOX/")}
    cw={k:u["at"] for k,u in units.items() if u["side"]=="CW"}
    points={k:_cube(k,grid["pitch"]) for k in axis}
    @lru_cache(maxsize=512)
    def neighbors(at):
        here=_cube(at,grid["pitch"])
        return [k for k,x in points.items() if _count(here,x)==1]
    def check():
        actual=sorted([x,k] for k in cw.values() for x in neighbors(k))
        require(actual==expected,"EZ_INDEPENDENT")
    check()
    return cw,check


def run():
    pairs,minimum,rules=inputs()
    begins=[]
    for tags,mode,t in routes():
        if mode!="WALK":
            continue
        snap=m.snapshot(t)
        report=m.opening(snap,expected=digest(snap))
        _check(t,report["opening"],pairs,minimum,rules)
        _oracle(t,pairs)
        begins.append([tags,report])
    old=archive("EW",_EW)
    records=[]
    counts=Counter()
    for (tags,mode,v),(label,policy,cp,result) in zip(starts(),old,strict=True):
        t=v["ticket"]
        require((tags,mode)==(label,policy) and result["proof"]==digest(cp),"EZ_ARCHIVE")
        front=m.audit(v,cp,expected=digest(cp))
        _check(t,front["opening"],pairs,minimum,rules)
        require(front["unchanged"] and front["opening"]==next(
                item["opening"] for ids,item in begins if ids==tags),"EZ_STABLE")
        cw,verify=_oracle(t,pairs)
        seen=[([1,1],"START")]
        for row in result["periods"]:
            if row["arrivals"]:
                for k in row["arrivals"]:
                    require(k not in cw,"EZ_ONCE")
                    cw[k]=result["positions"][k]
                verify()
                seen.append((row["date"],"ARRIVE"))
            for movement in row["steps"]:
                require(cw[t["member"]]==movement["origin"],"EZ_STEP")
                cw[t["member"]]=movement["at"]
                verify()
                seen.append((row["date"],"STEP"))
            verify()
            seen.append((row["date"],"CLOSE"))
        require(all(result["positions"][k]==at for k,at in cw.items()),"EZ_POSITION")
        for item,(date,event) in zip(front["records"],seen,strict=True):
            require(item["date"]==date and item["event"]==event and item["count"]==len(pairs)
                    and item["pending"]==0,"EZ_TIMING")
            counts[event]+=1
        records.append([tags,mode,front])
    require(len(records)==len(begins)==8 and len(pairs)==3 and counts["STEP"]==468,"EZ_SAMPLE")
    rows=[begins]+records
    return dict(anchor=digest(rows),openings=len(begins),trials=len(records),pairs=len(pairs),
                oriented=2*len(pairs),positions=sum(counts.values()),observed=dict(counts),
                changed=0,projected=0,strict_grants=0,activated=0),rows
