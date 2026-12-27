"""DG. Reserve Axis replacement points, then reconcile verified cargo receipts.

The calendar covers the full campaign. A sealed subset of planning windows
and mutually exclusive manifests defines the experiment. A missing window
has no new requests. No shipping, combat, port or recipient is simulated.
"""
from collections import Counter
from copy import deepcopy
import json
import re

from . import schedule,season_clock,victory
from .kernel import canonical,digest,integer,require,token

name = "DG/axis-pool-v1"
empty_at_start = ("ledger",)
_KINDS = ("infantry","recon","armor","aa","gun","at","truck","equipment")


def _keys(x,fields):
    return type(x) is dict and x.keys()==set(fields.split())


def _stamp(key):
    require(token(key) and key.isascii() and key.isdecimal()
            and 1<=int(key)<=111 and key==str(int(key)),"DG_GT")
    return int(key)


def _dates(rows):
    require(type(rows) is list and len(rows)==111,"DG_CALENDAR")
    previous = None
    for d in rows:
        require(type(d) is list and len(d)==3 and integer(d[0],1),"DG_WEEK")
        ordinal = 48*d[0]+season_clock._week(*d[1:])
        require(previous is None or previous+1==ordinal,"DG_SEQUENCE")
        previous = ordinal


def _pools(pools):
    require(type(pools) is dict and 0<len(pools)<=256,"DG_TABLE")
    for key,row in pools.items():
        require(token(key) and type(row) is list and len(row)==4 and row[0] in _KINDS
                and integer(row[1],1) and integer(row[2],1) and type(row[3]) is list
                and row[3],"DG_ITEM")
        end,ceiling,local = 0,0,None
        for span in row[3]:
            require(type(span) is list and len(span)==5 and all(integer(n,1) for n in span[:3])
                    and span[0]<=span[1]<=111 and span[3] in ("W","M","H","L")
                    and integer(span[4],1) and ceiling<=span[4]<=row[1]
                    and (not end or end+1==span[0]) and (local is None or local==(span[3]=="L")),
                    "DG_SEGMENT")
            end,ceiling,local = span[1],span[4],span[3]=="L"
        require(ceiling==row[1],"DG_TOTAL")


def _local(v,model):
    return v["pools"][model][3][0][3]=="L"


def _line(a):
    return type(a) is list and len(a)==2 and all(integer(x) for x in a)


def _check(v):
    require(_keys(v,"proof dates pools lag window lead basis authority plans shipping arrivals")
            and token(v["proof"]) and re.fullmatch("[a-f0-9]{64}",v["proof"])
            and integer(v["lag"],2) and v["lag"]<111
            and v["window"] in ("COMMON","SCHEDULE","ARRIVAL")
            and v["basis"] in ("COMMON","PLAN","ARRIVE")
            and v["lead"] in ("COMMON","FIXED","MINIMUM")
            and v["authority"] in ("COMMON","TABLE") and type(v["plans"]) is dict and v["plans"]
            and type(v["arrivals"]) is type(v["shipping"]) is dict,"DG_MANIFEST")
    _dates(v["dates"])
    _pools(v["pools"])
    known = {}
    for key,menu in v["plans"].items():
        _stamp(key)
        require(type(menu) is dict and len(menu)<=128,"DG_OPTIONS")
        for code,batch in menu.items():
            require(token(code) and type(batch) is list and 0<len(batch)<=256,"DG_BATCH")
            for line in batch:
                require(type(line) is list and len(line)==4 and token(line[0]) and line[0] not in known
                        and token(line[1]) and line[1] in v["pools"] and integer(line[2],1),"DG_LOT")
                schedule._date(line[3])
                known[line[0]]=line
    for gt,value in v["shipping"].items():
        require(_stamp(gt)>v["lag"] and _line(value),"DG_SHIPMENT")
    for k,value in v["arrivals"].items():
        require(k in known and not _local(v,known[k][1]) and _line(value)
                and sum(value)==known[k][2],"DG_OUTCOME")


def _bucket(dates,gt,period):
    year,month,week = dates[gt-1]
    if period=="M":
        return period,year,month
    if period=="H":
        return period,year,month,(week-1)//2
    return "W",gt


def _limits(v,orders):
    """Apply the early cumulative allowance at plan time in both readings."""
    cumulative = Counter()
    incomplete = False
    buckets = (Counter(),Counter())
    bounds = ({},{})
    for model,count,gt,date in sorted(orders.values(),key=lambda p:p[2]):
        active = next((s for s in v["pools"][model][3] if s[0]<=gt<=s[1]),None)
        require(active is not None,"DG_EARLY")
        _,_,_,period,total = active
        cumulative[model]+=count
        require(cumulative[model]<=total,"DG_DEPLETED")
        # Printed start/end dates are planning dates. Shift the entire
        # timetable by the nominal lag when consulting it for delivery.
        # Early bookings share that week's limit with ordinary bookings.
        aligned = date[0] if period=="L" else date[0]-v["lag"]
        delivery = next((s for s in v["pools"][model][3] if s[0]<=aligned<=s[1]),None)
        if delivery is None:
            incomplete = True
        for i,week in enumerate((gt,date[0])):
            if i and delivery is None:
                continue
            rate,period = (active if i==0 else delivery)[2:4]
            k = model,_bucket(v["dates"],week,period)
            buckets[i][k]+=count
            bounds[i][k]=min(rate,bounds[i].get(k,rate))
    a,b = [all(book[k]<=cap for k,cap in ceiling.items())
           for book,ceiling in zip(buckets,bounds,strict=True)]
    if incomplete:
        require(a if v["basis"]=="PLAN" else b if v["basis"]=="ARRIVE" else a or b,"DG_RATE")
        return "UNRESOLVED_DG_DELIVERY_DATE"
    if a!=b and v["basis"]=="COMMON":
        return "UNRESOLVED_DG_PERIOD"
    require(b if v["basis"]=="ARRIVE" else a,"DG_RATE")
    return ""


def _reserve(v,prior,gt,batch):
    proposed = prior.copy()
    issue = "" if v["authority"]=="TABLE" else "UNRESOLVED_DG_TYPES"
    for k,model,count,date in batch:
        require(k not in proposed,"DG_REPEATED")
        gap = date[0]-gt
        if _local(v,model):
            require(gap==0,"DG_LOCAL")
        else:
            require(gap>=v["lag"],"DG_DELAY")
            if v["window"]=="COMMON":
                issue = issue or "UNRESOLVED_DG_WINDOW"
            if gap>v["lag"]:
                require(v["lead"]!="FIXED","DG_DELAY")
                if v["lead"]=="COMMON":
                    issue = issue or "UNRESOLVED_DG_LEAD"
        proposed[k]=[model,count,gt,date]
    period = _limits(v,proposed)
    return issue or period,proposed


def _advance(s):
    v = s["plan"]
    plan_order = 2 if v["window"]=="ARRIVAL" else 0
    candidates = [(int(k),1,plan_order,"PLAN") for k in v["plans"] if k not in s["selected"]]
    for k,(model,_,_,date) in s["orders"].items():
        if k in s["delivered"]:
            continue
        gt,os = date
        if not _local(v,model) and str(gt) not in s["space"]:
            candidates.append((gt-1,1,1,"SPACE"))
        else:
            candidates.append((gt,os,3,"ARRIVAL"))
    if not candidates:
        s["phase"]="DONE"
        return
    gt,os,_,phase = min(candidates)
    require(s["clock"]<=[gt,os],"DG_REVERSE")
    s.update(phase=phase,clock=[gt,os])


def opening(v,*,expected):
    require(digest(v)==expected,"DG_PIN")
    v = json.loads(canonical(v))
    try:
        _check(v)
        s = dict(pin=expected,plan=v,phase="",reason="",clock=[1,1],orders={},space={},
                 selected={},delivered={},ledger=[])
        _advance(s)
        return s
    except (KeyError,AttributeError,IndexError,TypeError) as exc:
        raise ValueError("DG_SCHEMA") from exc


def _menu(s):
    return s["plan"]["plans"][str(s["clock"][0])]


def choices(s,actor):
    if actor!="AX":
        return
    if s["phase"]=="PLAN":
        for code,batch in sorted(_menu(s).items()):
            try:
                _reserve(s["plan"],s["orders"],s["clock"][0],batch)
            except ValueError:
                continue
            yield "BOOK",[code]
        yield "PASS",[]
    elif s["phase"] in ("SPACE","ARRIVAL"):
        yield "CONFIRM",[]


def _space(s):
    v = s["plan"]
    due = s["clock"][0]+1
    shipping = v["shipping"].get(str(due))
    if shipping is None:
        return "UNRESOLVED_DG_SPACE"
    total,requested = shipping
    required = sum(v["pools"][model][2]*n for model,n,_,date in s["orders"].values()
                   if date[0]==due and not _local(v,model))
    if required>total:
        return "UNRESOLVED_DG_CAPACITY"
    supplies = min(requested,total-required)
    s["space"][str(due)]=[required,supplies,total-required-supplies]
    return ""


def _arrival(s):
    v = s["plan"]
    delivery = {}
    for k,(model,n,_,date) in sorted(s["orders"].items()):
        if date!=s["clock"]:
            continue
        require(k not in s["delivered"],"DG_RECEIVED")
        if _local(v,model):
            delivery[k]=[n,0]
        else:
            require(str(date[0]) in s["space"],"DG_NOT_SCHEDULED")
            if k not in v["arrivals"]:
                return "UNRESOLVED_DG_ARRIVAL"
            delivery[k]=v["arrivals"][k].copy()
    require(delivery,"DG_EMPTY")
    s["delivered"].update(delivery)
    return ""


def _step(s,actor,op,a):
    phase,v = s["phase"],s["plan"]
    require(actor=="AX" and type(a) is list,"DG_TURN")
    issue = ""
    if phase=="PLAN":
        gt = s["clock"][0]
        if op=="PASS":
            require(not a,"DG_SKIP")
            s["selected"][str(gt)]=None
        else:
            require(op=="BOOK" and len(a)==1 and token(a[0]) and a[0] in _menu(s),"DG_SELECTION")
            issue,orders = _reserve(v,s["orders"],gt,_menu(s)[a[0]])
            if not issue:
                s["orders"]=orders
                s["selected"][str(gt)]=a[0]
    else:
        require(phase in ("SPACE","ARRIVAL") and op=="CONFIRM" and not a,"DG_CONFIRM")
        issue = _space(s) if phase=="SPACE" else _arrival(s)
    if issue:
        s.update(reason=issue,phase="UNRESOLVED")
    else:
        _advance(s)
    s["ledger"].append([actor,op,a.copy()])


def apply(s,actor,op,args,roll):
    _step(s,actor,op,args)


def validate(s):
    try:
        require(type(s["ledger"]) is list,"DG_LOG")
        check = opening(s["plan"],expected=s["pin"])
        for record in s["ledger"]:
            require(type(record) is list and len(record)==3,"DG_EVENT")
            _step(check,*record)
        require(canonical(check)==canonical(s),"DG_REPLAY")
        require(all(sum(rec)==s["orders"][k][1] for k,rec in s["delivered"].items())
                and (s["phase"]!="DONE" or s["orders"].keys()==s["delivered"].keys()),"DG_BALANCE")
    except (KeyError,AttributeError,IndexError,TypeError) as exc:
        raise ValueError("DG_STATE") from exc


def observe(s,actor):
    if actor!="AX":
        return {}
    view = {k:s[k] for k in ("phase","reason","clock","orders","space","delivered")}
    view["offers"]=_menu(s) if s["phase"]=="PLAN" else {}
    view["pools"]=s["plan"]["pools"]
    return deepcopy(view)


def release(bundle,*,expected,loss="COMMON"):
    from .engine import restore
    game = restore(bundle,expected=expected)
    s = game.state
    require(bundle["domain"]==name and s["phase"]=="DONE" and loss in ("COMMON","SENT","LANDED"),
            "DG_INCOMPLETE")
    v = s["plan"]
    sent,landed = Counter(),Counter()
    lost,pending = {},{}
    for k,(model,count,_,date) in sorted(s["orders"].items()):
        received,missing = s["delivered"][k]
        sent[model]+=count
        landed[model]+=received
        if missing:
            lost[k]=missing
        if received:
            source = "LOCAL" if _local(v,model) else "SEA"
            pending[k]=[model,received,date,source]

    def summary(used):
        return {k:["AX",row[0],row[1],used[k]] for k,row in v["pools"].items()}
    a,b = summary(sent),summary(landed)
    left,right = victory._production(a)["AX"],victory._production(b)["AX"]
    reason = ""
    inputs,points = (b,right) if loss=="LANDED" else (a,left)
    if loss=="COMMON" and left!=right:
        inputs,points,reason = {},None,"UNRESOLVED_DG_USAGE"
    return dict(proof=expected,strict=False,ranked=False,pending=pending,lost=lost,
                space=s["space"],pools=inputs,points=points,reason=reason,loss=loss)
