"""EP. Assemble the four opening layouts with paired transport and ground supply orders."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_siting import archive
from land_sheet_distance import _cube,_count
from land import opening_manifest as m
from land.kernel import SIDES,canonical,digest,require


_SEALS={
    "DX":"2df19c89aca0af10eba3043a59eedf9af98750770885eb40b419b8c17e50401f",
    "DY":"1579c7c090f4e12ac78284c958f389fc7ed49248d1ffc1291e25dde4d01df9c5",
    "EG":"c07adb8082c04ffb96e047803179d2391c0e2a82daa0b4b732d79db93e68109d",
    "EI":"03d23e4a86ed65961be82d71a8ecd46828545493817c9ec836aafd89e897eda9",
    "EJ":"a42beaf64c65cd0e8bc599f2d3afd03681236b254ee8184aa7fc3da7089e3236",
    "EO":"eb73668ddaa2daaf51c7a247d10b7c68e97670f675d2fa35ab3c3f458f27fbf5",
}


def _inventory(evidence):
    dx=evidence["DX"][0]
    transports={(label,j):(cp,r) for label,j,cp,r in evidence["EI"][1]}
    recon={(label,j):(cp,r) for label,j,cp,r in evidence["EJ"]}
    stores={(label,j):(cp,r) for label,j,cp,r in evidence["EO"]}
    calendar=evidence["EG"][1:]
    require(set(transports)==set(stores)=={(k,i) for k in dx for i in (0,1)}
            and len(calendar)==len(transports)==8 and len(recon)==48,"EP_INPUTS")
    for i,(label,j) in enumerate(sorted(transports)):
        armid=0 if j==0 else (1,3,7,11)[i//2]
        trials=(transports[label,j],recon[label,armid],stores[label,j])
        schedule,swap,policy,history=calendar[i]
        keys=["trucks","armor","depots","history"]
        streams=dict(zip(keys,[*(cp for cp,out in trials),history],strict=True))
        line=evidence["DY"][0][label][j]
        row=dx[label]
        tags=[label,j,armid,schedule,swap,policy]
        data=dict(proof=digest([_SEALS,tags]),stop=row["stop"]["seal"],
                  pins={k:digest(x) for k,x in streams.items()},**streams)
        yield tags,data,row,(*trials,line)


def _verify(v,raw,parts,r):
    (cp,trans),(_,armor),(_,dumps),(first,line)=parts
    require(canonical(json.loads(cp["start"]["source"])["prior"])==canonical(first)
            and r["parents"]==dict(trucks=trans["seal"],first=line["seal"],armor=armor["seal"],
                                    depots=dumps["seal"],history=v["history"]["seal"]),"EP_CHAIN")
    require(r["stop"]==raw["stop"]["seal"] and r["trucks"]==trans["by"]
            and r["depots"]==dumps["by"] and r["depot_status"]=="CONFLICT"
            and r["reserve"]==armor["reserve"] and r["broken"]==armor["broken"]
            and "CAPACITY" in r["holds"] and not r["activated"],"EP_JOINED")
    source=raw["army"]["units"]
    current={k for k,rows in v["history"]["spans"].items()
             if all(state[0]=="PRESENT" for state in rows[0][2:])}
    require(current==source.keys()==r["units"].keys() and len(current)==285,"EP_PRESENT")
    for k,t in r["units"].items():
        x=source[k]
        control=k
        while source[control]["attached"] is not None:
            control=source[control]["attached"]
        require(x==t["unit"] and t["controller"]==control
                and t["received"]==line["recipients"].get(k,[0]*3)
                and t["controlled"]==line["controllers"].get(k,[0]*3)
                and t["extra"]==armor["attached"].get(k)
                and x["physical"] in v["history"]["faces"][k],"EP_ROOTS")
    for side in SIDES:
        team=[x for x in r["units"].values() if x["unit"]["side"]==side]
        observed=[sum(row["received"][i] for row in team)
                  +sum(rec["air"][i]+rec["general"][i]
                       for rec in trans["by"][side]["positions"].values()) for i in range(3)]
        require(observed==trans["by"][side]["combined"],"EP_TOTAL")
    deployment=json.loads(v["depots"]["start"]["source"])
    prior=deployment["prior"]
    point=lambda k:_cube(k,prior["grid"]["pitch"])
    sites=set(trans["by"]["CW"]["positions"])|set(armor["broken"])
    moving={ev["args"][1] for ev in v["depots"]["record"]["events"]
            if ev["actor"]=="AX" and ev["action"]=="locate"}
    affected=sorted(k for k in moving if any(_count(point(k),point(other))<=prior["radius"]
                                           for other in sites))
    require(r["sensitivity"]["selected"]==sorted(moving) and r["sensitivity"]["near"]==affected,
            "EP_RANGE")
    return sum(len(x["record"]["events"]) for x,_ in parts)


def run():
    evidence={k:archive(k,h) for k,h in _SEALS.items()}
    records=[]
    reasons=Counter()
    coverage=Counter()
    orders=held=total=0
    for tags,v,raw,parts in _inventory(evidence):
        r=m.combine(v,expected=digest(v))
        orders+=_verify(v,raw,parts,r)
        reasons.update(r["holds"])
        held+=sum(bool(p["unit"]["holds"]) for p in r["units"].values())
        total+=len(r["units"])
        coverage.update(z for p in r["units"].values() for z in p["unit"]["holds"])
        records.append([tags,v["pins"],r])
    require(len(records)==len({p[-1]["parents"]["history"] for p in records})==8
            and len({p[-1]["stop"] for p in records})==4,"EP_RANGE_COVER")
    return dict(anchor=digest(records),layouts=4,cases=len(records),orders=orders,entries=total,
                pending=held,flags=dict(coverage),holds=dict(reasons),
                activated=0,strict_grants=0),records
