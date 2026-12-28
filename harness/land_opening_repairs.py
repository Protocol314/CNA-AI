"""EK. Check full-lot repairs and the counterfactual effect of fortification loss."""
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_opening_armor import readings,_PINS
from land_siting import archive,sources
from land_workshop import _read
from land import engine,opening_repairs as m,workshop
from land.kernel import digest,require


_EJ="a42beaf64c65cd0e8bc599f2d3afd03681236b254ee8184aa7fc3da7089e3236"


def rules():
    raw,_=readings()
    a=_read("p2-ac/repair-A.json","8d798924dab49ba02d4020ce6a166975793484891ac20e7e9fd7b3e59ab0eec7")
    b=_read("p2-ac/repair-B.json","060c5593af86e5226b9d08c1f3313ee403b81260e0a22a87ea6ed3111f38dd6e")
    ext=_read("p2-af/extension-v1.json","e90f6a542d543aeb498332bd2747f400028f9f15f3f22e5fbacd27af7e0f3b72")
    faces=len(a["rows"])
    for j,key in enumerate(a["modes"][1:]):
        base=[r[j+1] for r in a["rows"]]
        require(base==[next(x for end,x in b[key] if die<=end) for die in range(1,faces+1)]
                and base+[r[j] for r in ext["extra"]]==raw["schedules"][key],"EK_ROWS")
        stars=[i for i,x in enumerate(base,1) if x==a["exception"]]
        stars.extend(i for i,row in enumerate(ext["marked"],faces+1) if row[j])
        require(stars==raw["star"][key],"EK_STARS")
    lost=raw["correction"]
    require(lost[:-1]==ext["correction"] and lost[-1]==lost[-2]
            and not raw["damaged"] and raw["exit"]==dict(trained=True,fueled=False),"EK_LOSS")
    r=dict(faces=faces,price=raw["cost"],correction=lost,no_single=a["exception"],
           single_rows={"MAJOR":raw["star"]["MAJOR"]},MAJOR=raw["schedules"]["MAJOR"])
    return r,b,ext,digest([sources(),_PINS,_EJ,r])


def _expected(b,ext,faces,die,qty,lost,policy):
    shift=ext["correction"][min(lost,len(ext["correction"])-1)]
    adjusted=die+shift
    if adjusted<=faces:
        rate=next(val for stop,val in b["MAJOR"] if adjusted<=stop)
        starred=rate==b["ignore"][1]
    else:
        rate=ext["extra"][adjusted-faces-1][-1]
        starred=ext["marked"][adjusted-faces-1][-1]
    blocked=starred if policy=="STARS" else rate==b["ignore"][1]
    full,extra=divmod(qty*rate,100)
    return 0 if blocked and qty==b["ignore"][0] else full+int(bool(extra))


def _matrix(groups,r,b,ext,tag):
    faces=r["faces"]
    effects=[]
    for lost in range(len(r["correction"])):
        outcomes=Counter()
        for handles in product(range(1,faces+1),repeat=len(groups)):
            totals=[]
            for policy in ("STARS","TEXT"):
                marked=r["single_rows"]["MAJOR"] if policy=="STARS" else [
                        i for i,x in enumerate(r["MAJOR"],1) if x==r["no_single"]]
                rules=r|dict(single_rows={"MAJOR":marked})
                s=dict(site=dict(damage=lost),rules=rules,lots=[dict(family="TANK")])
                total=0
                for n,die in zip(groups,handles,strict=True):
                    q=workshop._quote(s,[0],"MAJOR",n,die)
                    expected=_expected(b,ext,faces,die,n,lost,policy)
                    require(expected==q["capacity"],"EK_RATE")
                    total+=expected
                totals.append(total)
            outcomes[tuple(totals)]+=1
        effects.append([tag,lost,[list(k)+[n] for k,n in sorted(outcomes.items())]])
    return effects


def _dice(cp,faces):
    i=0
    accepted=[]
    for e in cp["record"]["events"]:
        drawn=[]
        for x in e["draws"]:
            raw=sha256(f"land/v1/{cp['seed']}/{i}".encode("ascii")).digest()[0]
            ok=raw<256-256%faces
            require(x==dict(index=i,faces=faces,raw=raw,accepted=ok),"EK_RNG")
            if ok:
                drawn.append(1+raw%faces)
            i+=1
        require((len(drawn)==1 and e["draws"][-1]["accepted"]) if e["action"]=="attempt"
                else not e["draws"],"EK_RANDOMNESS")
        accepted.extend(drawn)
    require(i==cp["record"]["cursor"],"EK_CURSOR")
    return accepted


def _case(prior,armor,r,b,ext,proof,seed,lost=0,mode="HOLD"):
    lots=armor["broken"]
    v=dict(rules=r,proof=proof,mode=mode,prior=prior,pin=digest(prior),damage={k:lost for k in lots})
    h=engine.Engine(m.name,m.opening(v,expected=digest(v)),seed)
    while menu:=h.candidates("CW"):
        op,args=menu[-1]
        h.submit("r"+str(h.version),h.version,"CW",op,args)
    cp=h.checkpoint()
    result=m.release(cp,expected=digest(cp))
    require(result["armor"]==armor["seal"] and result["parent"]==v["pin"] and not result["activated"]
            and result["stop"]==armor["stop"] and not h.candidates("AX"),"EK_SOURCE")
    expected={key:dict(group) for key,group in lots.items()}
    dice=_dice(cp,r["faces"])
    spent=Counter()
    for die,row in zip(dice,result["attempts"],strict=True):
        at,k=row["at"],row["model"]
        n=expected[at].pop(k)
        repaired=_expected(b,ext,r["faces"],die,n,lost,mode)
        earned=result["pools"].get(at,{}).get(k,{"qty":0})
        require(row["die"]==die and row["qty"]==n and earned["qty"]==repaired
                and result["remaining"][at][k]==n-repaired
                and (not repaired or earned==dict(qty=repaired,trained=True,assigned=False,fueled=False)),
                "EK_STOCK")
        spent[at]+=n
    w=json.loads(prior["start"]["source"])["layout"]["army"]["weights"]["supply"][0]
    for at,stock in expected.items():
        n=sum(q["qty"] for q in result["pools"].get(at,{}).values())
        require(not stock and result["spent"][at]==[x*spent[at] for x in r["price"]]
                and result["capacity"][at]["weight"]==(n+w-1)//w
                and result["capacity"][at]["fit"],"EK_CHARGE")
    return [cp,result]


def run():
    r,b,ext,proof=rules()
    cases=[]
    matrix=[]
    counts=Counter()
    samples=archive("EJ",_EJ)
    first=samples[0][0]
    for name,i,prior,armor in samples:
        if name==first:
            groups=[n for lot in armor["broken"].values() for n in lot.values()]
            matrix.extend(_matrix(groups,r,b,ext,i))
        cp,out=_case(prior,armor,r,b,ext,proof,i)
        cases.append([name,i,cp,out])
        counts["orders"]+=len(cp["record"]["events"])
        counts["attempts"]+=len(out["attempts"])
        counts["returns"]+=sum(q["capacity"] for q in out["attempts"])
    for _,lost,row in matrix:
        for stars,body,paths in row:
            counts["paths"]+=paths
            if stars!=body:
                require(lost>=2 and stars>body,"EK_DISPUTE")
                counts["different"]+=paths
            if lost==0:
                counts["clean"]+=paths
    require(counts["different"] and len(cases)==48 and len(matrix)==48,"EK_SAMPLE")
    # Same opening, same seeds and draw positions. Only the interpretation changes.
    pairs=[]
    name,i,prior,armor=next(q for q in samples if len(q[3]["broken"])>1 and
                            all(n==1 for g in q[3]["broken"].values() for n in g.values()))
    for seed in range(8):
        x,y=[_case(prior,armor,r,b,ext,proof,seed,2,mode) for mode in ("STARS","TEXT")]
        require(_dice(x[0],r["faces"])==_dice(y[0],r["faces"]) and x[1]["spent"]==y[1]["spent"],
                "EK_ALTERNATIVE")
        counts["changed"]+=int(x[1]["pools"]!=y[1]["pools"])
        pairs.append([name,i,x,y])
    require(counts["changed"] and [counts[k] for k in ("paths","clean","different")]==
            [3168,792,484],"EK_CROSSCHECK")
    counts["pairs"]=len(pairs)
    records=[cases,matrix,pairs]
    return dict(anchor=digest(records),cases=len(cases),**counts,strict_grants=0,activated=0),records
