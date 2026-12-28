"""EH. Reconcile assigned exceptions and attached battalions at the two HQ boundaries."""
from collections import Counter
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_garrison import raw
from land_mixed import _read
from land_siting import archive
from land import opening_stacks,special_post as m
from land.kernel import canonical,digest,require


_SEALS={
    "BN":"db7d38b94f333c841a2e55fe0d2726fa1f41340e79fcc95bd761b9a08e960fca",
    "CL":"9adb8ddb835548c2d178f440872519f9760a8856631670e6f122dc48f3cabb80",
    "DW":"341499cd74b16223f8edb0ba7c4e5a8694ef2449df2c6c6643cbdd00fd8e6229",
    "DX":"2df19c89aca0af10eba3043a59eedf9af98750770885eb40b419b8c17e50401f",
    "EF":"c908b3f2182e795aa931451be6533efd05a4b06c2e42751bd94476bba02f232f",
    "EG":"c07adb8082c04ffb96e047803179d2391c0e2a82daa0b4b732d79db93e68109d",
}

_READERS={
    "first":"942a399bc9981a3ba79f4e24bbb35b99a223281787b9b256df54c57776a54102",
    "second":"87b643a44d0dd171955078848223b8d0e4a69cb7e4a12ef9889edd825c2f42fe",
}


def inputs():
    evidence={k:archive(k,h) for k,h in _SEALS.items()}
    p=evidence["BN"][0]
    a,b=[_read("p2-eh/"+k,h) for k,h in _READERS.items()]
    r=a["values"]
    require(a["reader"]=="first" and b["reader"]=="second" and canonical(r)==canonical(b["values"])
            and p==raw() and r["chart"]==p["chart"] and r["base"]==[1,1]
            and r["shift"]==p["shift"] and r["retire"]==p["dissolve"]
            and r["assigned"]==len(p["assigned"]) and r["maximum"]==p["chart"][0][1]
            and r["attached"]==sum(u["attached"]==p["base"] for u in p["units"].values())
            and r["after_assignment"] is None and all(r[k] is True for k in
            ("extra","initial_post","on_assault","ends_post","detach_all")),"EH_READERS")
    return evidence,p,r


def _reference(p,layout,plan,outputs):
    at,base=p["site"],p["base"]
    units=layout["army"]["units"]
    stop=plan["stop"]
    first=stop["sites"][at]
    air=layout["ground"]
    require(opening_stacks.review(layout,expected=digest(layout))==stop
            and len(first["limits"])==1 and air["first"][at]==air["second"][at]
            and air["first"][at][2]=="AIRFIELD","EH_DX")
    ids=set(first["pieces"])
    outside={k for k in ids if layout["services"][k]["pure"]}
    require(len(outside)<=air["scale"]["airfield"] and not outside&p["units"].keys(),"EH_AIR")
    result={}
    for mode,row in outputs.items():
        current=ids.copy()
        if mode=="RETIRED":
            current.remove(base)
            current.update(p["units"])
        charge=current-outside
        if mode=="GARRISON":
            charge.remove(base)
        options=sorted(charge)
        costs=set()
        for levels in product(*(plan["grade"]["grades"][k]["weights"] for k in options)):
            companies=sum(n==0 and units[k]["level"]!="brigade"
                          for k,n in zip(options,levels,strict=True))
            costs.add((sum(levels),companies))
        limit,=first["limits"]
        checks={a<=limit and b<=layout["company_max"] for a,b in costs}
        status="FIT" if checks=={True} else "OVER" if checks=={False} else "DEPENDENT"
        require(row["outcomes"]==[list(c) for c in sorted(costs)] and
                row["status"]==status and row["pieces"]==sorted(current),"EH_LOAD")
        result[mode]=status
    pooled=outputs["GARRISON"]["outcomes"]+outputs["MOBILE"]["outcomes"]
    require({tuple(c) for c in pooled}=={tuple(c) for c in first["outcomes"]},"EH_OLD_CASES")
    return result


def _compare(evidence,p,v,plan):
    base=p["base"]
    ids=sorted([base,*p["units"]])
    calendar=m.Calendar(v,expected=digest(v))
    report=calendar.result()
    verdict=_reference(p,v["layout"],plan,report["stops"])
    attached=sorted(k for k,u in plan["army"]["units"].items() if u["attached"]==base)
    exit_record=report["exit"]
    require(not report["activated"] and not exit_record["independent"]
            and exit_record["held"]==p["assigned"] and exit_record["detached"]==attached
            and len(exit_record["events"])==len(attached)+len(p["assigned"]),"EH_EXIT")
    removed=0
    stream=[]
    for at,prior in evidence["BN"][1]:
        row=calendar.organization(at)
        now=at[:2]
        retired=at>=p["dissolve"]+[1]
        require(row["mode"]==prior["mode"] and row["limits"]==prior["capacity"]
                and row["voluntary"]==prior["voluntary"] and row["assigned"]==prior["assigned"]
                and row["held"]==prior["held"] and row["attached"]==([] if retired else attached)
                and row["detached"]==(attached if at==p["dissolve"]+[1] else [])
                and row["at_post"]==([base,*attached] if now<p["shift"] else []),"EH_SPLICE")
        require((row["stop"] is None)==(at>p["dissolve"]+[1]),"EH_LOCATION")
        if at[2]:
            status={}
            for key in ids:
                result=calendar.service(key,now)
                if key==base and retired:
                    require(result==dict(current=None,custody=None,faces=[],state="DISBANDED"),
                            "EH_RETIRED")
                    removed+=1
                else:
                    t=3*now[0]+now[1]-4
                    entry=next(x for x in reversed(v["history"]["spans"][key]) if x[0]<=t)
                    a,b=entry[2:]
                    state,owner=a if a==b else ["UNRESOLVED",None]
                    require(result["state"]==state and result["current"]==key
                            and result["custody"]==owner,"EH_CONTINUITY")
                status[key]=result
            stream.append(status)
    require(len(stream)==333,"EH_DURATION")
    for key,leave,back in evidence["CL"][0]["links"]["service"]:
        times=[t for t,r in enumerate(stream) if r[key]["custody"]==leave]
        require(times and times[0]>=len(stream)-removed and
                stream[times[-1]+1][key]["state"]=="PRESENT" and
                any(t[key]["state"]=="AWAY" for t in stream[times[-1]+2:]),"EH_LATER")
    return report,verdict,removed,digest(stream)


def run():
    evidence,p,r=inputs()
    layouts=evidence["DW"][1]
    records=[]
    outcomes=Counter()
    cuts=set()
    digest_by_case={}
    for label,plan in sorted(evidence["DX"][0].items()):
        layout=layouts[label]|dict(army=plan["army"])
        for trial,swap,policy,book in evidence["EG"][1:]:
            v=dict(layout=layout,post=p,proof=digest([_SEALS,_READERS]),maximum=r["maximum"],
                   history=book,pin=book["seal"],origin=evidence["EF"][1][policy],assaults={})
            result,verdict,removed,sequence=_compare(evidence,p,v,plan)
            cuts.add(removed)
            outcomes.update(mode+"_"+status for mode,status in verdict.items())
            require(digest_by_case.setdefault(trial,sequence)==sequence,"EH_AGREE")
            records.append([label,trial,swap,policy,result,sequence])
    require(len(cuts)==1 and len(records)==32,"EH_CASES")
    count=len(records)
    return dict(anchor=digest(records),layouts=len(layouts),cases=count,readings=len(_READERS),
                organization=count*len(evidence["BN"][1]),service=count*333*(1+len(p["units"])),
                removed_per_case=cuts.pop(),stops=dict(outcomes),activated=0,strict_grants=0),records
