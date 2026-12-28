"""P2-X versioned endpoints. All choices below belong to the DEV runner."""
from copy import deepcopy

from custody import check,digest

# Origin, seed (None continues the W cursor), active side, scenario policy.
CASES = {
    "split": ("fan",1,"AX","split"),
    "shared": ("shared",1,"AX","split"),
    "double": ("yield",1,"AX","stand"),
    "contact": ("contact",None,"CW","stand"),

    "splitCW": ("fan",1,"CW","split"),
    "partial": ("fan",1,"AX","partial"),
    "refuse": ("fan",1,"AX","stand"),
    "east": ("fan",1,"AX","back"),
    "eastCW": ("fan",1,"CW","back"),
    "detail": ("fan",1,"AX","guard"),
    "dead": ("fan",0,"AX","stand guard back"),
    "cost": ("tired",1,"AX","stand"),
    "surrender": ("reverse",1,"AX","stand"),
    "surrenderCW": ("reverse",1,"CW","stand"),
    "counter": ("near",16,"AX","stand back"),
    "flanks": ("wings",1,"AX","partial"),
    "distinct": ("wings",5,"CW","stand"),
    "doubleCW": ("yield",1,"CW","stand back"),
    "escort": ("yield",1,"AX","stand escort"),
    "mixed": ("mixed",1,"AX","split"),
    "second": ("mixed",1,"CW","partial"),
    "rear": ("rear",1,"AX","split"),
    "first": ("pair",1,"AX","split back"),
    "order": ("pair",1,"CW","stand back"),
    "pass": ("hold",None,"AX","skip"),
    "hold": ("hold",None,"AX","stand"),
}


def counter(side,at,toe,cap,morale=0,spent=0):
    guard = cap==1
    large = not guard and 2*toe>=cap
    return dict(side=side,at=at,toe=toe,maximum=cap,cohesion=morale,spent=str(spent),
                cpa=10 if guard else 18,size="battalion" if large else "company",
                stack=int(large),assault=int(not guard),defense=1)


def formation(origin,side):
    other = "AX" if side=="CW" else "CW"
    wings = origin in ("wings","flanks","pair")
    at,to = (("s","w"),("x","u")) if wings else (("x","x"),("e1","n1"))
    if origin in ("fan","near","rear","mixed"):
        at,to = ("w","w"),("x","u")
    n = 14 if origin in ("weak","flanks","near") else 24
    cost = 17 if origin=="tired" else 0
    a = -17 if origin=="reverse" else 0
    d = -17 if origin in ("yield","tired","rear") else 0
    units = {k:counter(side,h,n,30,a,cost) for k,h in zip("az",at)}
    s = dict(units=units,guards={},groups={},owners={},sites={},lots=[],escapes=[],
             pending=[],receipts={},issued={},returned=[],orphaned=[],guard_moves=[],
             initial_toe={},ledger={},rounds=[],index=0,awards=[],opened=[],engaged=[],
             contact=[],eligible=["a","z"],moved=[],stopped=[],walk={})
    for i,(hexid,line,group) in enumerate(zip(to,("bc","jk"),"fp")):
        if origin=="mixed":
            d = -17 if i==1 else 0
        if origin=="pair":
            d = -17 if i==0 else 0
        for k in line:
            units[k] = counter(other,hexid,6,10,d)
        for j,k in enumerate(line if i==0 else line[:1]):
            g = "g"+str(i*2+j+1)
            units[g] = counter(other,hexid,1,1,d)
            s["guards"][g] = dict(donor=k,group=group,assigned=True,voluntary=0)
            s["issued"][g] = k
        if origin=="pair" and i==0:
            for g in s["guards"].values():
                g.update(assigned=False,group="")
            continue
        count = 7-i*3
        s["groups"][group] = dict(at=hexid,initial=count,held=count,phase="SECURE",
                                  guards={k:1 for k in (line if i==0 else line[:1])},spent=0)
        s["owners"][group] = other
        s["sites"][hexid] = dict(count=count,standing=count,guards=2-i,camp=count>5)
    if origin in ("shared","tired","reverse","rear"):
        units["post"] = counter(side,at[0],1,1,0,8 if cost else 0)
        s["guards"]["post"] = dict(donor="a",group="",assigned=False,voluntary=0)
        s["issued"]["post"] = "a"
    s["ledger"] = {k:[u["toe"],0,0] for k,u in units.items()}
    s["initial_toe"] = {k:u["toe"] for k,u in units.items() if k not in s["guards"]}
    for parent in s["issued"].values():
        s["initial_toe"][parent] += 1
    return s


def opening(p,key):
    check(type(key) is str and key in CASES,"X_SAMPLE")
    origin,seed,actor,_ = CASES[key]
    doc = p.w_review
    q = {"state":{"layout":deepcopy(p.parent["camps"][0]["state"]["layout"])}}
    if seed is None:
        row, = [r for r in doc["episodes"] if r["id"]==origin]
        check(row["hash"]==digest({k:v for k,v in row.items() if k!="hash"})
              and row["boundary"]=="IV","X_PREFIX")
        receipt,seed,s = row["hash"],row["seed"],deepcopy(row["state"])
    else:
        s = formation(origin,actor)
        receipt = digest([origin,actor,s,q])
    check(not s["pending"],"X_OPEN_INTAKE")
    s["eligible"] = sorted(k for k,u in s["units"].items() if u["side"]==actor and k not in s["guards"])
    s["guard_moves"] = []
    s.update(report={},plan=[],resolved=[],paid={},fallen={},offset=len(s["rounds"]))
    base = dict(id=key,origin=origin,seed=seed,active=actor,graph=p.dp.graph.hash,
                profile="DEV-LAND-MULTI-GUARD",parent="b5fe5a581941c8d12e337ebed659a32be1c70e6f2af171be37c9bad29714b2b4",receipt=receipt,initial=digest(s))
    return base,s,q,actor
