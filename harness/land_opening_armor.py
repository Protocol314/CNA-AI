"""EJ. Compare opening choices against the independent scenario and catalog readings."""
from collections import Counter
from itertools import combinations,combinations_with_replacement,product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_first_line import _DW,_DX
from land_mixed import _read
from land_reserve_trucks import _PINS as _EI
from land_siting import archive,sources
from land import engine,opening_armor as m
from land.kernel import SIDES,canonical,digest,require


_DN="2a812f0246b7047eb0303a572ee3734e10ddb1a1585374c071e905d2be3328af"
_DO="129352f8be4fe321ce5f72246d6e2a56b89ade76f80185490d48d593cbbb87e8"
_PINS={
    "first":"ff3dc983c0a648a84466fa7a9155d8d1484c82963cae41a3f80e3e23c3dd0f3e",
    "second":"ebf253e7c441b42d8659d717b6b8e33c8d1a3be51de312aab5da3ad2a3a90267",
    "codes":"943c3eeba365f49ef0001c1bc4f33fa4fe951e460903b1a1b22b0c130d02fc6f",
    "cross":"98f844f3b2c75b29917f885a4470c4d41f149064a3771be468584f9437756e41",
}


def readings():
    entries=[_read("p2-ej/"+k,h) for k,h in _PINS.items()]
    require([r["reader"] for r in entries]==list(_PINS),"EJ_READERS")
    a,b,c,d=[r["values"] for r in entries]
    require(canonical(a)==canonical(b) and canonical(c)==canonical(d)
            and c["source"]==a["armored"]["code"] and c["profile"]==c["source"].lower(),
            "EJ_CONSENSUS")
    return a,c


def inputs():
    src,codes=readings()
    ax,cw=src["armored"],src["broken"]
    geo=_read("p2-ei/geo",_EI["geo"])["values"]
    towns=_read("p2-ei/first",_EI["first"])["values"]
    require(src["city"]==geo["capital"] and cw["city"]==towns["port"]
            and ax["location"] in geo["depots"]["AX"],"EJ_GEOGRAPHY")
    dn=archive("DN",_DN)[0]["index"]["IT"]
    do=archive("DO",_DO)[0]["index"]["CW"]
    profile=dn[codes["profile"]]
    regular=dn[codes["regular"]]
    require(profile["ratings"]["anti"] is None and regular["ratings"]["anti"] is not None and
            all(profile[k]==regular[k] for k in ("role","maximum","cpa")),"EJ_DIFFERENCE")
    tanks={model:do[model] for model in cw["models"]}
    require(all(not x["base"]["unknown"] for x in tanks.values()),"EJ_GAPS")
    w=archive("DW",_DW)[1]
    dx=archive("DX",_DX)[0]
    proof=digest([sources(),_DN,_DO,_DW,_DX,_PINS,_EI])
    return {key:dict(layout=w[key]|dict(army=r["army"]),stop=r["stop"]["seal"],
                     proof=proof,armored=ax,broken=cw,profile=profile,regular=regular,
                     tanks=tanks) for key,r in dx.items()}


def _options(v):
    b=v["broken"]
    cities=b["city"]
    for policy in ("CELL","MODEL","POINT"):
        if policy=="POINT":
            seq=product(*(combinations_with_replacement(cities,n) for n in b["counts"]))
        else:
            seq=[[(x,),(x,)] for x in cities] if policy=="CELL" else product(
                *(([x] for x in cities) for _ in b["models"]))
        for groups in seq:
            orders=[]
            totals=Counter()
            for model,n,cells in zip(b["models"],b["counts"],groups,strict=True):
                for at in cells:
                    totals[at,model]+=n//len(cells)
                    orders.append([model,at])
            yield policy,orders,totals


def _targets(v,state):
    units=v["layout"]["army"]["units"]
    targets=sorted(k for k,u in units.items() if u["side"]=="AX")
    good=[k for k in targets if not units[k]["holds"]]
    menu=dict(state,orders={"AX":[],"CW":[]})
    root={k:k for k in targets}
    for k in targets:
        while parent:=units[root[k]]["attached"]:
            root[k]=parent
    actual=set()
    for op,args in list(m.choices(menu,"AX")):
        if op=="assign":
            menu["orders"]["AX"]=[args]
            actual.update((args[0],k) for action,[k] in m.choices(menu,"AX") if action=="assign")
    require(actual==set(combinations(targets,2)) and state["data"]["fits"],"EJ_RECIPIENTS")
    same=sum(root[a]==root[b] for a,b in actual)
    supported=sum(1 for _ in combinations(good,2))
    return [[],next(pair for pair in sorted(actual) if root[pair[0]]==root[pair[1]]),
            (good[0],good[-1]),next(pair for pair in sorted(actual) if units[pair[0]]["holds"])],dict(
            units=len(targets),clear=len(good),pairs=len(actual),no_holds=supported,same_parent=same)


def _case(v,state,who,orders,counts,seed):
    h=engine.Engine(m.name,state,seed)
    for side in SIDES if seed%2 else reversed(SIDES):
        seq=orders if side=="CW" else [[k] for k in who] or [[]]
        for args in seq:
            op="station" if side=="CW" else "assign" if args else "reserve"
            h.submit("e"+str(h.version),h.version,side,op,args)
    cp=h.checkpoint()
    r=m.release(cp,expected=digest(cp))
    units=v["layout"]["army"]["units"]
    ax=v["armored"]
    require(not any(h.candidates(s) for s in SIDES) and not cp["record"]["cursor"]
            and r["stop"]==v["stop"] and r["manifest"]==digest(v)
            and set(r["attached"])==set(who) and (r["reserve"] is None)==bool(who)
            and not r["activated"],"EJ_DISPOSITION")
    if who:
        for k,item in r["attached"].items():
            require(item["at"]==units[k]["at"] and item["physical"]==units[k]["physical"]
                    and item["pending"]==bool(units[k]["holds"]) and item["qty"]==1
                    and item["code"]==ax["code"].lower(),"EJ_ASSIGNMENT")
    else:
        row=r["reserve"]
        rate=v["layout"]["army"]["weights"]["supply"][0]
        require(row["at"]==ax["location"] and row["trained"] and row["fueled"]
                and row["qty"]==ax["quantity"] and row["weight"]==1+(row["qty"]-1)//rate,
                "EJ_POOL")
    require({(k,t):n for k,b in r["broken"].items() for t,n in b.items()}==counts,"EJ_GARAGE")
    return [cp,r]


def run():
    packets=inputs()
    records=[]
    comparisons={}
    cases=Counter()
    commands=0
    for name,v in sorted(packets.items()):
        cache={}
        for i,(policy,orders,counts) in enumerate(_options(v)):
            u=v|dict(policy=policy)
            if policy not in cache:
                cache[policy]=m.opening(u,expected=digest(u))
            if not i:
                samples,comparisons[name]=_targets(v,cache[policy])
            cp,r=_case(u,cache[policy],samples[i%len(samples)],orders,counts,i)
            commands+=len(cp["record"]["events"])
            records.append([name,i,cp,r])
            cases[policy]+=1
    require(len(packets)==4 and len({digest(a) for a in comparisons.values()})==1,"EJ_LAYOUTS")
    return dict(anchor=digest(records),cases=dict(cases),orders=commands,layouts=len(packets),
                per_layout=next(iter(comparisons.values())),activated=0,strict_grants=0),records
