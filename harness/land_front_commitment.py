"""FB. Compare every positive split with the independent opening counter readings."""
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_front_approach import inputs as visits
from land_loadout import _DO
from land_mixed import _read
from land_sheet_distance import _cube,_count
from land_strength import source
from land_siting import archive
from land import engine,front_commitment as m
from land.kernel import SIDES,canonical,digest,require


_FA="bb4be526ae5dbf942b6c408adb3fad50753a4d60f1ba46ab19751d2fbb048311"
_FIRST="66a54674c1708610a478f6ffed5e29979d79b31cecca35eaaeedf2dd63607fed"
_SECOND="a89aadfb46a2712d35a2286c80f45bae752db6a24c54150aa4c73a74528da219"


def terms():
    a=_read("p2-d/cost-A",_FIRST)
    b=_read("p2-d/second",_SECOND)
    cc,_=source()
    require(all(a[k]==val for k,val in b["costs"].items()) and len(b["costs"])==9 and
            b["line"]["divisor"]==cc["factor"] and Fraction(b["probe_fraction"])==Fraction(1,2),
            "FB_TERMS")
    return a,cc


def inputs():
    rates,cc=terms()
    systems=archive("DO",_DO)[0]["index"]
    steps=iter(archive("FA",_FA))
    for tags,v,prices in visits():
        for at,way in sorted(prices):
            old,contact,evidence=next(steps)
            require(old==tags and evidence["proof"]==digest(contact)
                    and evidence["at"]==at and evidence["way"]==way,"FB_SEQUENCE")
            ticket=dict(approach=v,contact=contact,reading=cc,threshold=rates["threshold"],
                        systems=systems,fuel="ASSUMED")
            p=m.bind(ticket,expected=digest(ticket))
            require(canonical(evidence)==canonical(p["entry"]),"FB_ENTRY")
            yield tags,ticket,p
    require(next(steps,None) is None,"FB_MORE")


def _direct(v,p):
    a=v["approach"]
    q=a["source"]["source"]
    marks=q["marks"]["units"]
    books=q["catalog"]["index"]
    formations=q["army"]["units"]
    loads=q["loads"]["units"]
    pitch=a["grid"]["pitch"]
    raw={}
    def rating(k):
        row=loads[k]
        return books[row["nation"]][row["code"]]["printed"][-3]
    for at in p["targets"]:
        members={k for k,t in formations.items() if t["at"]==at}
        guns={k for k in members if loads[k]["targets"]==["GUN"]}
        line=[k for k in members if marks[k]["role"]=="INB"]
        tanks=[k for k in members if marks[k]["role"]=="TKB"]
        require(len(line)==6 and len(tanks)<=1 and len(members)==len(line)+len(tanks)+len(guns)+1
                and len(line)+len(tanks)==p["minimum"][at] and sorted(guns)==p["rear"][at],
                "FB_CENSUS")
        total=sum(int(rating(k).split("/")[-1])*formations[k]["current"] for k in line)
        for k in tanks:
            force,=loads[k]["lots"]
            t=v["systems"][loads[k]["nation"]][force["model"]]["printed"]
            require(t["cw"][6]==t["ax"][6],"FB_PRINT")
            total+=int(t["cw"][6].split("/")[1])*force["qty"]
        raw[at]=total
        helpers=[t for k,t in formations.items() if t["side"]=="CW"
                 and t["at"]==p["entry"]["origin"] and marks[k]["role"]=="ARB"]
        require(len(helpers)==2 and all(_count(_cube(u["at"],pitch),_cube(at,pitch))==2
                for u in helpers),"FB_RANGE")
    who=p["member"]
    return formations[who]["current"],int(rating(who).split("/")[0]),raw


def _verify(v,p,n,rate,defense,parts,r):
    withheld=n-sum(parts)
    kind="PROBE" if withheld>sum(parts) else "ASSAULT"
    failed=[]
    report=r["report"]
    require(r["parts"]==parts and report["kind"]==kind and report["held"]==withheld,"FB_TOTAL")
    scale=v["reading"]["factor"]
    for at,count in zip(p["targets"],parts,strict=True):
        raw=[count*rate,defense[at]]
        rounded=raw if max(raw)<scale else [int(Fraction(x,scale)+Fraction(1,2)) for x in raw]
        delta=rounded[0]-rounded[1]
        if kind=="PROBE" and delta<v["threshold"]:
            failed.append(at)
        require(report["fronts"][at]==dict(toe=count,raw=raw,points=rounded,basic=delta),"FB_BASIC")
    require(report["failed"]==failed and r["status"]==("SHORTFALL" if failed else "BASIC"),
            "FB_CLASS")


def run():
    rows=[]
    counts=Counter()
    for tags,v,p in inputs():
        n,rate,defense=_direct(v,p)
        arity=len(defense)
        plans=[list(t) for t in product(range(1,n+1),repeat=arity) if sum(t)<=n]
        runs=[]
        for i,parts in enumerate(plans):
            h=engine.Engine(m.name,m.opening(p,expected=p["seal"]),29)
            for num,op in enumerate(("BACK","NO_FIRE","STAND")):
                h.submit("a"+str(num),num,"AX",op,[])
            require(h.candidates("CW")==[["PARTS",t] for t in plans],"FB_MENU")
            order=SIDES if i%2==0 else SIDES[::-1]
            for side in order:
                op,args=("PARTS",parts) if side=="CW" else ("DEFEND",[])
                h.submit(side,h.version,side,op,args)
            cp=h.checkpoint()
            r=m._inspect(p,cp,expected=digest(cp))
            _verify(v,p,n,rate,defense,parts,r)
            require(cp["record"]["cursor"]==0 and "parts" not in h.observe("AX")
                    and "report" not in h.observe("CW"),"FB_SECRET")
            counts[r["report"]["kind"]]+=1
            counts[r["status"]]+=1
            counts["pair" if arity==2 else "single"]+=1
            runs.append([cp,r])
        rows.append([tags,v["contact"]["record"]["tip"],runs])
    n=sum(len(x[-1]) for x in rows)
    require(len(rows)==24 and counts["SHORTFALL"]>0 and counts["BASIC"]>0,"FB_VARIANTS")
    return dict(anchor=digest(rows),entries=len(rows),trials=n,commands=5*n,outcomes=dict(counts),
                completed_combats=0,activated=0,strict_grants=0),rows
