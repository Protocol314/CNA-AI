"""CX. Archive parity, dual readings and independent integer boundary audit."""
from collections import Counter
from itertools import permutations,product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import LOCAL,_raw,index
from land_garrison import chart_sources
from land_mixed import _read
from land_siting import archive
from land_weather import settings
from land import engine,sealift as m
from land.kernel import canonical,digest,require
from tests_land.test_sealift import port,scene,troop

_A = "cc2c6e40bc5a7c6020d16f9bb7ca97f431ec8e9870fbb785c8388acd55ff17ba"
_B = "58df621d3f30039773967cde1f8e34fcbae105114cb27a2b586fb1881284d59e"
_AV = "6ca48877834c2c4708663a542cbfd33caef4689dcb19d7d729889f9daf60534c"
_LINKS = "19e3e4fc529a4427380864a4a2106e11f4c7c07cfe370e4d773e8d3776d89bb9"


def inputs():
    a,b = [_read("p2-cx/"+k,p) for k,p in (("first",_A),("second",_B))]
    require(a["reader"]=="first" and b["reader"]=="second"
            and canonical(a["values"])==canonical(b["values"]),"CX_READING")
    x,y = a["values"],b["values"]
    require(x["ports"]==settings()[2]["ports"] and x["up"] and x["can_bombarded"]
            and not x["outgoing_cut"] and x["mandatory_exempt"] and x["only"]==1
            and [i for i,row in enumerate(x["ports"]) if row[1]==0]==x["zero"],"CX_AV")
    links = {q["id"]:q for q in map(json.loads,
             _raw(LOCAL/"p2-a/review-001/links-001.jsonl",_LINKS).splitlines())}
    registry,review = index("register",13),index("dispositions",13)
    for n,(case,status) in enumerate((("30.5","SUPPORTED"),("30.55","SPLIT"),("30.57","SPLIT"),
                                      ("30.58","APPLIED_PRIVATE"),("30.59","APPLIED_PRIVATE")),59):
        k = f"SEP-{n:03d}-1"
        applied = status=="APPLIED_PRIVATE"
        which = "PRIVATE_APPLIED" if applied else "UNAPPROVED"
        require(links[k]["index_case"]==case and links[k]["source"]=="errata-1979-09:2"
                and links[k]["base"]=="land-rules:42" and registry[k]["strict"]=="UNRESOLVED"
                and links[k]["status"]==registry[k]["status"]==status
                and links[k]["applied_private"]==registry[k]["applied"]==applied
                and review[k]["population"]==which,"CX_REGISTRY")
    rules = {k:x[k] for k in ("threshold","supply","reduce","cut","exception")}
    proof = digest([chart_sources(),_A,_B,_LINKS,_AV])
    return x["ports"],y,rules,proof


def _port(row):
    level,inc,out,tons = row
    return port(level=level,maximum=level,incoming=inc,outgoing=out,tons=tons,space=50,available=100)


def _plan(a,b,load,r,proof):
    return scene("SHEET")|dict(rules=r,proof=proof,units={"u":troop(load=load,cpa=12,occupy=1)},
                               ports={"s":_port(a),"d":_port(b)})


def _test(v,observed=None):
    initial = m.opening(v,expected=digest(v))
    proposal = m.assess(initial,"sd")
    h = engine.Engine(m.name,initial,0)
    can = ["TRANSFER",["sd"]] in h.candidates("CW")
    require(can==(proposal["status"]=="OFFER") and (observed is None or can==observed)
            and not h.candidates("AX"),"CX_OFFER")
    if can:
        h.submit("lift",0,"CW","TRANSFER",["sd"])
        require(h.state["balances"]==proposal["balances"] and h.state["units"]["u"]["at"]=="d"
                and h.state["ledger"]==[proposal] and h.candidates("CW")==[["END",[]]],"CX_USE")
    h.submit("end",h.version,"CW","END",[])
    cp = h.checkpoint()
    require(engine.restore(cp,expected=digest(cp)).state==h.state
            and not h.record()["cursor"],"CX_REPLAY")
    return cp,proposal["status"]


def _reference(x,row,level,load,landed,forced,variant):
    # The source port here is intact and the largest outward allowance is used.
    maximum,inc,_,tonnage = row
    if level*x["threshold"][1]<maximum*x["threshold"][0] or inc is None:
        return None
    gross = (tonnage*level+maximum-1)//maximum
    if variant=="SHEET":
        if forced or maximum*load>level*inc:
            return None
        return gross-landed
    rate,base = x["cut"]
    net = gross-gross*load*rate//base
    if net<landed:
        return None
    reduced = inc
    a,b = x["supply"]
    used = b*landed
    target = a*(net if variant=="ERR_NET" else gross)
    if inc>x["exception"] and used and used>=target:
        c,d = x["reduce"]
        reduced = (d-c)*inc//d
    return net-landed if load<=reduced else None


def _boundaries(x,r,proof,stats):
    rows = x["ports"]
    vectors = []
    source = max(rows,key=lambda p:p[2] or 0)
    maximum = max(row[1] or 0 for row in rows)
    require(source[2]>maximum,"CX_ORIGIN")
    for i,row in enumerate(rows):
        cases = []
        for level in range(row[0]+1):
            gross = -(-row[-1]*level//row[0])
            for load in range(maximum+2):
                net = max(0,gross-load*gross*x["cut"][0]//x["cut"][1])
                edges = {0,gross,net}
                for limit in (net,gross):
                    half = -(-limit*x["supply"][0]//x["supply"][1])
                    edges.update((half-1,half,half+1))
                for used,forced in product(sorted(t for t in edges if 0<=t<=gross),(0,1)):
                    v = _plan(source,row,load,r,proof)
                    v["ports"]["d"].update(level=level,landed=used)
                    v["units"]["u"].update(forced=forced,bombarded=bool(forced))
                    actual = []
                    for variant in ("SHEET","ERR_BASE","ERR_NET","COMMON"):
                        v["edition"] = variant
                        q = m.assess(m.opening(v,expected=digest(v)),"sd")
                        if variant=="COMMON":
                            if len(set(actual))>1:
                                require(q["status"]=="UNRESOLVED","CX_SPLIT")
                                stats.update(split=1)
                                break
                            expected = actual[0]
                            stats.update(agreed=1)
                        else:
                            expected = _reference(x,row,level,load,used,forced,variant)
                            actual.append(expected)
                        if expected is None:
                            require(q["status"]=="ILLEGAL","CX_LIMIT")
                        else:
                            require(q["status"]=="OFFER" and q["balances"]["d"]==expected,"CX_QUOTA")
                    cases.append([level,load,used,forced,*actual])
        vectors.append([i,len(cases),digest(cases)])
    return vectors


def run():
    rows,x,r,proof = inputs()
    stats = Counter()
    records = [_boundaries(x,r,proof,stats)]
    prior = archive("AV",_AV)[2]
    require(len(prior)==len({tuple(row[:3]) for row in prior}),"CX_PRIOR")
    for i,j,load,observed,_ in prior:
        v = _plan(rows[i],rows[j],load,r,proof)
        cp,status = _test(v,observed)
        stats.update(prior=1,accepted=int(status=="OFFER"),commands=len(cp["record"]["events"]))
        records.append([i,j,load,cp])
    for i,j in permutations(range(len(rows)),2):
        v = _plan(rows[i],rows[j],0,r,proof)
        v["edition"] = "COMMON"
        possible = rows[i][2] is not None and rows[j][1] is not None
        cp,status = _test(v,possible)
        stats.update(zero=1,zero_accepted=int(status=="OFFER"),commands=len(cp["record"]["events"]))
        records.append([i,j,0,cp])
    for i,j in permutations(range(len(rows)),2):
        v = _plan(rows[i],rows[j],1,r,proof)
        v["ports"]["d"]["landed"] = rows[j][3]//2
        for variant in ("ERR_BASE","ERR_NET","COMMON"):
            v["edition"] = variant
            cp,status = _test(v)
            stats.update(mixed=1,commands=len(cp["record"]["events"]),mixed_held=int(status=="UNRESOLVED"))
            records.append([i,j,variant,cp])
    require(sum(v[1] for v in records[0])==stats["split"]+stats["agreed"],"CX_TOTAL")
    return dict(anchor=digest(records),strict_grants=0,**stats),records
