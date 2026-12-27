"""DH. Local source, probability space, dated receipts and production balance."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_axis_pool import _read,amendments,index,raw
from land import cw_pool as m
from land.kernel import canonical,digest,require
from tests_land.test_cw_pool import route,start,send

_PINS = {
    "confirm":"d94b418db04ce114d3869bc5f361002816121bcac01713887cd2e70a491eb628",
    "extra":"bbd68a2d1067c5c245ecb6e995e3fcd7224064de4b7f2d873d5ca513139ee6f9",
    "first":"a3a7c64f0cfc093da6052191576bde79c0c3faf4ed6e576ceefc604a18c621d1",
    "review":"8a48edada84d7b378bcb6739971fb88d4df3b36453ea7725e50fb23be6ac3a29",
    "second":"d504621bc4bd47e2b9fd0ca68454da74abe1a2a3a823d78b350e54fa69811baa",
}
_MODELS = ["light","medium","heavy","infantry"]


def inputs():
    docs = {}
    for k,p in _PINS.items():
        d = _read("p2-dh/"+k,p)
        require(d["reader"]==k,"DH_READER")
        docs[k]=d["values"]
    x = docs["review"]
    early = deepcopy(docs["first"])
    require(early["fixed"][2][2]=="W" and x["fixed"][2][2]=="M","DH_FOOTNOTE")
    early["fixed"][2][2]="M"
    extra = docs["extra"]
    require(canonical(early)==canonical(x)==canonical(docs["second"])
            and canonical(extra)==canonical(docs["confirm"]),"DH_SOURCES")
    links = amendments([("SEP-044-1","20.72","APPLIED_PRIVATE")])
    field, = links[0][1]
    require([int(field[k]) for k in ("before","value")]==x["months"]
            and field["target"].endswith("#FIRST_CLAUSE_ONLY"),"DH_AMENDMENT")
    note, = [r for r in index("contexts").values() if r["locator"]==["charts-cw",3,2,9]]
    require(note["kind"]=="NOTE" and note["at"]==[x["tiger"],extra["os"]]
            and note["side"]=="CW" and not note["applied"] and not note["propagate"]
            and not note["events"],"DH_ADDITIONAL")
    d = raw()
    fixed = {"e%02d"%i:r for i,r in enumerate(x["fixed"],1)}
    loads = {"e%02d"%i:n for i,n in extra["extra"]}
    require(len(fixed)==24 and len(loads)==len(extra["extra"])==4 and x["rolls"]==3
            and x["score"][0]==fixed["e16"][0]==sum(x["score"][1:]),"DH_REFERENCE")
    proof = digest([_PINS,d["proof"],links,note])
    v = dict(proof=proof,dates=d["dates"],cities=["port","base"],lag=x["lag"],
             months=x["months"][1],truck=x["truck"],inf=x["inf"],share=x["share"],
             fixed=fixed,plans={},order=_MODELS,routes={"r":route(city="base",trucks="MAX")},
             extra={"special":[*note["at"],"port",loads]},basis="PLAN",dash="COMMON")
    return v,x["score"],[links,note]


def _ref(v,gt,dice):
    trucks, = [arr for a,b,arr in v["truck"] if a<=gt<=b]
    counts = {}
    for i,k in enumerate(_MODELS[:3]):
        counts[k]=trucks[dice[i]-1][i]
    if gt>=v["inf"][0][0]:
        infantry, = [arr for a,b,arr in v["inf"] if a<=gt<=b]
        counts["infantry"]=infantry[dice[3]+dice[4]-2]
    return {k:n for k,n in counts.items() if n}


def _check(v,gt,k,n,used=0,prev=0):
    try:
        flag = m._quota(v,{k:used},{str(gt-1):{k:prev}} if prev else {},gt,{k:n})
    except ValueError as exc:
        require(str(exc) in ("DH_AVAILABLE","DH_RATE"),"DH_TEST")
        return "DENY"
    return flag or "ALLOW"


def _sweep(v):
    limits,periods = [],[]
    for k,(total,rate,period,first,last) in sorted(v["fixed"].items()):
        for gt in range(1,112-v["lag"]):
            ceiling = min(rate or total,total) if first<=gt<=last else 0
            for n in sorted({1,max(1,ceiling),ceiling+1}):
                result = _check(v,gt,k,n)
                want = "DENY" if n>ceiling else "ALLOW" if rate else "UNRESOLVED_DH_RATE"
                require(result==want and _check(v,gt,k,n,total)=="DENY","DH_LIMIT")
                if want=="UNRESOLVED_DH_RATE":
                    require(_check(v|dict(dash="TOTAL"),gt,k,n)=="ALLOW","DH_LAST")
                limits.append([k,gt,n,result])
            if not ceiling or not rate or gt<=first or rate>=total:
                continue
            reset = period=="W" or v["dates"][gt-1][2] in ((1,3) if period=="H" else (1,))
            result = _check(v,gt,k,1,rate,rate)
            require(result==("ALLOW" if reset else "DENY"),"DH_PERIOD")
            periods.append([k,gt,result])
    return limits,periods


def _throws(v):
    groups,comparisons = [],[]
    weeks = sorted({a for key in ("truck","inf") for a,_,_ in v[key]})
    for g in weeks:
        count = 3 if g<v["inf"][0][0] else 5
        results = Counter()
        for dice in product(range(1,7),repeat=count):
            j = iter(dice)
            flag,value = m._produce(v,g,lambda n: next(j))
            want = _ref(v,g,dice)
            require(not flag and value==want and next(j,None) is None,"DH_ENUMERATE")
            results[canonical(want).decode()]+=1
        groups.append([g,sum(results.values()),len(results),digest(dict(results))])
    lag = v["lag"]
    def window(g):
        return [next((n for n,(lo,hi,_) in enumerate(v[key]) if lo<=g<=hi),None)
                for key in ("truck","inf")]
    for g in range(1,112-lag):
        a,b = window(g),window(g+lag)
        if a==b:
            continue
        expected = ("UNRESOLVED_DH_TABLE" if b[0] is None else
                    "UNRESOLVED_DH_DRAW" if a[1] is None else "")
        codes = Counter()
        for d in product(range(1,7),repeat=0 if expected else 5):
            issue = expected
            if not issue and _ref(v,g,d)!=_ref(v,g+lag,d):
                issue = "UNRESOLVED_DH_DATE"
            j = iter(d)
            flag,value = m._produce(v|dict(basis="COMMON"),g,lambda n: next(j))
            require(flag==issue and value==({} if issue else _ref(v,g,d))
                    and next(j,None) is None,"DH_DATE_TEST")
            codes[issue or "ALLOW"]+=1
        comparisons.append([g,dict(codes)])
    return groups,comparisons


def _distributions(v):
    """Explore possible truck totals around the exact percentage boundary."""
    checked,alternative = [],[]
    for g,_,table in v["truck"]:
        possible = {tuple(table[j][i] for i,j in enumerate(row))
                    for row in product(range(6),repeat=3)}
        for model in sorted(possible):
            counts = {k:n for k,n in zip(_MODELS[:3],model,strict=True) if n}
            total = sum(model)
            cap = total*v["share"]//100
            for quantity in sorted({0,cap,cap+1}):
                spec = route(city="port",trucks=quantity,order=[3,2,1],priority=[1,2,0])
                try:
                    rows = m._route(v,counts,spec)
                except ValueError as exc:
                    require(quantity>cap and str(exc)=="DH_DESTINATION","DH_CEILING")
                    checked.append([g,list(model),quantity,False])
                    continue
                require(quantity<=cap and sum(n for _,c,_,n in rows if c=="port")==quantity
                        and all(sum(n for _,_,k,n in rows if k==t)==counts.get(t,0) for t in _MODELS),
                        "DH_ACCEPT")
                amounts = [sum(n for i,_,_,n in rows if i==os) for os in (1,2,3)]
                require(sum(amounts)==total and max(amounts)-min(amounts)<2,"DH_SPREAD")
                checked.append([g,list(model),quantity,True])
                alternative.append(digest(rows))
    return checked,digest(alternative)


def _stream(cp,state):
    index = 0
    ledger = state["ledger"]
    require(digest(state)==cp["record"]["state"],"DH_CLOSURE")
    for row,event in zip(ledger,cp["record"]["events"],strict=True):
        expected = []
        for d in event["draws"]:
            raw = sha256(("land/v1/%d/%d"%(cp["seed"],index)).encode()).digest()[0]
            require(d==dict(index=index,raw=raw,accepted=raw<252,faces=6),"DH_ENTROPY")
            index+=1
            if raw<252:
                expected.append(raw%6+1)
        require(row==[event["actor"],event["action"],event["args"],expected],"DH_SEQUENCE")
    require(cp["record"]["cursor"]==index,"DH_GENERATOR")


def _annual(v,example):
    last = 111-v["lag"]
    weeks = range(1,last+1)
    plans = {str(g):{} for g in weeks}
    total,wanted,left = example
    key = "e16"
    _,rate,_,first,end = v["fixed"][key]
    remain = wanted
    for g in range(first,min(last,end)+1,4):
        if remain:
            n = min(rate,remain)
            plans[str(g)]={"x":{key:n}}
            remain-=n
    require(not remain,"DH_SCORE_WINDOW")
    h = start(v|dict(plans=plans),437)
    checks = []
    for gt in range(1,112):
        if gt<=last:
            send(h,"ORDER",*(["x"] if plans[str(gt)] else []))
            send(h,"SPLIT","r")
        if gt>v["lag"] or any(entry[0]==gt for entry in v["extra"].values()):
            send(h,"CONFIRM")
    cp = h.checkpoint()
    _stream(cp,h.state)
    require(h.state["gt"]==111,"DH_CALENDAR_END")
    result = m.release(cp,expected=digest(cp))
    require(set(result["arrivals"])==set(map(str,range(v["lag"]+1,112)))
            and result["extra"]==v["extra"] and not result["strict"] and not result["ranked"],
            "DH_SEQUENCE_END")
    orders = [r for r in h.state["ledger"] if r[1]=="ORDER"]
    used = Counter()
    for g,row in zip(weeks,orders,strict=True):
        due = g+v["lag"]
        require(len(row[-1])==(3 if g<v["inf"][0][0] else 5),"DH_TRIALS")
        expected = _ref(v,g,row[-1])|plans[str(g)].get("x",{})
        used.update(expected)
        parts = result["arrivals"][str(due)]
        actual,stages = Counter(),[0,0,0]
        port = 0
        for os,city,model,n in parts:
            require(1<=os<=3 and city in v["cities"] and n>0,"DH_RECEIPT")
            stages[os-1]+=n
            actual[model]+=n
            if city=="port":
                require(model in _MODELS[:3],"DH_SHORE")
                port+=n
        trucks = sum(actual[k] for k in _MODELS[:3])
        low,high = divmod(sum(expected.values()),3)
        require(actual==expected and sorted(stages)==[low]*(3-high)+[low+1]*high
                and port==trucks*v["share"]//100,"DH_SPLIT_TEST")
        checks.append([g,due,stages,dict(actual),port])
    expected = {k:["CW","equipment",cap,used[k]] for k,(cap,*_) in v["fixed"].items()}
    expected.update({k:["CW","infantry" if k=="infantry" else "truck",used[k],used[k]]
                     for k in _MODELS})
    require(result["pools"]==expected and result["points"]==sum(r[0] for r in v["fixed"].values())-wanted
            and total-used[key]==left,"DH_UNUSED")
    return [cp,result,checks]


def run():
    v,example,refs = inputs()
    limits,periods = _sweep(v)
    groups,comparisons = _throws(v)
    annual = _annual(v,example)
    checks_port,split = _distributions(v)
    records = [refs,limits,periods,groups,comparisons,checks_port,split,annual]
    cp,_,checks = annual
    events = cp["record"]["events"]
    count = sum(d["accepted"] for e in events for d in e["draws"])
    totals = Counter()
    for _,row in comparisons:
        totals.update(row)
    return dict(anchor=digest(records),items=len(v["fixed"]),cells=sum(18 if k=="truck" else 11
                for k in ("truck","inf") for _ in v[k]),limits=dict(Counter(r[-1] for r in limits)),
                periods=dict(Counter(r[-1] for r in periods)),edits=1,turns=len(comparisons),
                dates=dict(totals),outcomes=sum(g[1] for g in groups),orders=len(checks),
                stages=3*len(checks),commands=len(events),accepted=count,rejected=cp["record"]["cursor"]-count,
                destinations=len(checks_port),denied_ports=sum(not r[-1] for r in checks_port),
                additional=len(v["extra"]),end=checks[-1][1],
                actual_campaigns=0,strict_grants=0),records
