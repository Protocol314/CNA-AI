"""DH. Sealed Commonwealth production schedules and discrete destination checks.

Equipment offers are selected before random production under the development
protocol. Only the engine samples dice. The receiver confirms a complete GT
with an ordered split by OS. Extra shipments never enter the production pool.
"""
from collections import Counter
from copy import deepcopy
import json
import re

from . import axis_pool as calendar,schedule,victory
from .kernel import canonical,digest,integer,require,token

name = "DH/cw-pool-v1"
empty_at_start = ("ledger",)
_TRUCK = ("light","medium","heavy")
_KINDS = (*_TRUCK,"infantry")


def _counts(a,keys,lo=1):
    return type(a) is dict and a.keys()<=set(keys) and all(integer(n,lo) for n in a.values())


def _sequence(a,start):
    return type(a) is list and all(integer(n) for n in a) and sorted(a)==list(range(start,start+3))


def _bands(table,truck,last):
    require(type(table) is list and table,"DH_BANDS")
    prev = None
    for item in table:
        require(type(item) is list and len(item)==3 and integer(item[0],1)
                and integer(item[1],item[0]) and item[1]<=last
                and (prev is None or item[0]==prev+1),"DH_PERIOD")
        values = item[2]
        if truck:
            require(type(values) is list and len(values)==6 and all(type(r) is list and len(r)==3
                    and all(integer(n) for n in r) for r in values),"DH_TRUCKS")
        else:
            require(type(values) is list and len(values)==11
                    and all(integer(n) for n in values),"DH_DRAFT")
        prev = item[1]
    require(prev==last and (not truck or table[0][0]==1),"DH_END")


def _check(v):
    require(calendar._keys(v,"proof dates cities lag months truck inf share fixed plans order "
                              "routes extra basis dash") and token(v["proof"])
            and re.fullmatch("[0-9a-f]{64}",v["proof"]) and len(schedule._ids(v["cities"]))==2
            and integer(v["lag"],1) and v["lag"]<111 and integer(v["months"],1)
            and v["months"]*4==v["lag"] and integer(v["share"]) and v["share"]<=100
            and schedule._ids(v["order"])==set(_KINDS) and v["basis"] in ("PLAN","ARRIVE","COMMON")
            and v["dash"] in ("TOTAL","COMMON") and type(v["fixed"]) is dict
            and type(v["plans"]) is dict and type(v["routes"]) is dict
            and type(v["extra"]) is dict and (v["extra"] or v["plans"]),"DH_SOURCE")
    calendar._dates(v["dates"])
    last = 111-v["lag"]
    _bands(v["truck"],True,last)
    _bands(v["inf"],False,last)
    for k,row in v["fixed"].items():
        require(token(k) and k not in _KINDS and type(row) is list and len(row)==5
                and integer(row[0],1) and (row[1] is None or integer(row[1],1))
                and row[2] in ("W","H","M") and integer(row[3],1)
                and integer(row[4],row[3]) and row[4]<=111,"DH_QUOTA")
    for key,menu in v["plans"].items():
        gt = calendar._stamp(key)
        require(gt<=last and type(menu) is dict and len(menu)<=128,"DH_WEEK")
        a,b = v["dates"][gt-1],v["dates"][gt+v["lag"]-1]
        require(a[2]==b[2] and 12*(b[0]-a[0])+b[1]-a[1]==v["months"],"DH_MONTH")
        for code,order in menu.items():
            require(token(code) and order and _counts(order,v["fixed"]),"DH_PACKAGE")
    for key,r in v["routes"].items():
        if calendar._keys(r,"manifest"):
            require(token(key),"DH_KEY")
            _entries(v,set(v["fixed"])|set(_KINDS),r["manifest"])
            continue
        require(token(key) and calendar._keys(r,"city trucks west order priority")
                and r["city"] in v["cities"] and (r["trucks"]=="MAX" or integer(r["trucks"]))
                and _counts(r["west"],v["fixed"],0) and _sequence(r["order"],1)
                and _sequence(r["priority"],0),"DH_ROUTE")
    for k,a in v["extra"].items():
        require(token(k) and type(a) is list and len(a)==4 and a[2] in v["cities"] and a[3]
                and _counts(a[3],set(v["fixed"])|set(_KINDS)),"DH_EXTRA")
        schedule._date(a[:2])


def _quota(v,used,book,gt,order):
    reason = ""
    for k,n in order.items():
        size,rate,period,first,last = v["fixed"][k]
        require(first<=gt<=last and used.get(k,0)+n<=size,"DH_AVAILABLE")
        if rate is None and v["dash"]=="COMMON":
            reason = "UNRESOLVED_DH_RATE"
        if rate is not None:
            b = calendar._bucket(v["dates"],gt,period)
            prior = sum(item.get(k,0) for t,item in book.items()
                        if calendar._bucket(v["dates"],int(t),period)==b)
            require(prior+n<=rate,"DH_RATE")
    return reason


def _row(table,g):
    return next((r for a,b,r in table if a<=g<=b),None)


def _produce(v,gt,roll):
    dates = {"PLAN":[gt],"ARRIVE":[gt+v["lag"]],"COMMON":[gt,gt+v["lag"]]}[v["basis"]]
    covered = [(_row(v["truck"],t),_row(v["inf"],t)) for t in dates]
    if any(trucks is None or infantry is None and t>=v["inf"][0][0]
           for t,(trucks,infantry) in zip(dates,covered,strict=True)):
        return "UNRESOLVED_DH_TABLE",{}
    if len({inf is None for _,inf in covered})>1:
        return "UNRESOLVED_DH_DRAW",{}
    indices = {}
    for key in v["order"]:
        if key=="infantry":
            if covered[0][1] is not None:
                indices[key]=roll(6)+roll(6)-2
        else:
            indices[key]=roll(6)-1
    outcomes = []
    for trucks,infantry in covered:
        result = {k:trucks[indices[k]][i] for i,k in enumerate(_TRUCK)}
        if infantry is not None:
            result["infantry"]=infantry[indices["infantry"]]
        outcomes.append({k:n for k,n in result.items() if n})
    if outcomes[0]!=outcomes[-1]:
        return "UNRESOLVED_DH_DATE",{}
    return "",outcomes[0]


def _entries(v,counts,entries):
    require(type(entries) is list,"DH_ROWS")
    for row in entries:
        require(type(row) is list and len(row)==4 and integer(row[0],1) and row[0]<=3
                and row[1] in v["cities"] and token(row[2]) and row[2] in counts
                and integer(row[3],1),"DH_ROW")


def check_allocation(v,counts,entries):
    """One week of ordinary production. Rows are [OS, city, model, count]."""
    require(_counts(counts,set(v["fixed"])|set(_KINDS)),"DH_COUNTS")
    _entries(v,counts,entries)
    totals,stages,infantry = Counter(),[0,0,0],set()
    port = 0
    for os,city,k,n in entries:
        totals[k]+=n
        stages[os-1]+=n
        if k=="infantry":
            infantry.add(city)
        if k in _TRUCK and city==v["cities"][0]:
            port+=n
    require(totals==counts and max(stages)-min(stages)<=1 and len(infantry)<=1
            and port*100<=v["share"]*sum(totals[k] for k in _TRUCK),"DH_ALLOCATION")


def _route(v,counts,r):
    if "manifest" in r:
        check_allocation(v,counts,r["manifest"])
        return sorted(deepcopy(r["manifest"]))
    west,east = v["cities"]
    amounts = r["west"].copy()
    trucks = sum(counts.get(k,0) for k in _TRUCK)
    cap = trucks*v["share"]//100
    requested = cap if r["trucks"]=="MAX" else r["trucks"]
    require(requested<=cap and all(n<=counts.get(k,0) for k,n in amounts.items()),"DH_DESTINATION")
    for i in r["priority"]:
        k = _TRUCK[i]
        amounts[k]=min(counts.get(k,0),requested)
        requested-=amounts[k]
    amounts["infantry"]=counts.get("infantry",0) if r["city"]==west else 0
    entries = []
    position = 0
    for k,total in sorted(counts.items()):
        left = amounts.get(k,0)
        for city,n in ((west,left),(east,total-left)):
            each,extra = divmod(n,3)
            for i in range(3):
                os = r["order"][(i+position)%3]
                if each or i<extra:
                    entries.append([os,city,k,each+int(i<extra)])
            position = (position+extra)%3
    check_allocation(v,counts,entries)
    return sorted(entries)


def _routes(s):
    for code,r in sorted(s["plan"]["routes"].items()):
        try:
            entries = _route(s["plan"],s["current"],r)
        except ValueError:
            continue
        yield code,entries


def _advance(s):
    v = s["plan"]
    events = [(int(k),"PLAN") for k in v["plans"] if k not in s["book"]]
    events.extend((int(k),"ARRIVE") for k in s["pending"])
    events.extend((a[0],"ARRIVE") for k,a in v["extra"].items() if k not in s["extra"])
    if not events:
        s["phase"]="DONE"
        return
    gt,phase = min(events,key=lambda r:(r[0],r[1]!="PLAN"))
    require(gt>=s["gt"],"DH_REVERSE")
    s.update(gt=gt,phase=phase)


def opening(v,*,expected):
    require(digest(v)==expected,"DH_PIN")
    v = json.loads(canonical(v))
    try:
        _check(v)
        s = dict(plan=v,pin=expected,phase="",gt=1,book={},used={},current={},pending={},
                 delivered={},extra={},ledger=[],reason="")
        _advance(s)
        return s
    except (KeyError,TypeError,IndexError,AttributeError) as exc:
        raise ValueError("DH_SCHEMA") from exc


def choices(s,actor):
    if actor!="CW":
        return
    if s["phase"]=="PLAN":
        v,gt = s["plan"],s["gt"]
        for key,order in sorted(v["plans"][str(gt)].items()):
            try:
                _quota(v,s["used"],s["book"],gt,order)
            except ValueError:
                continue
            yield "ORDER",[key]
        yield "ORDER",[]
    elif s["phase"]=="DIVIDE":
        for code,_ in _routes(s):
            yield "SPLIT",[code]
    elif s["phase"]=="BLOCK":
        yield "HOLD",[]
    elif s["phase"]=="ARRIVE":
        yield "CONFIRM",[]


def _step(s,actor,op,a,roll):
    v,gt,phase = s["plan"],s["gt"],s["phase"]
    require(actor=="CW" and type(a) is list,"DH_TURN")
    issue = ""
    draws = []
    def die(n):
        d = roll(n)
        require(integer(d,1) and d<=n,"DH_DIE")
        draws.append(d)
        return d
    if phase=="PLAN":
        menu = v["plans"][str(gt)]
        require(op=="ORDER" and (not a or len(a)==1 and token(a[0]) and a[0] in menu),"DH_SELECT")
        order = menu[a[0]].copy() if a else {}
        issue = _quota(v,s["used"],s["book"],gt,order)
        if not issue:
            issue,generated = _produce(v,gt,die)
        if not issue:
            s["book"][str(gt)]=order
            s["current"]=order|generated
            for k,n in s["current"].items():
                s["used"][k]=s["used"].get(k,0)+n
            s["phase"]="DIVIDE" if next(_routes(s),None) else "BLOCK"
    elif phase=="DIVIDE":
        require(op=="SPLIT" and len(a)==1 and token(a[0]) and a[0] in v["routes"],"DH_SPLIT")
        due = str(gt+v["lag"])
        require(due not in s["pending"] and due not in s["delivered"],"DH_TWICE")
        s["pending"][due]=_route(v,s["current"],v["routes"][a[0]])
        s["current"]={}
        _advance(s)
    elif phase=="ARRIVE":
        require(op=="CONFIRM" and not a,"DH_CONFIRM")
        if str(gt) in s["pending"]:
            s["delivered"][str(gt)]=s["pending"].pop(str(gt))
        s["extra"].update({k:b for k,b in v["extra"].items() if b[0]==gt})
        _advance(s)
    else:
        require(phase=="BLOCK" and op=="HOLD" and not a,"DH_STOP")
        issue = "UNRESOLVED_DH_ALLOCATION"
    if issue:
        s.update(reason=issue,phase="UNRESOLVED")
    s["ledger"].append([actor,op,a.copy(),draws])


def apply(s,actor,op,args,roll):
    _step(s,actor,op,args,roll)


def validate(s):
    try:
        require(type(s["ledger"]) is list,"DH_EVENTS")
        revised = opening(s["plan"],expected=s["pin"])
        for row in s["ledger"]:
            require(type(row) is list and len(row)==4 and type(row[3]) is list,"DH_RECORD")
            draws = iter(row[3])
            _step(revised,*row[:3],lambda _:next(draws))
        require(canonical(revised)==canonical(s),"DH_REPLAY")
        counts = Counter(s["current"])
        for entries in (*s["pending"].values(),*s["delivered"].values()):
            for _,_,k,n in entries:
                counts[k]+=n
        require(counts==s["used"],"DH_BALANCE")
    except (TypeError,AttributeError,KeyError,IndexError,StopIteration) as exc:
        raise ValueError("DH_STATE") from exc


def observe(s,actor):
    if actor!="CW":
        return {}
    view = {k:s[k] for k in ("gt","phase","reason","used","current","pending","delivered","extra")}
    if s["phase"]=="PLAN":
        view["offers"]=s["plan"]["plans"][str(s["gt"])]
    if s["phase"]=="DIVIDE":
        view["routes"]=dict(_routes(s))
    return deepcopy(view)


def release(bundle,*,expected):
    from .engine import restore
    game = restore(bundle,expected=expected)
    s = game.state
    require(bundle["domain"]==name and s["phase"]=="DONE","DH_INCOMPLETE")
    v = s["plan"]
    pools = {k:["CW","equipment",row[0],s["used"].get(k,0)] for k,row in v["fixed"].items()}
    for k in _KINDS:
        n = s["used"].get(k,0)
        pools[k]=["CW","truck" if k in _TRUCK else "infantry",n,n]
    points = victory._production(pools)["CW"]
    return dict(proof=expected,strict=False,ranked=False,pools=pools,points=points,
                arrivals=s["delivered"],extra=s["extra"])
