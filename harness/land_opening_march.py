"""ET. Reconcile first-leg choices and OS debits with both independent road readings."""
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_opening_lift import inputs as duties
from land_opening_roads import inputs as roads,_oracle
from land_opening_ready import _PINS
from land_opening_manifest import _SEALS
from land_sheet_distance import inputs as geometry,_cube,_count
from land_siting import archive
from land import engine,opening_march as m
from land.kernel import digest,require


_ER="3ea85e5c7858527bf11316679d7cd5f89a16c6f40167faa3b17efc549c75b1bf"
_ES="13f17354aa088f6c4968d512d1843b38563e832d0bdd3aacb9b96937e3eedbb2"


def inputs():
    area=archive("ES",_ES)[1]
    starts=archive("DX",_PINS["DX"])[0]
    duties_start=archive("DY",_SEALS["DY"])[0]
    grid=geometry()[0]["grid"]
    options=list(duties())
    for j,(tags,mode,cp,r) in enumerate(archive("ER",_ER)):
        slot,v=options[j//2]
        require(slot==tags and mode==("WALK","LIFT")[j%2] and digest(cp)==r["proof"],"ET_ER")
        base=v["source"]["base"]["units"]
        cells=area["board"]["cells"]
        k,=[k for k,o in r["orders"].items() if o["alone"] and o["at"] in cells]
        by=base[k]
        require(not by["unit"]["assigned"] and r["orders"][k]["mode"]=="WALK" and
                bool(any(by["controlled"]))==(tags[1]==1),"ET_SITUATION")
        raw=duties_start[tags[0]][tags[1]][0]["start"]["source"]
        stacks=json.loads(raw)["start"]
        yield tags,mode,dict(source=v,stacks=stacks,stop=starts[tags[0]]["stop"],area=area,member=k,
                             lift=cp,grid=grid)


def _assess(v,p):
    pitch=v["grid"]["pitch"]
    units=v["source"]["source"]["base"]["units"]
    enemy=[_cube(z["unit"]["at"],pitch) for z in units.values()
           if z["unit"]["side"]!=p["side"] and not z["unit"]["at"].startswith("BOX/")]
    for at,room in p["free"].items():
        dest=_cube(at,pitch)
        ground=p["area"]["board"]["cells"][at]
        used=sum(max(t["grade"]["weights"]) for k,t in units.items()
                 if t["unit"]["at"]==at and k==t["controller"] and k!=p["member"])
        require(min(_count(dest,b) for b in enemy)>p["area"]["rules"]["repeat_radius"]
                and room==ground["limit"]-used and room>=p["size"],"ET_OCCUPANCY")


def _walk(plan,sky,steps,quotes):
    h=engine.Engine(m.name,m.opening(plan,sky,expected=plan["seal"]),0)
    at=plan["origin"]
    cp=Fraction(0)
    cap=Fraction(plan["cap"])
    cpa=plan["cpa"]
    blocked=None
    for dest,way in steps:
        price=quotes[at,dest,way]
        total=cp+price
        if total>cap or total>cpa and total.denominator!=1:
            before=h.checkpoint()
            try:
                h.submit("over",h.version,"CW","STEP",[dest,way])
            except ValueError as exc:
                require(str(exc)=="ILLEGAL_ORDER" and h.checkpoint()==before,"ET_ATOMIC")
            else:
                raise ValueError("ET_OVER")
            blocked="CAP" if total>cap else "ROUNDING"
            break
        h.submit("et"+str(h.version),h.version,"CW","STEP",[dest,way])
        at,cp=dest,total
        current=h.observe("CW")
        require(current["at"]==at and current["spent"]==str(cp)
                and current["cohesion"]==-max(0,cp-cpa),"ET_CHARGE")
    h.submit("stop",h.version,"CW","STOP",[])
    checkpoint=h.checkpoint()
    r=m.release(checkpoint,expected=digest(checkpoint))
    require(not r["activated"] and r["at"]==at and r["spent"]==str(cp)
            and r["cohesion"]==-max(0,cp-cpa) and checkpoint["record"]["cursor"]==0
            and not h.candidates("CW"),"ET_END")
    return checkpoint,r,blocked


def run():
    starts=[]
    records=[]
    counts=Counter()
    for tags,mode,v in inputs():
        try:
            p=m.bind(v,expected=digest(v))
        except ValueError as exc:
            require(str(exc)=="ET_SOLO" and tags[1]==1,"ET_REFUSAL")
            records.append([tags,mode,digest(v),str(exc)])
            counts["HELD"]+=1
            continue
        _assess(v,p)
        require(tags[1]==0 and not p["encumbered"],"ET_PLAN")
        starts.append([tags,mode,p])
    require(len(starts)==counts["HELD"]==8,"ET_CASES")
    records.append(starts)
    v,rows,_=roads()
    area=archive("ES",_ES)
    lookups={(r["sky"],r["start"]):r["paths"] for r in area[2:]}
    counter=0
    for sky in ("normal","hot","rain","sand"):
        distance,quotes=_oracle(v,rows,sky)
        for dest in sorted(area[1]["board"]["cells"]):
            idx=counter%len(starts)
            counter+=1
            p=starts[idx][2]
            a=p["origin"]
            path=lookups[sky,a][dest]
            require(p["area"]["seal"]==area[1]["seal"] and
                    distance[a,dest]==Fraction(path["cp"]),"ET_MINIMUM")
            cp,r,reason=_walk(p,sky,path["steps"],quotes)
            reached=r["at"]==dest
            require(reached==(reason is None) and (not reached or r["spent"]==path["cp"]),
                    "ET_PATH")
            counts["REACHED" if reached else reason]+=1
            counts["NEGATIVE"]+=r["cohesion"]<0
            counts["STEPS"]+=len(r["steps"])
            records.append([idx,sky,dest,cp,r,reason])
        # Include the reverse tariff and a rejected next step beyond the limit.
        p=starts[counter%len(starts)][2]
        a=p["origin"]
        b=next(b for x,b,w in sorted(quotes) if x==a and w=="track")
        path=[[b,"track"],[a,"track"]]*20
        cp,r,reason=_walk(p,sky,path,quotes)
        require(reason=="CAP" and r["cohesion"]<0,"ET_ROUND_TRIP")
        counts["RETURN"]+=1
        counts["RETURN_STEPS"]+=len(r["steps"])
        records.append([counter%len(starts),sky,None,cp,r,reason])
    return dict(anchor=digest(records),plans=len(starts),queries=counter,counts=dict(counts),
                activated=0,strict_grants=0),records
