"""FC. Compare both possible first targets against independently read boundaries."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_corrected import certificate
from land_front_commitment import inputs as prior,terms
from land_fronts import _independent
from land_mixed import tables,_read
from land_morale import readings
from land_rulings import inputs as morale
from land_siting import archive
from land_strongpoints import _source,_GUN,_TABLES,EDGES
from land import engine,front_outcome as m
from land.kernel import canonical,digest,require


_FB="9567e3addfa9ef0af1ce6d547d2b8782bdbeb4ce48489ea95df9cff87791c10f"


def sources():
    cost,_=terms()
    r,b,proof=_source()
    close=tables()["close"]
    cert,_=certificate()
    chart,rules,_,_=morale()
    shifts={k:r["edges"][k][2] for k in ("up","down")}
    shifts[""]=r["land"]["clear"][2]
    book=dict(close=close,certificate=cert,chart=chart,rules=rules,
              cost={k:cost[k] for k in m._PRICES},shifts=shifts,proof=proof)
    other=_read("p2-e/reading-B",_TABLES)
    price=_read("p2-d/second",_GUN)["costs"]
    return book,(other,readings()[1],price,b)


def inputs(book):
    batches=archive("FB",_FB)
    serial=0
    for (tags,ticket,p),(ids,tip,runs) in zip(prior(),batches,strict=True):
        v=dict(commitment=ticket,book=book)
        ctx=m._context(v,p,digest(v))
        require(tags==ids and ticket["contact"]["record"]["tip"]==tip,"FC_ORDERS")
        for cp,receipt in runs:
            serial+=1
            if receipt["status"]=="SHORTFALL":
                try:
                    m._plan(ctx,cp)
                except ValueError as exc:
                    require(str(exc)=="FC_MISSING","FC_SHORTFALL")
                else:
                    raise ValueError("FC_ADMISSION")
                yield serial,receipt,None
                continue
            plan=m._plan(ctx,cp)
            require(canonical(plan["receipt"])==canonical(receipt),"FC_ORDER")
            yield serial,receipt,plan


def stream(cp):
    out=[]
    index=0
    for event in cp["record"]["events"]:
        for d in event["draws"]:
            n=d["faces"]
            z=sha256(("land/v1/%d/%d"%(cp["seed"],index)).encode()).digest()[0]
            keep=z//n<256//n
            require(d==dict(faces=n,index=index,raw=z,accepted=keep),"FC_DRAW")
            if keep:
                out.append(z%n+1)
            index+=1
    require(cp["record"]["cursor"]==index,"FC_CURSOR")
    return out


def _limit(other,base,shift):
    return min(other["max_morale"],max(other["min_morale"],base+shift))


def _table(data,p,at):
    other,mm,c,b=data
    t=p["commit"]
    e=t["entry"]
    a=p["receipt"]["report"]
    line=a["fronts"][at]
    count=t["units"][t["member"]]["steps"]
    shell=Fraction(line["toe"],count)<Fraction(other["shell_fraction"])
    key="company" if shell else "battalion"
    size,=[-x[2] for x in other["sizes"] if x[:2]==["division",key]]
    rates=other["rates"]
    require(line["basic"]<0 and line["raw"][1]>=rates["double"]*line["raw"][0],"FC_BOUNDS")
    i=next(i for i,x in enumerate(other["bands"]) if x>=line["basic"])
    edge=e["support"][at]["border"][0]
    require(edge in ("","down") and p["sites"][at]["grade"]=="division"
            and len(p["sites"][at]["pace"])==11,"FC_FORMATION")
    terrain=b["edges"][EDGES.index("up")][2] if edge else 0
    probe=a["kind"]=="PROBE"
    cp=c["probe" if probe else "attack"]
    paid=Fraction(e["spent"])+cp
    level=int(min(0,e["cpa"]-paid))
    require(paid.denominator==1,"FC_INTEGRAL")
    debit=dict(probe=probe,price=cp,spent=str(paid),cohesion=level)
    return i+size+terrain-rates["shift"],size,terrain,key,debit


def _bounds(data,p,at,base,debit,possible):
    # These are deterministic table boundaries, never additional seeded events.
    b,mm,c,_=data
    got=set()
    for (x,s),(y,t) in product(mm[str(debit["cohesion"])],mm["0"]):
        stream=iter([*divmod(x,10),*divmod(y,10),1,1,1,1])
        test=m._resolve(p,at,lambda n:next(stream))
        diff=_limit(b,p["base"],s)-_limit(b,p["sites"][at]["base"],t)
        col=max(0,base+diff)
        require(test["differential"]["column"]==col and not test["blocked"]
                and test["defense"]["net"]==(0 if debit["probe"] else c["reduced"]),
                "FC_EXTREME")
        got.add(col)
    require(got==possible,"FC_EDGES")
    return len(mm[str(debit["cohesion"])])*len(mm["0"])


def _verify(data,p,cp,r,reachable):
    other,mm,c,_=data
    at=r["at"]
    faces=other["rates"]["faces"]
    v=stream(cp)
    require(len(v)==8 and all(x["faces"]==faces for x in cp["record"]["events"][0]["draws"])
            and v==sum(r["dice"],[]),"FC_STREAM")
    base,size,terrain,key,debit=_table(data,p,at)
    require(debit==r["attack"] and terrain==r["terrain"] and r["size"]==[key,"division"],
            "FC_SHIFT")
    values=[]
    amounts=[]
    for i,(start,level) in enumerate(((p["base"],debit["cohesion"]),(p["sites"][at]["base"],0))):
        row=mm[str(level)]
        code=v[2*i]*10+v[2*i+1]
        effect=max((lo,x) for lo,x in row if lo<=code)[1]
        rating=_limit(other,start,effect)
        require(r["morale"][i]==dict(surrender=False,rating=rating,shift=effect),"FC_MORALE")
        values.append({_limit(other,start,x) for _,x in row})
        amounts.append(rating)
    possible={max(0,base+a-b) for a,b in product(*values)}
    j=max(0,base+amounts[0]-amounts[1])
    reachable.update(possible)
    d=r["differential"]
    require(j in possible and j==d["column"] and d["size"]==size
            and d["morale"]==amounts[0]-amounts[1] and other["bands"][j]==d["final"]
            and d["final"]<=c["threshold"],"FC_COLUMN")
    quote=c["defend_probe"] if debit["probe"] else c["defend"]
    net=0 if debit["probe"] else c["reduced"]
    require(r["defense"]==dict(quote=quote,net=net,refund=quote-net,
            posted={k:net for k in p["sites"][at]["pace"]}),"FC_REFUND")
    cell=_independent(other,None,j,v[4:6],v[6:])
    require(cell and not cell["retreat"] and not cell["capt_d"],"FC_RANGE")
    contact=not debit["probe"] and not cell["engaged"]
    require(r["result"]==cell|dict(engaged=cell["engaged"] and not debit["probe"],
            printed_engagement=cell["engaged"],provisional_contact=contact),"FC_CELL")
    return _bounds(data,p,at,base,debit,possible)


def run():
    book,data=sources()
    counts=Counter()
    reachable=set()
    rows=[]
    columns=Counter()
    num=0
    raw=checks=0
    for serial,receipt,p in inputs(book):
        batch=[]
        if p is None:
            counts["held"]+=1
        else:
            counts["admitted"]+=1
            for at in p["commit"]["targets"]:
                h=engine.Engine(m.name,m.opening(p,expected=p["seal"]),serial)
                h.submit("first",0,"CW","FIGHT",[at])
                cp=h.checkpoint()
                rec=m._inspect(p,cp,expected=digest(cp))
                require(rec["phase"]=="ROLLED" and not rec["activated"],"FC_END")
                r=rec["report"]
                checks+=_verify(data,p,cp,r,reachable)
                counts["paired" if r["pending"] else "single"]+=1
                counts["probe" if r["attack"]["probe"] else "assault"]+=1
                counts["over_budget"]+=int(r["attack"]["cohesion"]<0)
                counts["engaged"]+=int(r["result"]["engaged"])
                counts["captured_check"]+=int(r["result"]["capt_a"])
                columns[str(r["differential"]["column"])]+=1
                raw+=cp["record"]["cursor"]
                num+=1
                batch.append([cp,rec])
        rows.append([serial,receipt["seal"],batch])
    other=data[0]
    for i in reachable:
        require(other["bands"][i]<=data[2]["threshold"] and other["defender_capture_max"][i]<2
                and all(not other[k][i] for k in ("retreat_one","retreat_two","retreat_three")),
                "FC_ENVELOPE")
    require(counts["held"] and counts["admitted"] and num==counts["single"]+counts["paired"]
            and len(rows)==counts["held"]+counts["admitted"],"FC_COUNT")
    return dict(anchor=digest(rows),assignments=len(rows),first_choices=num,commands=num,
                accepted=8*num,draws=raw,observed_columns=len(columns),possible_columns=len(reachable),
                separate_band_checks=checks,
                results=dict(counts),second_resolved=0,strict_grants=0,activated=0),rows
