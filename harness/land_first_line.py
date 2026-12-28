"""DY. Account for every listed truck exactly once at the chosen opening sites."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_siting import archive,sources
from land import engine,first_line as m
from land.kernel import SIDES,canonical,digest,integer,require

_DX="2df19c89aca0af10eba3043a59eedf9af98750770885eb40b419b8c17e50401f"
_DW="341499cd74b16223f8edb0ba7c4e5a8694ef2449df2c6c6643cbdd00fd8e6229"
_BA="07d34eaed30804e39c83f40673f81f00e8f6c32d8c66ee65f085949f0f3c386d"
_PINS={
    "first":"a2dd2fc7fdddbf5a281594c373bb64de5dac3749196e2a3b4626e4b681657a37",
    "second":"279b28fb6472ca7b38da915a6f3969256771b9cba96e1e5d41f3b75b3a7e36ce",
}
_KINDS=("light","medium","heavy")


def _inventory():
    _,_,setup=archive("BA",_BA)[:3]
    cards=setup["first_line"]
    readings=[]
    for reader,pin in _PINS.items():
        data=_read("p2-dy/"+reader,pin)
        require(data["reader"]==reader,"DY_READER")
        readings.append(data["values"])
    a,b=readings
    lines={}
    for i,side in enumerate(SIDES):
        ids=[r for r in setup["order"] if cards[r]["side"]==side]
        facts=b[side]
        require(len(ids)==a["units"][i]==facts["rows"] and a[side]==facts["first"]
                and len(ids)-len(a[side])==facts["unlisted"],"DY_COHORT")
        marked={n:values for n,*values in a[side]}
        require(len(marked)==len(a[side]) and marked.keys()<=set(range(1,len(ids)+1))
                and list(map(sum,zip(*marked.values(),strict=True)))==facts["sum"],"DY_TOTAL")
        for n,key in enumerate(ids,1):
            r=cards[key]
            require(marked.get(n)==r["counts"] and ("UNMARKED" in r["blocked"])==
                    (r["counts"] is None),"DY_INVENTORY")
            lines[key]=dict(side=side,counts=marked.get(n))
    require(lines.keys()==cards.keys(),"DY_LINES")
    return lines


def inputs():
    new,computed,events=archive("DX",_DX)
    starts=archive("DW",_DW)[1]
    lines=_inventory()
    proof=digest([sources(),_DX,_DW,_BA,_PINS])
    setups={}
    for name,item in new.items():
        key=computed[name]["event"]
        cp,proposal=events[key]
        w=starts[name]|dict(army=item["army"])
        plan=item["plan"]
        units=w["army"]["units"]
        by={k:p["row"] for k,p in proposal.items() if k in units}
        require(all(proposal[k]["physical"]==units[k]["physical"] and
                    proposal[k]["main"]==units[k]["at"] and
                    proposal[k]["side"]==units[k]["side"] for k in by)
                and set(proposal)-by.keys()==set(plan["excluded"])
                and cp["record"]["tip"] and not item["stop"]["activated"],"DY_SOURCE")
        faces={k:u["physical"] for k,u in units.items()}
        v=dict(start=w,stop=item["stop"]["seal"],lines=lines,by=by,historical=faces,proof=proof)
        setups[name]=v
    return setups,new


def _audit(v,plan,cp,out):
    stock=Counter()
    direct,command=Counter(),Counter()
    initial=cp["start"]
    root=digest([cp[t] for t in ("profile","domain","seed","start")])
    require(root==cp["record"]["root"] and initial["manifest"]==digest(v)
            and initial["source"]==canonical(v).decode("ascii"),"DY_ROOT")
    orders={s:[] for s in SIDES}
    units=plan["units"]
    sites={r:{units[k]["at"] for k,i in v["by"].items() if i==r} for r in v["lines"]}
    for row,entry in v["lines"].items():
        known={k:[x["at"],plan["roots"][k]] for k,x in units.items()
               if x["side"]==entry["side"] and x["at"] in sites[row]
               and x["physical"]==v["historical"][k]}
        card=initial["cards"][row]
        require(card==dict(entry,sites=sorted(sites[row]),targets=known),"DY_CHOICES")
        if entry["counts"] is not None:
            for kind,n in zip(_KINDS,entry["counts"],strict=True):
                stock[entry["side"],row,kind]=n
    seen=set()
    for i,e in enumerate(cp["record"]["events"]):
        side=e["actor"]
        row,size,k,n=e["args"]
        u=units[k]
        entry=(side,row,size)
        require(e["version"]==i and not e["draws"] and e["before"]==root
                and e["action"]=="attach" and e["id"] not in seen
                and integer(n,1) and stock[entry]>=n and side==u["side"]
                and u["at"] in sites[row] and u["physical"]==v["historical"][k],"DY_RECEIPT")
        seen.add(e["id"])
        stock[entry]-=n
        direct[k,size]+=n
        command[plan["roots"][k],size]+=n
        orders[side].append(e["args"])
        status="OPEN" if any(stock.values()) else "ASSIGNED"
        state=initial|dict(orders=orders,status=status)
        require(e["after"]==digest(state),"DY_AFTER")
        root=digest(e)
    log=cp["record"]
    require(not any(stock.values()) and log["cursor"]==0 and root==log["tip"]
            and digest(state)==log["state"]==out["proof"],"DY_TIP")
    for view,tally in (("recipients",direct),("controllers",command)):
        require(out[view]=={k:[tally[k,t] for t in _KINDS] for k in {t[0] for t in tally}},
                "DY_AGGREGATE")


def _trial(v,plan,seed):
    h=engine.Engine(m.name,m.opening(v,expected=digest(v)),seed)
    for side in (SIDES if seed%2==0 else reversed(SIDES)):
        while ops:=h.candidates(side):
            if seed%2==0:
                chosen=ops[-1]
            else:
                # Prefer the first target and split nontrivial lots with a
                # second target. This rule only selects among legal orders.
                n=ops[-1][1][-1]
                target=ops[0][1][2]
                first=ops[0][1][:2]
                fresh=not any(o[:2]==first for o in h.observe(side)["orders"])
                if n>1 and target!=ops[-1][1][2] and fresh:
                    chosen=next(pair for pair in ops if pair[1][2:]==[target,n//2])
                else:
                    chosen=ops[-1]
            op,args=chosen
            h.submit("dy-"+str(h.version),h.version,side,op,args)
    cp=h.checkpoint()
    out=m.summary(cp,expected=digest(cp))
    _audit(v,plan,cp,out)
    require(out["proof"]==digest(h.state)
            and not h.disposition().strict and not h.disposition().ranked,"DY_REPLAY")
    return [cp,out]


def run():
    data,new=inputs()
    records,holds,metrics={},{},{}
    for seed,(name,v) in enumerate(sorted(data.items())):
        plan=new[name]["plan"]
        faces={k:uid if not plan["units"][k]["holds"] else None for k,uid in v["historical"].items()}
        alt=v|dict(historical=faces)
        blocked=m.opening(alt,expected=digest(alt))
        rows=[k for k,x in blocked["cards"].items() if any(x["counts"] or []) and not x["targets"]]
        stopped={blocked["cards"][k]["side"] for k in rows}
        require(rows and blocked["status"]=="HELD" and all(
                bool(next(m.choices(blocked,s),None))==(s not in stopped) for s in SIDES),
                "DY_CLOSED")
        holds[name]=[digest(blocked),sorted(rows)]
        pair=[_trial(v,plan,seed*2+i) for i in range(2)]
        records[name]=pair
        require(pair[0][1]["recipients"]!=pair[1][1]["recipients"],"DY_SPLIT")
        metrics[name]=dict(held=len(rows),orders=[len(cp["record"]["events"]) for cp,_ in pair],
                           recipients=[len(x["recipients"]) for _,x in pair],
                           controllers=[len(x["controllers"]) for _,x in pair])
    all_data=[records,holds]
    lines=data["0A"]["lines"]
    return dict(anchor=digest(all_data),layouts=metrics,lines=len(lines),
                marked=sum(x["counts"] is not None for x in lines.values()),
                orders=sum(sum(x["orders"]) for x in metrics.values()),
                trials=sum(map(len,records.values())),activated=0,strict_grants=0),all_data
