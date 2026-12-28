"""ER. First assignment of lift at organization, with no movement or fuel grant."""
from copy import deepcopy
from fractions import Fraction
import re

from . import initial,opening_ready,site_orders
from .kernel import SIDES,canonical,digest,integer,require,token


name="ER/infantry-lift-v1"


def _vector(a,minimum=0):
    return type(a) is list and len(a)==3 and all(integer(n,minimum) for n in a)


def _rules(r):
    require(type(r) is dict and r.keys()=={"top","limit","speed","seats","cost"}
            and integer(r["top"],1) and _vector(r["speed"],1)
            and integer(r["cost"]) and not r["cost"] and type(r["seats"]) is list
            and len(r["seats"])==3 and all(token(t) and
                re.fullmatch(r"[1-9][0-9]{0,5}(?:/[1-9][0-9]{0,5})?",t)
                for t in r["seats"]+[r["limit"]]),"ER_RATES")
    try:
        small,regular,big=map(Fraction,r["seats"])
        require(small.numerator==1 and regular==1 and big.denominator==1 and big>=1
                and Fraction(r["limit"])>=1,"ER_SEATS")
    except (ZeroDivisionError,ValueError) as exc:
        raise ValueError("ER_RATE") from exc
    return small.denominator,int(big)


def combinations(r,toe,available):
    """Each committed point carries troops. Spare points stay with their owner."""
    light,heavy=_rules(r)
    require(_vector(available) and integer(toe,1) and toe<=64,"ER_QUANTITY")
    for a in range(min(toe,available[0]//light)+1):
        for b in range(min(toe-a,available[1])+1):
            n=toe-a-b
            for c in range((n+heavy-1)//heavy,min(n,available[2])+1):
                yield [a*light,b,c]


def _check_group(p,entry,r):
    u=p["unit"]
    service=p["service"]
    return (entry["role"]=="INB" and not entry["armed"] and not entry["issues"]
            and type(entry["printed_motor"]) is bool and integer(entry["pace"],1)
            and entry["pace"]<=r["top"] and u["kind"]=="line" and u["level"]=="battalion"
            and site_orders._site(u["at"]) and p["extra"] is None and p["grade"]["active"]
            and p["grade"]["shell"] is False and p["grade"]["effective"]=="battalion"
            and integer(u["current"],1) and u["current"]<=64 and u["current"]==u["maximum"]
            and all(service[field] is False for field in ("pure","zero_plus","marked"))
            and (service["motor"] is None or service["motor"] is False) and service["post"] is None)


def _inventory(base):
    fleet=base.get("trucks")
    require(type(fleet) is dict and fleet.keys()==set(SIDES),"ER_FLEET")
    for side,r in fleet.items():
        require(type(r) is dict and r.keys()=={"attached","reserve","combined","positions"}
                and all(_vector(r[k]) for k in ("attached","reserve","combined"))
                and type(r["positions"]) is dict and all(type(t) is dict and
                _vector(t.get("total")) for t in r["positions"].values()),"ER_INVENTORY")
        for i,n in enumerate(r["combined"]):
            assigned=sum(t["controlled"][i] for t in base["units"].values()
                         if t["unit"]["side"]==side)
            reserved=sum(t["total"][i] for t in r["positions"].values())
            require(assigned==r["attached"][i] and reserved==r["reserve"][i]
                    and n==assigned+reserved,"ER_TRANSPORT")


def project(v,*,expected):
    """Host binds the result of EQ and the independently reviewed setup choices."""
    require(digest(v)==expected and type(v) is dict and v.keys()=={
            "source","review","rates","reserved","proof"} and initial._hash(v["proof"]),"ER_INPUT")
    rates=v["rates"]
    _rules(rates)
    eq=opening_ready.screen(v["source"],expected=digest(v["source"]))
    require(eq["seal"]==v["review"] and type(v["reserved"]) is dict
            and v["reserved"].keys()<=eq["roots"].keys(),"ER_REVIEW")
    _inventory(v["source"]["base"])
    base=v["source"]["base"]["units"]
    cards,blocked,pools={},{},{}
    for root,g in eq["roots"].items():
        t=base[root]["controlled"]
        side=base[root]["unit"]["side"]
        w=v["reserved"].get(root,[0,0,0])
        require(_vector(w) and all(x<=y for x,y in zip(w,t)),"ER_RESERVED")
        pools[root]=dict(side=side,total=t,reserved=w,at=g["at"],members=g["members"])
        school=eq["course"] and (root==eq["course"]["root"] or
                                   eq["course"]["teacher"] in g["members"])
        for k in g["members"]:
            p=base[k]
            u=p["unit"]
            e=eq["units"][k]
            require(u["side"]==side and u["at"]==g["at"],"ER_ATTACHMENT")
            if school:
                blocked[k]="SCHOOL"
            elif g["held"]:
                blocked[k]="HELD"
            elif not _check_group(p,e,rates):
                blocked[k]="SCOPE"
            else:
                cards[k]=dict(side=side,root=root,toe=u["current"],foot=e["pace"],
                              printed=e["printed_motor"],at=u["at"],alone=len(g["members"])==1)
    out=deepcopy(dict(proof=expected,review=eq["seal"],manifest=eq["manifest"],rates=rates,
                      cards=cards,blocked=blocked,pools=pools,strict="UNRESOLVED",activated=False))
    return out|dict(seal=digest(out))


def _plan(p):
    require(type(p) is dict and p.keys()=={"proof","review","manifest","rates","cards","blocked",
            "pools","strict","activated","seal"} and opening_ready._sealed(p)
            and p["strict"]=="UNRESOLVED" and p["activated"] is False
            and all(initial._hash(p[t]) for t in ("proof","review","manifest"))
            and all(type(p[t]) is dict and all(map(token,p[t])) for t in ("cards","blocked","pools"))
            and not p["cards"].keys()&p["blocked"].keys()
            and p["pools"].keys()<=p["cards"].keys()|p["blocked"].keys()
            and all(v in ("SCOPE","HELD","SCHOOL") for v in p["blocked"].values()),"ER_SEAL")
    _rules(p["rates"])
    seen=set()
    for g,w in p["pools"].items():
        require(type(w) is dict and w.keys()=={"side","total","reserved","members","at"}
                and w["side"] in SIDES and token(w["at"])
                and type(w["members"]) is list and all(map(token,w["members"]))
                and w["members"]==sorted(set(w["members"])) and g in w["members"]
                and not seen.intersection(w["members"])
                and _vector(w["total"]) and _vector(w["reserved"]) and all(x>=y for x,y in
                zip(w["total"],w["reserved"])),"ER_POOL")
        seen.update(w["members"])
        group=set(w["members"])
        reasons={p["blocked"].get(t) for t in group}
        require(not reasons.intersection(("SCHOOL","HELD")) or len(reasons)==1,"ER_HOLD")
        for k in group.intersection(p["cards"]):
            a=p["cards"][k]
            require(type(a) is dict and a.get("root")==g and a.get("at")==w["at"]
                    and a.get("alone") is (len(group)==1),"ER_LOCATION")
    require(seen==p["cards"].keys()|p["blocked"].keys(),"ER_MEMBERS")
    for k,t in p["cards"].items():
        require(type(t) is dict and t.keys()=={"side","root","toe","foot","printed","at","alone"}
                and token(t["root"]) and t["root"] in p["pools"] and site_orders._site(t["at"])
                and (k in p["pools"])==(k==t["root"]) and type(t["alone"]) is bool
                and (not t["alone"] or k==t["root"]) and type(t["printed"]) is bool
                and integer(t["toe"],1) and t["toe"]<=64 and integer(t["foot"],1)
                and t["foot"]<=p["rates"]["top"] and t["side"]==p["pools"][t["root"]]["side"],
                "ER_CARD")


def opening(plan,*,expected):
    _plan(plan)
    require(expected==plan["seal"],"ER_MANIFEST")
    return dict(plan=deepcopy(plan),orders={},status="OPEN" if plan["cards"] else "FILED")


def _free(p):
    return {g:[x-y for x,y in zip(w["total"],w["reserved"])] for g,w in p["pools"].items()}


def _account(s):
    remaining=_free(s["plan"])
    for item in s["orders"].values():
        stock=remaining[item["root"]]
        for i,n in enumerate(item["counts"]):
            stock[i]-=n
    return remaining


def _receipt(p,k,counts):
    card=p["cards"][k]
    r=p["rates"]
    speeds={speed for speed,count in zip(r["speed"],counts) if count}
    if speeds:
        pace=next(iter(speeds)) if len(speeds)==1 else None
        holds=["FUEL"] if pace else ["FUEL","MIXED_PACE"]
        cap=None
    else:
        pace=card["foot"]
        cap=str(pace*Fraction(r["limit"]))
        holds=[]
    return card|dict(counts=counts.copy(),pace=pace,cap=cap,spent=r["cost"] if speeds else 0,
                     mode="BOARD" if speeds else "WALK",holds=holds)


def validate(s):
    require(type(s) is dict and s.keys()=={"plan","orders","status"},"ER_STATE")
    p=s["plan"]
    _plan(p)
    orders=s["orders"]
    require(type(orders) is dict and orders.keys()<=p["cards"].keys()
            and s["status"]==("FILED" if len(orders)==len(p["cards"]) else "OPEN"),"ER_ORDERS")
    left=_free(p)
    for side in SIDES:
        gap=False
        for k in sorted(k for k,x in p["cards"].items() if x["side"]==side):
            if k not in orders:
                gap=True
                continue
            a=p["cards"][k]
            stock=left[a["root"]]
            x=orders[k]
            require(not gap and type(x) is dict and _vector(x.get("counts")),"ER_GAP")
            counts=x["counts"]
            require((not any(counts) or counts in combinations(p["rates"],a["toe"],stock))
                    and canonical(x)==canonical(_receipt(p,k,counts)),"ER_COST")
            for i,n in enumerate(counts):
                stock[i]-=n


def validate_initial(s):
    require(not s["orders"],"ER_REPLAY_ONLY")


def choices(s,actor):
    p=s["plan"]
    for k in sorted(p["cards"]):
        t=p["cards"][k]
        if t["side"]==actor and k not in s["orders"]:
            yield "WALK",[k]
            for row in combinations(p["rates"],t["toe"],_account(s)[t["root"]]):
                yield "BOARD",[k,*row]
            return


def apply(s,actor,op,args,dice):
    wanted=canonical([op,args])
    require(actor in SIDES and any(wanted==canonical([a,b]) for a,b in choices(s,actor)),
            "ER_ORDER")
    orders=s["orders"]
    p=s["plan"]
    orders[args[0]]=_receipt(p,args[0],args[1:] if op=="BOARD" else [0,0,0])
    if len(orders)==len(p["cards"]):
        s["status"]="FILED"


def _pools(s,actor=None):
    p=s["plan"]
    remaining=_account(s)
    return {g:w|dict(left=remaining[g],used=[x-y-z for x,y,z in
            zip(w["total"],w["reserved"],remaining[g])]) for g,w in p["pools"].items()
            if actor is None or w["side"]==actor}


def observe(s,actor):
    p=s["plan"]
    return deepcopy(dict(cards={k:r for k,r in p["cards"].items() if r["side"]==actor},
                   orders={k:r for k,r in s["orders"].items() if r["side"]==actor},
                   pools=_pools(s,actor),rates=p["rates"]))


def release(cp,*,expected):
    """Private, pinned choice record. No authority to move the group or spend fuel."""
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name,"ER_DOMAIN")
    s=engine.restore(cp,expected=expected).state
    require(s["status"]=="FILED","ER_PARTIAL")
    p=s["plan"]
    r=dict(proof=expected,source=p["seal"],review=p["review"],manifest=p["manifest"],
           pools=_pools(s),orders=s["orders"],blocked=p["blocked"],strict="UNRESOLVED",activated=False)
    return r|dict(seal=digest(r))
