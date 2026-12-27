"""DG. Private pool limits and derived receipts. No source rows are printed."""
from collections import Counter
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import index,rows
from land_mixed import _read
from land_rulings import _lines
from land_season_clock import raw
from land import axis_pool as m,engine
from land.kernel import canonical,digest,require
from tests_land.test_axis_pool import start,submit,release

_A = "e3e55b96b2ff6eb8fb5a3108133532a35c29da62e2563e1da0bd31f55d25d249"
_B = "c00305a44c4617d734a6b3747eaf00287f6b174a8283c4e2520dd0503fc4ae1c"
_LINKS = "19e3e4fc529a4427380864a4a2106e11f4c7c07cfe370e4d773e8d3776d89bb9"


def amendments(spec):
    original = {r["id"]:r for r in _lines("p2-a/review-001/links-001",_LINKS)}
    ledger = index("register",13)
    earlier = index("rulings")
    current = index("dispositions",13)
    evidence = []
    for key,clause,state in spec:
        row = original[key]
        applied = state=="APPLIED_PRIVATE"
        require(row["index_case"]==clause and row["source"]==("land-rules:45" if
                key.startswith("ADD") else "errata-1979-09:2") and row["base"]=="land-rules:32"
                and row["status"]==ledger[key]["status"]==current[key]["status"]==state
                and row["strict"]==ledger[key]["strict"]=="UNRESOLVED"
                and row["applied_private"]==ledger[key]["applied"]==applied
                and current[key]["population"]==("PRIVATE_APPLIED" if applied else "UNAPPROVED")
                and current[key]["sha256"]==earlier[key]["register_hash"]
                and not earlier[key]["propagate"] and not row["project_effect"],"DG_ERRATA")
        fields = [r for r in rows("fields") if r["link"]==key]
        proposals = [r for r in rows("proposals") if r["link"]==key]
        require([r["slot"] for r in fields]==earlier[key]["slots"]
                and [r["id"] for r in proposals]==earlier[key]["proposals"]
                and all(r["local_applied"] and not r["strict_approved"] for r in fields)
                and not any(r["applied"] or r["approved"] for r in proposals),"DG_SCOPE")
        evidence.append([row,fields,proposals])
    return evidence


def inputs():
    a,b = [_read("p2-dg/"+k,p) for k,p in zip(("first","second"),(_A,_B),strict=True)]
    require(a["reader"]=="first" and b["reader"]=="second"
            and canonical(a["values"])==canonical(b["values"]),"DG_SOURCE")
    x = a["values"]
    evidence = amendments([("SEP-042-1","20.62","APPLIED_PRIVATE"),
                           ("SEP-043-1","20.66","SUPPORTED"),("ADD-14","20.63","SPLIT")])
    adj, = evidence[0][1]
    note, = evidence[1][2]
    require([int(adj[k]) for k in ("before","value")]==x["tons"]
            and adj["target"].endswith("#SPECIFIED_TOKEN_ONLY") and x["tons"][1]==10*x["it"][0][1]
            and note["page"]=="charts-axis:33"
            and [int(re.search("[0-9]+",note[k]).group()) for k in ("before","proposed")]==x["omitted"],
            "DG_EXAMPLE")
    d = raw()
    pools = {}
    for side in ("truck","de","it"):
        for i,r in enumerate(x[side]):
            category = "truck" if side=="truck" else "equipment"
            pools[side+str(i)]=[category,*r]
    require(len(pools)==46 and sum(len(p[3]) for p in pools.values())==60,"DG_COVERAGE")
    proof = digest([_A,_B,d["proof"],_LINKS,evidence])
    return dict(proof=proof,pools=pools,dates=d["dates"],lag=x["lag"],lead="FIXED",window="SCHEDULE",
                basis="COMMON",authority="TABLE",plans={},shipping={},arrivals={}),evidence


def _reference(d,period,gt):
    if period in ("W","L"):
        return ("week",gt)
    y,mth,n = d[gt-1]
    return (period,12*y+mth,(1 if n<=2 else 2) if period=="H" else 0)


def _check(v,gt,batch,prior=None):
    try:
        issue,orders = m._reserve(v,prior or {},gt,batch)
    except ValueError as exc:
        require(str(exc) in ("DG_EARLY","DG_RATE","DG_DEPLETED","DG_DELAY"),"DG_LIMIT_ERROR")
        return "DENY"
    return issue or "ALLOW"


def _sweep(v):
    boundaries,periods,accumulation = [],[],[]
    for k,(_,total,_,bands) in sorted(v["pools"].items()):
        rates = {week:(rate,period,cap) for a,b,rate,period,cap in bands for week in range(a,b+1)}
        lag = 0 if bands[0][3]=="L" else v["lag"]
        for gt in range(1,112):
            date = min(111,gt+lag)
            ceiling = 0
            if gt in rates and gt+lag<=111:
                ceiling = min(rates[gt][0],rates[gt][2])
            for os in range(1,4):
                for n in sorted({1,max(1,ceiling),ceiling+1}):
                    result = _check(v,gt,[["k",k,n,[date,os]]])
                    require(result==("ALLOW" if n<=ceiling else "DENY"),"DG_BOUNDARY")
                    boundaries.append([k,gt,os,n,result])
        for gt in range(2,112-lag):
            if gt not in rates or gt-1 not in rates or rates[gt]!=rates[gt-1]:
                continue
            rate,period,cap = rates[gt]
            if rate+1>cap or period not in ("M","H"):
                continue
            prev = {"old":[k,rate,gt-1,[gt+lag-1,1]]}
            request = [["new",k,1,[gt+lag,2]]]
            tests = [v["dates"][g-1][2] in ((1,3) if period=="H" else (1,))
                     for g in (gt,gt+lag)]
            a,b = ["ALLOW" if ok else "DENY" for ok in tests]
            for basis,want in (("PLAN",a),("ARRIVE",b),("COMMON",a if a==b else "UNRESOLVED_DG_PERIOD")):
                code = _check(v|dict(basis=basis),gt,request,prev)
                require(code==want,"DG_CADENCE")
                periods.append([k,gt,basis,code])
        for basis in ("PLAN","ARRIVE"):
            count,book,orders = 0,Counter(),{}
            for gt in range(bands[0][0],112-lag):
                rate,period,cap = rates[gt]
                due = gt+lag
                bucket = _reference(v["dates"],period,gt if basis=="PLAN" else due)
                n = min(cap-count,rate-book[bucket])
                tag = "p"+str(gt)
                opts = v|dict(basis=basis)
                trial = [tag,k,n+1,[due,1]]
                require(_check(opts,gt,[trial],orders)=="DENY","DG_OVER")
                if n:
                    trial[2]=n
                    flag,orders = m._reserve(opts,orders,gt,[trial])
                    book[bucket]+=n
                    count+=n
                    require(not flag and count<=total,"DG_ACCUMULATE")
            require(sum(p[1] for p in orders.values())==count,"DG_POOL")
            accumulation.append([k,basis,count,digest(orders),count==total])
    return boundaries,periods,accumulation


def _verify(v,want=""):
    h = start(v)
    observed = []
    while h.candidates("AX"):
        s = h.state
        require(h.observe("CW")=={"version":h.version} and not h.candidates("CW")
                and not h.disposition().strict,"DG_PRIVACY")
        require(not observed or s["clock"]>=observed[-1][0],"DG_TIME")
        observed.append([s["clock"],s["phase"]])
        if s["phase"]=="PLAN":
            if h.observe("AX")["offers"]:
                submit(h,"BOOK","x")
            else:
                submit(h,"PASS")
        else:
            submit(h,"CONFIRM")
    cp = h.checkpoint()
    require(h.state["reason"]==want and h.record()["cursor"]==0
            and engine.restore(cp,expected=digest(cp)).record()==h.record(),"DG_REPLAY")
    if want:
        require(h.state["phase"]=="UNRESOLVED","DG_HOLD")
        return [cp,observed,want]
    calls = {}
    need,requested,received,lost = Counter(),Counter(),Counter(),Counter()
    for time,menu in v["plans"].items():
        for key,model,count,due in menu.get("x",[]):
            category,total,tons,bands = v["pools"][model]
            requested[model]+=count
            local = bands[0][3]=="L"
            if not local:
                need[str(due[0])]+=tons*count
            ok,missing = [count,0] if local else v["arrivals"][key]
            received[model]+=ok
            if missing:
                lost[key]=missing
            if ok:
                calls[key]=[model,ok,due,"LOCAL" if local else "SEA"]
    cargo = {}
    for gt,weight in need.items():
        capacity,demand = v["shipping"][gt]
        stores = max(0,capacity-weight-demand)
        cargo[gt]=[weight,capacity-weight-stores,stores]
    def points(used):
        return sum(q[1]-used[k] for k,q in v["pools"].items() if q[0]!="truck")
    both = points(requested)==points(received)
    common = release(h)
    require(common["pending"]==calls and common["lost"]==dict(lost)
            and common["space"]==cargo and common["points"]==(points(requested) if both else None)
            and not common["strict"] and not common["ranked"],"DG_LEDGER")
    if not both:
        for basis,counts in (("SENT",requested),("LANDED",received)):
            q = release(h,basis)
            require(q["points"]==points(counts) and not q["reason"],"DG_DEBIT")
    return [cp,observed,common]


def _build(src,lots):
    plans,receipts,tons = {},{},Counter()
    for i,(gt,k,n,os) in enumerate(lots):
        tag = "r"+str(i)
        local = src["pools"][k][3][0][3]=="L"
        due = gt if local else gt+src["lag"]
        plans.setdefault(str(gt),{"x":[]})["x"].append([tag,k,n,[due,os]])
        if not local:
            tons[str(due)]+=n*src["pools"][k][2]
            receipts[tag]=[n,0]
    return src|dict(plans=plans,arrivals=receipts,shipping={k:[value+3,6] for k,value in tons.items()})


def _journals(src):
    entries,spanning = [],[]
    for k,p in sorted(src["pools"].items()):
        for i,(lo,hi,limit,period,cap) in enumerate(p[3]):
            q = [lo,k,min(cap,limit),1+len(entries)%3]
            entries.append(_verify(_build(src,[q])))
            if not i:
                spanning.append([111 if period=="L" else 111-src["lag"],k,1,q[3]])
    v = _build(src,spanning)
    v["plans"]["1"]={}
    entries.append(_verify(v))
    require(entries[-1][1][0][0]==[1,1] and entries[-1][1][-1][0]==[111,3],"DG_EXTREMES")
    # The common pools include more than one non-truck row in this week.
    key = next(k for k,b in v["arrivals"].items()
               if spanning[int(k[1:])][1].startswith("de"))
    entries.append(_verify(v|dict(arrivals=v["arrivals"]|{key:[0,1]})))
    require(entries[-1][-1]["reason"]=="UNRESOLVED_DG_USAGE","DG_USAGE")
    for reason,patch in (
            ("SPACE",dict(shipping={})),("CAPACITY",dict(shipping={"111":[0,0]})),
            ("WINDOW",dict(window="COMMON")),("TYPES",dict(authority="COMMON")),
            ("ARRIVAL",dict(arrivals={k:r for k,r in v["arrivals"].items() if k!=key}))):
        entries.append(_verify(v|patch,"UNRESOLVED_DG_"+reason))
    return entries


def run():
    v,links = inputs()
    boundaries,periods,accumulation = _sweep(v)
    journals = _journals(v)
    records = [links,boundaries,periods,accumulation,*journals]
    def group(tests):
        return dict(Counter(a[-1] for a in tests))
    return dict(anchor=digest(records),items=len(v["pools"]),intervals=sum(len(p[3]) for p
                in v["pools"].values()),boundaries=group(boundaries),periods=group(periods),
                schedules=len(accumulation),full_quota=sum(a[-1] for a in accumulation),
                runs=len(journals),commands=sum(len(a[1]) for a in journals),
                blocked=sum(type(r[-1]) is str for r in journals),
                usage_pending=sum(type(r[-1]) is dict and not r[-1]["pools"] for r in journals),
                real_deliveries=0,strict_grants=0),records
