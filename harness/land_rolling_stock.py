"""DK. Exhaustive short corridors and a dated capacity-only stress receipt."""
from collections import Counter
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_rail_service import inputs,archive
from land import rolling_stock as m
from land.kernel import digest,require
from tests_land.test_rolling_stock import cross,window,batch,case,start,send,release

_DJ = "98b37474398ceede5f41e0e032feea05a3793b53f9c0b3ec192327d59b62d500"


def source():
    x,v,links = inputs()
    require(archive("DJ",_DJ)[0]==links and not x["recoverable"],"DK_PREVIOUS")
    limits = dict(minimum=x["minhex"],stores=x["stock"][0],fuel=x["stock"][1],rate=x["capacity"],
                  unit=x["unit"],sp=x["sp"],cargo=x["cargo"])
    need,part = divmod(limits["unit"],limits["rate"])
    require(need>1 and not part,"DK_SETS")
    return limits,need,v["dates"],digest([v["proof"],_DJ,limits])


def _batch(limits,number,where,date,tag):
    return batch(at=where,date=date,key=tag,stores=number*limits["stores"],fuel=number*limits["fuel"])


def _base(spec,length):
    limits,n,dates,proof = spec
    line = ["t%d"%i for i in range(length)]
    lots = {h:_batch(limits,n,h,[3,1],h) for h in line}
    w = window(items=[[line[0],line[-1],1]],events=[["ACTIVATE",h] for h in line])
    return case(proof=proof,line=line,dates=dates,windows=[w],deliveries=lots,
                limits=limits,control=dict.fromkeys(line,"AX"),track=dict.fromkeys(line,"intact"))


def _outcome(s,loads):
    try:
        reasons,ticket = m._quote(s,loads)
        return reasons or ["OK"]
    except ValueError as error:
        require(str(error) in ("DK_CAPACITY","DK_DENIED","DK_SPACE","DK_PATH","DK_WATER"),
                "DK_BOUNDARY")
        return ["DENIED"]


def _eligible(bits,n):
    # Union of every all-controlled substring of the required length.
    return {k for a in range(len(bits)-n+1) if all(bits[a:a+n]) for k in range(a,a+n)}


def _controls(spec):
    limits,n,_,_ = spec
    span = limits["minimum"]
    length = 2*span+1
    v = _base(spec,length)
    line = v["line"]
    s = m.opening(v,expected=digest(v))
    routes,cuts,single = Counter(),Counter(),Counter()
    masks = []
    for bits in product((0,1),repeat=length):
        active = _eligible(bits,span)
        ownership = {h:("AX" if flag else "CW") for h,flag in zip(line,bits,strict=True)}
        stock = {line[k]:n for k in active}
        s.update(control=ownership,active=stock)
        require(m._qualifying(s)==set(stock),"DK_CHAIN")
        mask = 0
        for a,b in product(range(length),repeat=2):
            if a==b:
                continue
            low,high = sorted((a,b))
            want = a in active and all(bits[low:high+1])
            code, = _outcome(s,[[line[a],line[b],1]])
            require(want==(code=="OK"),"DK_WAY")
            mask+=(code=="OK")<<(a*length+b)
            routes[code]+=1
        masks.append(mask)
        for pos in active:
            after = _eligible((*bits[:pos],0,*bits[pos+1:]),span)
            for loc in sorted(active):
                # A single depot may retain its link while a different one is stranded.
                one = {line[loc]:n}
                probe = s|dict(control=ownership.copy(),active=one.copy(),lost={})
                reason = m._cross(probe,cross(line[pos]),0,[3,1])
                if not after:
                    require(not reason and not probe["active"] and
                            probe["lost"]=={line[loc]:[[3,1],0,n]},"DK_ERASURE")
                    single["LOSS"]+=1
                elif loc in after:
                    require(not reason and probe["active"]==one and not probe["lost"],"DK_RETAIN")
                    single["RETAIN"]+=1
                else:
                    require(reason=="UNRESOLVED_DK_ISOLATION","DK_TRANSFER")
                    single["HOLD"]+=1
            # A support unit cannot affect control or destroy stock.
            q = s|dict(control=ownership.copy(),active=stock.copy(),lost={})
            require(not m._cross(q,cross(line[pos],"CW","SUPPORT"),0,[3,1])
                    and q["control"]==ownership and q["active"]==stock,"DK_SUPPORT")
            tag = m._cross(q,cross(line[pos]),1,[3,1])
            if after:
                require(tag=="UNRESOLVED_DK_ISOLATION" and not q["lost"],"DK_SPLIT")
                cuts["HOLD"]+=1
            else:
                lost = {k:[[3,1],1,n] for k in stock}
                require(not tag and not q["active"] and q["lost"]==lost,"DK_KILLED")
                require(not m._cross(q,cross(line[pos],"AX"),2,[3,1]) and
                        not q["active"] and q["lost"]==lost and q["control"]==ownership,"DK_GONE")
                cuts["LOSS"]+=1
    return [dict(routes),dict(cuts),len(masks),digest(masks),dict(single)]


def _capacity(spec):
    c,_,_,_ = spec
    v = _base(spec,c["minimum"])
    s = m.opening(v,expected=digest(v))
    a,b = v["line"][0],v["line"][-1]
    out = Counter()
    values = []
    for edition,limit,sharing,number,x,y in product(("TEXT","SEP","COMMON"),
            ("FREIGHT","ALL","COMMON"),("ONE","SHARED","EACH","COMMON"),
            range(c["sp"]*2*c["unit"]//c["rate"]+2),range(c["sp"]+2),range(c["sp"]+2)):
        if x==y==0:
            continue
        plan = v|dict(edition=edition,ceiling=limit,direction=sharing)
        loads = [[j,k,n] for j,k,n in ((a,b,x),(b,a,y)) if n]
        stock = {a:number} if number else {}
        r = _outcome(s|dict(plan=plan,active=stock),loads)
        cap = number*c["rate"]
        over = max(x,y)*c["unit"]>c["cargo"]
        charged = (x+y if sharing=="SHARED" else max(x,y))*c["unit"]
        held = []
        if edition=="TEXT" or charged>cap or max(x,y)>c["sp"] or (
                over and limit=="ALL") or (x and y and sharing=="ONE"):
            held.append("DENIED")
        else:
            if over and limit=="COMMON":
                held.append("UNRESOLVED_DK_TONS")
            if edition=="COMMON":
                held.append("UNRESOLVED_DK_EDITION")
            if x and y and sharing=="COMMON":
                held.append("UNRESOLVED_DK_DIRECTION")
        require(r==(sorted(held) or ["OK"]),"DK_INTERPRETATIONS")
        out["+".join(r)]+=1
        values.append(r)
    return [dict(out),digest(values)]


def _calendar(spec):
    c,n,dates,_ = spec
    v = _base(spec,2*c["minimum"]-1)
    line = v["line"]
    mid = line[c["minimum"]-1]
    shipments,closures,windows = {},{},[]
    expected = []
    lost = {}
    for gt,(year,month,_) in enumerate(dates,1):
        water = closures.setdefault((year,month),[gt,3])
        for os in (1,2,3):
            date = [gt,os]
            events = []
            if gt==water[0] and os==1:
                if shipments:
                    events = [cross(mid),cross(mid,"AX")]
                    lost[key]=[date,0,n]
                key = "r%d"%gt
                shipments[key]=_batch(c,n,line[0],date,key)
                events.append(["ACTIVATE",key])
            items = [[line[0],line[-1],1]] if os%2 else [[line[-1],line[0],1]]
            windows.append(window(date=date,water=water,events=events,items=items))
            if water!=date:
                expected.append(dict(date=date,lots=[key],loads=items,
                                     demand={"E":c["unit"]*(os%2),"W":c["unit"]*(1-os%2)}))
    h = start(v|dict(deliveries=shipments,windows=windows))
    for w in windows:
        send(h,"NEXT")
        if w["date"]==w["water"]:
            require(h.candidates("AX")==[["PASS",[]]],"DK_CALENDAR")
            send(h,"PASS")
        else:
            send(h,"RESERVE","x")
    q = release(h)
    require(q["permits"]==expected and q["lost"]==lost and q["active"]=={key:n}
            and q["debits"]=={k:[n*c["stores"],n*c["fuel"]] for k in shipments}
            and not q["strict"] and not q["ranked"],"DK_YEAR")
    return [h.checkpoint(),q,len(closures)]


def run():
    spec = source()
    controls = _controls(spec)
    capacity = _capacity(spec)
    full = _calendar(spec)
    cp,r,months = full
    records = [spec[-1],controls,capacity,full]
    return dict(anchor=digest(records),patterns=controls[2],routes=controls[0],cuts=controls[1],
                individual=controls[4],
                demand=capacity[0],stages=len(cp["start"]["plan"]["windows"]),outages=months,
                shipments=len(r["debits"]),losses=len(r["lost"]),reservations=len(r["permits"]),
                commands=len(cp["record"]["events"]),actual_shipments=0,strict_grants=0),records
