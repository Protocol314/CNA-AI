"""CT. Paired readings and deterministic private checks of the changed raid windows."""
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_garrison import chart_sources
from land_mixed import _read
from land import engine,interception as m,raiders
from land.kernel import canonical,digest,require

_A = "191263aaea85fea2d5023d12134fbd13efbedd02d926fbdf69cd89014d12e15b"
_B = "59f28df3d685a0b71c8acac4ce9f177ab41a0f4cfccf3269ca069639ca4fe6eb"
_AU = "59699124b750c559eaedd42559b5f00cfd16fe0fcef36f0d1b3046e7852262d6"
_POLICIES = ("COMMON","TEXT","CHART")
_LOADS = (("fuel","water"),("fuel","infantry"),("fuel","replacement"),
          ("infantry","replacement"),("infantry","infantry"),("replacement","replacement"))


def _trial(base,faces):
    state = deepcopy(base)
    draws = []
    def roll(n):
        d = faces[len(draws)]
        require(1<=d<=n,"CT_FACE")
        draws.append(d)
        return d
    m.apply(state,"CW","STRIKE",[],roll)
    m.validate(state)
    return state,len(draws)


def _depot(v,b):
    rows = []
    n = b["faces"]
    faces = range(1,n+1)
    for policy,g,kind in product(_POLICIES,range(2,2*n+1),("real","dummy")):
        stock = 3*b["divisor"] if kind=="real" else 0
        t = dict(guards=[g],identity=kind,stock=stock)
        w = v | dict(kind="dump",policy=policy,target=t)
        initial = m.opening(w,expected=digest(w))
        for x,y in product(faces,repeat=2):
            split = x+y==g and policy=="COMMON"
            failed = x+y<g or x+y==g and policy=="TEXT"
            for d in ([None] if split or failed else faces):
                s,count = _trial(initial,[x,y,d])
                hold = split or d==b["fatal"] and kind=="dummy" and policy=="COMMON"
                alive = not failed and d!=b["fatal"]
                notice = None if failed or split or d==b["fatal"] and (
                    kind!="dummy" or policy!="TEXT") else kind
                lost = stock//b["divisor"] if d and d<=b["dump"] else 0
                expect = ["UNRESOLVED" if hold else "DONE",alive,notice,stock-lost,2+int(bool(d))]
                require(expect==[s["phase"],s["alive"],s["notice"],s["stock"],count],"CT_DEPOT")
                rows.append([policy,g,kind,x,y,d,*expect])
    return rows


def _truck(pair):
    trucks = {str(i):["medium",q,1] for i,q in enumerate(pair)}
    return dict(key="k",escort=False,remaining=9,trucks=trucks)


def _outcome(b,pair,policy,d,extra):
    # Separate pre-roll and result charts with explicit draw counts.
    foot = pair.count("infantry")
    any_rp = foot+pair.count("replacement")
    if foot==len(pair) or any_rp==len(pair) and policy=="TEXT":
        return "DONE",False,0
    if any_rp==len(pair) and policy=="COMMON":
        return "UNRESOLVED",True,0
    raw = ("CLASS",True,1) if d<=b["truck"] else ("DONE",True,1)
    if foot and d==b["fatal"]:
        raw = "DONE",extra<b["second"],2
    if policy=="CHART" or not any_rp:
        return raw
    adjusted = d+b["modifier"]
    if adjusted>b["faces"]:
        text = "UNRESOLVED",True,1
    elif adjusted==b["fatal"]:
        text = "DONE",False,1
    else:
        text = ("CLASS" if adjusted<=b["truck"] else "DONE"),True,1
    return text if policy=="TEXT" or text==raw else ("UNRESOLVED",True,1)


def _cases(v,b):
    rows = []
    for pair,policy in product(_LOADS,_POLICIES):
        w = v | dict(kind="convoy",policy=policy,target=_truck(pair))
        initial = m.opening(w,expected=digest(w))
        seen = set()
        for d,x in product(range(1,b["faces"]+1),repeat=2):
            expected = _outcome(b,pair,policy,d,x)
            path = (d,x)[:expected[2]]
            if path in seen:
                continue
            seen.add(path)
            s,count = _trial(initial,[d,x])
            require(expected==(s["phase"],s["alive"],count),"CT_TRUCK")
            rows.append([list(pair),policy,list(path),*expected])
    return rows

def _contacts(v,a,b):
    logs,stats = [],Counter()
    for i,(pair,policy,mode,seed) in enumerate(product(_LOADS,_POLICIES,("move","truck"),range(10))):
        t = _truck(pair)
        w = v | dict(kind="convoy",policy=policy,target=t,mode=mode)
        parent = None
        if mode=="move":
            cell = dict(convoy=len(pair),occupied=True,
                        replacements=sum(k in ("infantry","replacement") for k in pair))
            start = raiders.opening(side="CW",at="base",turn=w["date"][0],rules=a,
                                     sites={"base":{},"o":{},"d":cell},supplied=True,
                                     legs=[["base","o",1],["o","d",v["approach"]]])
            p = engine.Engine(raiders.name,start,seed)
            p.submit("leg",0,"CW","MOVE",["o"])
            parent = p.checkpoint()
            h = m.from_approach(parent,w,expected=digest([parent,w]))
            stats["linked"] += 1
        else:
            w.update(exit=["e",b["extra"]])
            h = engine.Engine(m.name,m.opening(w,expected=digest(w)),seed)
        h.submit("try",0,"CW","STRIKE",[])
        draws = h.record()["events"][0]["draws"]
        dice = [1+d["raw"]%d["faces"] for d in draws if d["accepted"]]
        expected = _outcome(b,pair,policy,*(dice+[1,1])[:2])
        phase,alive,count = expected
        require(len(dice)==count and h.state["alive"] is alive,"CT_DRAWS")
        if phase=="CLASS":
            h.submit("owner",1,"AX","SELECT",["medium"])
            require("trucks" not in h.observe("CW"),"CT_SECRECY")
            op,args = h.candidates("CW")[0]
            h.submit("cargo",2,"CW",op,args)
            require(h.state["lost"]==str(min(range(len(pair)),key=lambda j:args.index(pair[j])))
                    and len(h.state["trucks"])==1,"CT_CHOICE")
            stats["loss"] += 1
        fee = b["cost"] if mode=="truck" else 0
        expected_paid = 1+v["approach"]+b["cost"]
        if mode=="truck" and alive and phase!="UNRESOLVED":
            h.submit("retire",h.version,"CW","LEAVE",[])
            expected_paid += b["extra"]
            stats["retired"] += 1
        s = h.state
        cp = h.checkpoint()
        require(s["remaining"]==t["remaining"]-fee and int(s["spent"])==expected_paid
                and s["phase"]==("UNRESOLVED" if phase=="UNRESOLVED" else "DONE")
                and engine.restore(cp,expected=digest(cp)).state==s,"CT_REPLAY")
        logs.append([i,parent,cp])
        stats.update(contacts=1,commands=h.version+int(parent is not None),
                     draws=cp["record"]["cursor"],holds=int(phase=="UNRESOLVED"))
    return logs,dict(stats)


def run():
    a,b = [_read("p2-ct/"+k,pin) for k,pin in (("first",_A),("second",_B))]
    require(a["reader"]=="first" and b["reader"]=="second"
            and canonical(a["values"])==canonical(b["values"]),"CT_READINGS")
    r,second = a["values"],b["values"]
    au = _read("p2-au/reader-a",_AU)
    require(au==_read("p2-au/reader-b",_AU)
            and all(r[k]==au[k] for k in ("fatal","allowance","cost"))
            and au["fraction"]==r["divisor"] and r["truck"]==au["limits"]["convoy"]
            and all(au["limits"][k]==r[k] for k in ("pipe","dump")),"CT_PRIOR")
    v = dict(proof=digest([chart_sources(),_AU,_A,_B]),side="CW",unit="R",date=[7,1],
             prior=[],origin="o",at="d",approach=r["reach"],exit=None,spent=1,mode="move",
             rules=r,major=False,fee="COMMON")
    depots,trucks = _depot(v,second),_cases(v,second)
    runs,stats = _contacts(v,au,second)
    records = [depots,trucks]+runs
    return dict(anchor=digest(records),depots=len(depots),trucks=len(trucks),
                depot_holds=sum(x[6]=="UNRESOLVED" for x in depots),
                truck_holds=sum(x[3]=="UNRESOLVED" for x in trucks),strict_grants=0,**stats),records
