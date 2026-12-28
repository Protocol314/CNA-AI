"""EM. Resolve the common per-leg tariff without choosing between conflicting surfaces."""
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_sheet_distance import _CI,inputs
from land_siting import archive
from land_terrain import _tables,_reference
from land import seam_options as m
from land.kernel import SIDES,canonical,digest,require

_EL="f29d5a4274b5c548f00e4028cd01ac5538da7a8823f3f5631a316bbdec130f9b"
_PINS={
    "peer":"134aee6af6704a4ecf084e0d324c0d6487e8b102ac5ca2b6c03eb6e0220d9424",
    "primary":"f21e6c4a00cefdf56b8531ec3fa14b171fb4b0764250f46fa2c9ced82484517d",
}


def _plans():
    grid,_,proof=inputs()
    prior=archive("CI",_CI)
    rows=archive("EL",_EL)[1]
    held={r["key"]:r["route"] for r in prior if r["route"]["scope"]=="HOLD"}
    scans=[_read("p2-em/"+k,h) for k,h in _PINS.items()]
    a,b=[r["values"] for r in scans]
    require([r["reader"] for r in scans]==list(_PINS) and
            held.keys()==a.keys()==b.keys()=={k for k,t in rows.items() if t=="HOLD"},"EM_COHORT")
    for k,r in sorted(held.items()):
        yield dict(prior=r,grid=grid["grid"],key=k,first=a[k],second=b[k],
                   readers=list(_PINS.values()),proof=digest([proof,_EL,_PINS]))


def _surfaces(v):
    n=len(v["first"]["land"])
    separate=[(0,),(1,)] if n==2 else [(0,),(1,2),(3,)]
    groups=[sorted(set("".join(v[k]["land"][i] for k in ("first","second") for i in ids)))
            for ids in separate]
    return groups


def _trial(v,row,spec,chart,side,motor,back,ways):
    outcome=m.compare(v,expected=digest(v),rules=spec,side=side,motor=motor,reverse=back,
                      ways=list(ways),slots=True,limit=100)
    tracks=set()
    prices=set()
    wear=set()
    accepted=0
    decode=dict(C="clear",G="gravel",R="rough",V="vegetation")
    for loc,t in zip(product(*_surfaces(v)),outcome["trials"],strict=True):
        targets=loc[-2::-1] if back else loc[1:]
        bill=[]
        cp=t["checkpoint"]
        events=cp["record"]["events"]
        require(len(events)==len(targets) and not cp["record"]["cursor"],"EM_STEPS")
        for target,way,ev in zip(targets,ways,events,strict=True):
            fees=_reference(chart,spec,motor,decode[target],"",way)
            require(ev["actor"]==side and ev["args"]==[way] and ev["action"]=="CROSS"
                    and not ev["draws"],"EM_LEG")
            bill.append(list(map(str,fees)))
        require(bill==t["charges"] and [t["spent"],t["wear"]]==[
                str(sum(Fraction(x[i]) for x in bill)) for i in range(2)],"EM_TOTAL")
        prices.add(tuple(x[0] for x in bill))
        wear.add(tuple(x[1] for x in bill))
        tracks.add(canonical(bill))
        accepted+=len(bill)
    require(outcome["same_cp"]==(len(prices)==1) and outcome["same_bp"]==(len(wear)==1)
            and outcome["common"]==(bill if len(tracks)==1 else None)
            and not outcome["access"] and outcome["review"]==row["seal"],"EM_UNANIMITY")
    return outcome,accepted


def run():
    raw,chart=_tables()
    spec={k:raw[k] for k in ("terrain","crossing","salt_allowed","desert_excluded",
                              "road","track_factor","dev_d10")}
    counts=Counter()
    records=[]
    for v in _plans():
        row=m.inspect(v,expected=digest(v))
        require(row["options"]==_surfaces(v) and not row["access"],"EM_GRID")
        counts[row["result"]]+=1
        trials=[]
        if row["result"]=="COMPARE":
            for side,motor,back in product(SIDES,(False,True),(False,True)):
                links=row["leg"][::-1] if back else row["leg"]
                for ways in product(*(("",q) if q else ("",) for q in links)):
                    result,steps=_trial(v,row,spec,chart,side,motor,back,ways)
                    label="both" if result["common"] else "cp_only" if result["same_cp"] else (
                        "bp_only" if result["same_bp"] else "neither")
                    trials.append(result)
                    counts[label]+=1
                    counts["orders"]+=steps
                    counts["samples"]+=len(result["trials"])
        else:
            require(row["result"]=="WATER" and "HOLD" in row["leg"] and not row["samples"],
                    "EM_BARRIER")
        records.append([v,row,trials])
    require(len(records)==4 and counts["COMPARE"]==3 and counts["WATER"]==1,"EM_CENSUS")
    return dict(anchor=digest(records),rows=len(records),results=dict(counts),
                permissions=0,strict_grants=0),records
