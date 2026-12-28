"""ER. Private comparison of first-line duty choices at the eight EP snapshots."""
from collections import Counter,defaultdict
from fractions import Fraction
from functools import lru_cache
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_siting import archive
from land_opening_ready import inputs as prior
from land_terrain import _tables,_read as table
from land_mixed import _read
from land import engine,opening_lift as m
from land.kernel import SIDES,digest,require


_ANCHOR="60c33638c0d0547f8078fb2dfca8fb07b585cc74d74eb3523e33268e6b551f27"
_PINS={
    "first":"f78a8e3845fb10f7525eac073a6a943141d65b8960df3ea876b9e83666491875",
    "second":"4e9fa96f78a62ed8f1d37a948a108592764f42d01ff73c41d3bf097b651f88ec",
}


def terms():
    a,b=[_read("p2-er/"+k,d)["values"] for k,d in _PINS.items()]
    for i,col in enumerate("LMH"):
        require(b[col]==[[a[t][i] for t in group] for group in
                (("inf","guns","extended"),("foot","art","aa"))]+[a["bulk"][i]],"ER_COL")
    rules,_=_tables()
    cp=table("B","710f27256d3fcac79cf19258258cca11d55593f7398f1abdc2d549fc9da4b20b")["cp"]["rows"]
    require(a["cut"]==rules["nonmotor_max"]==max(n for n,_ in b["steps"])
            and rules["voluntary_factor"]==a["voluntary"]
            and all(n*Fraction(a["voluntary"])==x for n,x in b["steps"])
            and a["collapse"]==b["immobile"]==rules["collapse"]
            and a["detach"]==b["retain"] and a["tie"]==b["example"][1:]+b["example"][:1]
            and cp[-11][1]==0<cp[-9][1],"ER_MATCH")
    r=dict(top=a["cut"],limit=a["voluntary"],seats=list(map(str,a["foot"])),speed=a["inf"],
           cost=cp[-11][1])
    points=a["tie"][:3]
    require(list(m.combinations(r,b["example"][0],points))==[points],"ER_EXAMPLE")
    return r


def inputs():
    rates=terms()
    for (tags,q,_,_),(peer,r) in zip(prior(),archive("EQ",_ANCHOR),strict=True):
        require(tags==peer and r["manifest"]==q["base"]["seal"],"ER_PRIOR")
        v=dict(source=q,review=r["seal"],rates=rates,reserved={},proof=digest([_PINS,tags]))
        yield tags,v


def _options(n,hand,r):
    # Invert by passengers. Independent of the engine's point enumeration.
    light,medium,heavy=map(Fraction,r["seats"])
    for i,j in product(range(n+1),repeat=2):
        remaining=n-i-j
        if remaining<0:
            continue
        for t in range(remaining+1):
            if t*heavy>=remaining and i<=hand[0]*light and j<=hand[1]*medium and t<=hand[2]:
                yield (int(i/light),j,t)


def select(p):
    """Maximum number of whole eligible battalions at this snapshot only.

    Break ties on troops carried, then prefer fewer undecided paces and fewer trucks.
    """
    by=defaultdict(list)
    for k,t in sorted(p["cards"].items()):
        by[t["root"]].append(k)
    plan={}
    states=0
    for root,group in by.items():
        pool=p["pools"][root]
        hand=tuple(x-y for x,y in zip(pool["total"],pool["reserved"]))
        r=p["rates"]
        arms=[]
        for k in group:
            toe=p["cards"][k]["toe"]
            options=list(_options(toe,hand,r))
            require(sorted(options)==list(map(tuple,m.combinations(r,toe,list(hand)))),"ER_MENU")
            arms.append([])
            for z in [(0,0,0)]+options:
                speeds={a for a,b in zip(r["speed"],z) if b}
                score=(int(any(z)),toe if any(z) else 0,-int(len(speeds)>1),-sum(z))
                arms[-1].append((z,score))

        @lru_cache(maxsize=None)
        def visit(index,left):
            if index==len(group):
                return (0,0,0,0),()
            best=None
            for order,score in arms[index]:
                after=tuple(a-b for a,b in zip(left,order))
                if min(after)<0:
                    continue
                child,later=visit(index+1,after)
                candidate=(tuple(a+b for a,b in zip(child,score)),(order,)+later)
                if best is None or candidate>best:
                    best=candidate
            return best

        _,solution=visit(0,hand)
        plan.update(zip(group,solution,strict=True))
        states+=visit.cache_info().currsize
        visit.cache_clear()
    return plan,states


def _compare(v,p,h,solution,counts):
    cp=h.checkpoint()
    out=m.release(cp,expected=digest(cp))
    army=v["source"]["base"]["units"]
    require(not out["activated"] and set(army)==out["orders"].keys()|out["blocked"].keys()
            and len(army)==285 and len(out["orders"])==42 and cp["record"]["cursor"]==0
            and out["review"]==v["review"] and out["source"]==p["seal"],"ER_POPULATION")
    by=defaultdict(list)
    rules=v["rates"]
    for k,o in out["orders"].items():
        a=army[k]
        r=a["controller"]
        require(o["root"]==r and o["toe"]==a["unit"]["current"]
                and o["side"]==army[r]["unit"]["side"] and not a["unit"]["holds"]
                and o["at"]==a["unit"]["at"] and o["spent"]==0
                and o["counts"]==list(solution[k]),"ER_LINK")
        by[r].append(o["counts"])
        if any(o["counts"]):
            speeds=set(s for s,n in zip(rules["speed"],o["counts"]) if n)
            require(o["mode"]=="BOARD" and "FUEL" in o["holds"] and
                    tuple(o["counts"]) in set(_options(o["toe"],o["counts"],rules))
                    and (o["pace"] in speeds if len(speeds)==1 else
                         o["pace"] is None and "MIXED_PACE" in o["holds"]),"ER_RIDE")
            counts[o["side"]+"_BOARD"]+=1
            counts["UNRATED"]+=int(o["pace"] is None)
            counts["MIXED"]+=int(sum(bool(n) for n in o["counts"])>1)
        else:
            require(o["mode"]=="WALK" and not o["holds"] and o["pace"]==
                    v["source"]["loads"]["units"][k]["pace"] and
                    Fraction(o["cap"])==o["pace"]*Fraction(rules["limit"]),"ER_WALK")
            counts[o["side"]+"_WALK"]+=1
            counts["MARKED_ON_FOOT"]+=int(o["printed"])
            counts["ALONE_NO_TRUCK"]+=int(o["alone"] and not any(a["controlled"]))
    for k,t in out["pools"].items():
        for i,qty in enumerate(army[k]["controlled"]):
            require(qty==t["total"][i]==t["left"][i]+t["used"][i]+t["reserved"][i]
                    and t["left"][i]>=0 and t["used"][i]==sum(z[i] for z in by[k]),"ER_SUM")
    return cp,out


def run():
    records=[]
    counts=Counter()
    states=[]
    boarded=[]
    for tags,v in inputs():
        p=m.project(v,expected=digest(v))
        solution,visited=select(p)
        states.append(visited)
        boarded.append(sum(any(z) for z in solution.values()))
        for mode in ("WALK","LIFT"):
            chosen=solution if mode=="LIFT" else {k:(0,0,0) for k in solution}
            h=engine.Engine(m.name,m.opening(p,expected=p["seal"]),0)
            for side in SIDES:
                for k in sorted(t for t,c in p["cards"].items() if c["side"]==side):
                    z=chosen[k]
                    cmd=("BOARD",[k,*z]) if any(z) else ("WALK",[k])
                    h.submit("inf"+str(h.version),h.version,side,*cmd)
            cp,r=_compare(v,p,h,chosen,counts)
            records.append([tags,mode,cp,r])
    require(len(records)==16 and len({x[3]["proof"] for x in records})==16,"ER_COUNT")
    return dict(anchor=digest(records),cases=len(records),orders=sum(len(x[3]["orders"])
                for x in records),counts=dict(counts),maxima=sorted(set(boarded)),states=sum(states),
                activated=0,strict_grants=0),records
