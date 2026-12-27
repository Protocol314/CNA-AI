"""DK. Audit Axis rail capacity at a sequence of convoy windows.

Only authenticated expenditure receipts can activate rolling stock. Crossing
and repair reports are exogenous. A permit reserves personnel space, without
asserting the movement, production or supply of any individual counter.
"""
from collections import Counter
from copy import deepcopy
import json
import re

from . import axis_pool as calendar,rail,schedule
from .kernel import SIDES,canonical,digest,integer,require,token

name = "DK/rolling-stock-v1"
empty_at_start = ("ledger",)
_FIELDS = "proof dates line track control limits deliveries windows edition ceiling direction west route"
_RATES = "minimum stores fuel rate unit sp cargo"
_WINDOW = "date water events hostile zones combat offers"


def _pin(p):
    return token(p) and re.fullmatch("[0-9a-f]{64}",p)


def _time(t):
    schedule._date(t)
    return 3*t[0]+t[1]


def _delivery(v,key,date,seen):
    q = v["deliveries"][key]
    limits = v["limits"]
    require(calendar._keys(q,"proof at date stores fuel origin side") and _pin(q["proof"])
            and q["side"]=="AX" and q["origin"]=="EUROPE" and q["at"] in v["line"]
            and _time(q["date"])==_time(date) and integer(q["stores"],1)
            and integer(q["fuel"],1) and q["proof"] not in seen,"DK_RECEIPT")
    n,rem = divmod(q["stores"],limits["stores"])
    require(n and not rem and q["fuel"]==n*limits["fuel"],"DK_DEBIT")
    seen.add(q["proof"])


def _windows(v,tiles):
    prior,months,seen,assigned = None,{},set(),set()
    for w in v["windows"]:
        require(calendar._keys(w,_WINDOW) and schedule._ids(w["combat"])<=
                schedule._ids(w["hostile"])<=tiles and schedule._ids(w["zones"])<=tiles
                and type(w["events"]) is list and type(w["offers"]) is dict,"DK_WINDOW")
        n = _time(w["date"])
        _time(w["water"])
        month = tuple(v["dates"][w["date"][0]-1][:2])
        require((prior is None or prior+1==n) and month==tuple(v["dates"][w["water"][0]-1][:2])
                and months.setdefault(month,w["water"])==w["water"],"DK_ORDER")
        prior = n
        for row in w["events"]:
            require(type(row) is list and len(row)>=2 and all(map(token,row)),"DK_ROW")
            op,k = row[:2]
            if op=="ACTIVATE":
                require(len(row)==2 and k in v["deliveries"] and k not in assigned,"DK_LOT")
                _delivery(v,k,w["date"],seen)
                assigned.add(k)
            else:
                require(k in tiles and ((op=="CROSS" and len(row)==4 and row[2] in SIDES
                        and row[3] in ("COMBAT","SUPPORT")) or
                        (op in ("BREAK","REPAIR") and len(row)==2)),"DK_EVENT")
        for key,loads in w["offers"].items():
            require(token(key) and type(loads) is list and loads and all(type(r) is list
                    and len(r)==3 and r[0] in tiles and r[1] in tiles and r[0]!=r[1]
                    and integer(r[2],1) for r in loads),"DK_LOAD")
    require(assigned==set(v["deliveries"]),"DK_UNPOSTED")


def _check(v):
    require(calendar._keys(v,_FIELDS) and _pin(v["proof"]) and calendar._keys(v["limits"],_RATES)
            and all(integer(n,1) for n in v["limits"].values()) and v["route"]=="ACTIVE"
            and v["edition"] in ("SEP","TEXT","COMMON") and v["west"] in ("CW_ONLY","MIRROR","COMMON")
            and v["ceiling"] in ("FREIGHT","ALL","COMMON")
            and v["direction"] in ("SHARED","EACH","ONE","COMMON")
            and type(v["windows"]) is list and v["windows"]
            and type(v["deliveries"]) is dict,"DK_PLAN")
    calendar._dates(v["dates"])
    tiles = schedule._ids(v["line"])
    require(len(tiles)>=2 and type(v["control"]) is type(v["track"]) is dict
            and v["track"].keys()==v["control"].keys()==tiles and
            all(v["track"][h] in ("intact","damaged","gap") and v["control"][h] in (*SIDES,None)
                and (v["track"][h]!="gap" or v["control"][h] is None) for h in tiles),"DK_LINE")
    _windows(v,tiles)


def _runs(s,closed=(),*,operational=False):
    points = []
    groups = {}
    for h in s["plan"]["line"]:
        if s["control"][h]!="AX" or h in closed or operational and s["track"][h]!="intact":
            points = []
        else:
            points.append(h)
            groups[h]=points
    return groups


def _qualifying(s):
    k = s["plan"]["limits"]["minimum"]
    return {h for h,section in _runs(s).items() if len(section)>=k}


def _cross(s,step,no,date):
    _,tile,side,kind = step
    require(s["track"][tile]!="gap","DK_GAP")
    if kind=="COMBAT":
        s["control"][tile]=side
        good = _qualifying(s)
        if not good:
            for k,n in s["active"].items():
                s["lost"][k]=[date.copy(),no,n]
            s["active"]={}
        elif any(s["plan"]["deliveries"][k]["at"] not in good for k in s["active"]):
            return "UNRESOLVED_DK_ISOLATION"
    return ""


def _events(s,w):
    v = s["plan"]
    for i,event in enumerate(w["events"]):
        op,key = event[:2]
        if op=="ACTIVATE":
            q = v["deliveries"][key]
            at = q["at"]
            if at not in _qualifying(s) or s["track"][at]!="intact" or at in w["hostile"]:
                return "UNRESOLVED_DK_DEPOT"
            require(key not in s["debits"],"DK_DUPLICATE")
            s["active"][key]=q["stores"]//v["limits"]["stores"]
            s["debits"][key]=[q["stores"],q["fuel"]]
        elif op=="CROSS":
            reason = _cross(s,event,i,w["date"])
            if reason:
                return reason
        elif op=="BREAK":
            require(s["track"][key]=="intact","DK_BREAK")
            s["track"][key]="damaged"
        else:
            require(s["control"][key]=="AX" and s["track"][key]=="damaged","DK_REPAIR")
            s["track"][key]="intact"
    require(all(s["control"][h]=="CW" for h in w["combat"]),"DK_COMBAT")
    return ""


def _contrast(value,blocked,issues,label):
    require(value!=blocked,"DK_DENIED")
    if value=="COMMON":
        issues.add("UNRESOLVED_DK_"+label)


def _quote(s,loads):
    v = s["plan"]
    line,limits = v["line"],v["limits"]
    w = v["windows"][s["index"]]
    require(w["water"]!=w["date"],"DK_WATER")
    usable = _runs(s,set(w["zones"]+w["hostile"]),operational=True)
    issues = set()
    _contrast(v["edition"],"TEXT",issues,"EDITION")
    sections,totals = {},{"E":0,"W":0}
    cut = min((line.index(h) for h in w["combat"]),default=len(line))
    for a,b,n in loads:
        direction,_ = rail._travel(line,a,b)
        require(a in usable and usable[a]==usable.get(b)
                and sections.setdefault(direction,usable[a])==usable[a],"DK_PATH")
        totals[direction]+=n
        if max(line.index(a),line.index(b))>cut:
            _contrast(v["west"],"MIRROR",issues,"CUT")
    require(max(totals.values())<=limits["sp"],"DK_SPACE")
    demand = {d:n*limits["unit"] for d,n in totals.items()}
    if max(demand.values())>limits["cargo"]:
        _contrast(v["ceiling"],"ALL",issues,"TONS")
    if min(demand.values())>0:
        _contrast(v["direction"],"ONE",issues,"DIRECTION")
    pools = Counter()
    used = set()
    for d,stretch in sections.items():
        # A lot is counted once per control segment, even with opposite trains.
        lots = tuple(sorted(k for k in s["active"] if v["deliveries"][k]["at"] in stretch))
        used.update(lots)
        cap = sum(s["active"][k] for k in lots)*limits["rate"]
        pools[lots]+=demand[d]
        require(demand[d]<=cap and (v["direction"]!="SHARED" or pools[lots]<=cap),"DK_CAPACITY")
    ticket = dict(date=w["date"].copy(),loads=deepcopy(loads),lots=sorted(used),demand=demand)
    return sorted(issues),ticket


def opening(v,*,expected):
    require(digest(v)==expected,"DK_PIN")
    v = json.loads(canonical(v))
    try:
        _check(v)
        return dict(plan=v,pin=expected,index=0,phase="ADVANCE",control=v["control"].copy(),
                    track=v["track"].copy(),active={},lost={},debits={},permits=[],ledger=[],reasons=[])
    except (KeyError,AttributeError,TypeError,IndexError) as exc:
        raise ValueError("DK_SCHEMA") from exc


def validate_initial(s):
    # Do not offer NEXT for an impossible event stream. Host changes never
    # depend on player reservations. Interpretation stops remain replayable.
    future = deepcopy(s)
    for w in future["plan"]["windows"]:
        if _events(future,w):
            break


def _menu(s):
    for tag,loads in sorted(s["plan"]["windows"][s["index"]]["offers"].items()):
        try:
            _quote(s,loads)
        except ValueError:
            continue
        yield tag,loads


def choices(s,actor):
    if actor!="AX":
        return
    if s["phase"]=="ADVANCE":
        yield "NEXT",[]
    elif s["phase"]=="CONVOY":
        for tag,_ in _menu(s):
            yield "RESERVE",[tag]
        yield "PASS",[]


def _step(s,actor,op,a):
    require(actor=="AX" and type(a) is list and s["phase"] in ("ADVANCE","CONVOY"),"DK_TURN")
    windows = s["plan"]["windows"]
    window = windows[s["index"]]
    if s["phase"]=="ADVANCE":
        require(op=="NEXT" and not a,"DK_NEXT")
        stop = _events(s,window)
        if stop:
            s["reasons"]=[stop]
        else:
            s["phase"]="CONVOY"
    else:
        if op=="RESERVE":
            require(len(a)==1 and token(a[0]) and a[0] in window["offers"],"DK_TAG")
            s["reasons"],ticket = _quote(s,window["offers"][a[0]])
            if not s["reasons"]:
                s["permits"].append(ticket)
        else:
            require(op=="PASS" and not a,"DK_PASS")
        if not s["reasons"]:
            s["index"]+=1
            s["phase"]="DONE" if len(windows)==s["index"] else "ADVANCE"
    if s["reasons"]:
        s["phase"]="UNRESOLVED"
    s["ledger"].append([actor,op,a.copy()])


def apply(s,actor,op,args,roll):
    _step(s,actor,op,args)


def validate(s):
    try:
        check = opening(s["plan"],expected=s["pin"])
        require(type(s["ledger"]) is list,"DK_HISTORY")
        for row in s["ledger"]:
            _step(check,*row)
        require(canonical(s)==canonical(check),"DK_REPLAY")
        require(not s["active"].keys() & s["lost"].keys() and
                s["active"].keys() | s["lost"].keys()==s["debits"].keys(),"DK_CONSERVE")
        for k,(stores,fuel) in s["debits"].items():
            n = s["active"][k] if k in s["active"] else s["lost"][k][2]
            rates = s["plan"]["limits"]
            require(stores==n*rates["stores"] and fuel==n*rates["fuel"],"DK_COUNT")
    except (KeyError,AttributeError,IndexError,TypeError) as exc:
        raise ValueError("DK_STATE") from exc


def observe(s,actor):
    if actor!="AX":
        return {}
    view = {k:s[k] for k in ("phase","active","debits","lost","permits","control","track","reasons")}
    if s["phase"]=="CONVOY":
        view["offers"]=dict(_menu(s))
    if s["phase"]!="DONE":
        view["date"]=s["plan"]["windows"][s["index"]]["date"]
    return deepcopy(view)


def release(bundle,*,expected):
    from .engine import restore
    state = restore(bundle,expected=expected).state
    require(bundle["domain"]==name and state["phase"]=="DONE","DK_UNFINISHED")
    return dict(proof=expected,strict=False,ranked=False,
                **{k:state[k] for k in ("debits","active","lost","permits")})
