"""EI. Initial disposition of unassigned convoys after a first-line checkpoint."""
from collections import deque
from copy import deepcopy
from hashlib import sha256
import json

from . import counter_sizes,first_line,initial,site_limits
from .kernel import SIDES,canonical,digest,integer,require,token


name="EI/reserve-trucks-v1"
_ROLES=("CITY","BOX","REGION","MAP","AIR")
_AIR=("AIRFIELD","STRIP","BASIN","ALIGHTING")
_KINDS=first_line._SIZES


def _add(a,b):
    return [x+y for x,y in zip(a,b,strict=True)]


def _counts(q):
    return type(q) is list and len(q)==len(_KINDS) and all(integer(n) for n in q)


def _sites(v,start):
    layout=start["start"]
    index=site_limits.classify(layout["ground"],expected=digest(layout["ground"]))["sites"]
    units=layout["army"]["units"]
    occupants={}
    fighting=set()
    for k,u in units.items():
        at=u["at"]
        require(occupants.setdefault(at,u["side"])==u["side"],"EI_MIXED")
        points=u["current"]
        low=points[0] if type(points) is list else points
        if u["kind"]=="line" and not u["holds"] and integer(low,1):
            fighting.add(at)
    result={}
    names={}
    for at,r in v["sites"].items():
        require(token(at) and at in index and type(r) is dict
                and r.keys()=={"side","region","name","type","depot","facility"}
                and r["side"] in SIDES and occupants.get(at,r["side"])==r["side"]
                and (r["depot"] is None or initial._hash(r["depot"])),"EI_CONTROL")
        q=index[at]
        category,place=r["type"],r["name"]
        require(category in ("CITY","BOX","TOWN","OASIS","OTHER")
                and (category in ("CITY","BOX") and token(place)
                     or category not in ("CITY","BOX") and place is None),"EI_CITY")
        if place:
            owner=(r["side"],category,r["region"],at if q["box"] else None)
            require(names.setdefault(place,owner)==owner,"EI_PLACE")
        if q["box"]:
            require(category=="BOX" and r["side"]=="AX" and r["region"] is None
                    and r["facility"] in ("NONE","AIRFIELD"),"EI_BOX")
        else:
            require(category!="BOX" and token(r["region"]) and q["city"] is (category=="CITY")
                    and q["facility"] is not None and r["facility"]==q["facility"],"EI_INDEX")
        facility=r["facility"] in _AIR
        base=category!="OTHER" or at in fighting or r["depot"] is not None or facility
        result[at]=dict(r,air=facility,supply=base)
    if "inherent" in v:
        d=v["inherent"]
        require(type(d) is dict and d.keys()=={"name","cells","proof"} and token(d["name"])
                and type(d["cells"]) is list and d["cells"] and all(map(token,d["cells"]))
                and initial._hash(d["proof"]),"EI_PERMANENT")
        group=sorted(k for k,q in result.items() if q["name"]==d["name"])
        require(sorted(d["cells"])==group and all(result[k]["side"]=="CW"
                and result[k]["type"]=="CITY" and result[k]["facility"]=="NONE"
                for k in group),"EI_PERMANENT_AREA")
        for k in group:
            result[k]["air"]=True
    return result


def _allowed(site,row):
    if site["side"]!=row["side"]:
        return False
    role=row["role"]
    if role=="AIR":
        return site["air"]
    if not site["supply"]:
        return False
    if role in ("BOX","CITY"):
        return site["type"]==role and row["scope"]==site["name"]
    return site["type"]!="BOX" and (role=="MAP" or site["region"]==row["scope"])


def _compile(v):
    require(type(v) is dict and v.keys()-{"inherent"}=={"prior","pin","proof","sites","rows"}
            and initial._hash(v["proof"]) and initial._hash(v["pin"])
            and type(v["sites"]) is dict and type(v["rows"]) is dict and v["rows"],"EI_PACKET")
    cp=v["prior"]
    first=first_line.summary(cp,expected=v["pin"])
    source=json.loads(cp["start"]["source"])
    units=source["start"]["army"]["units"]
    sites=_sites(v,source)
    rows={}
    origins=set()
    forbidden=set(units)|set(source["lines"])|set(source["start"]["ground"]["sites"])
    for key,row in sorted(v["rows"].items()):
        require(token(key) and key not in forbidden and type(row) is dict
                and row.keys()=={"side","role","scope","counts","ref"} and row["side"] in SIDES
                and row["role"] in _ROLES and _counts(row["counts"]) and any(row["counts"])
                and initial._hash(row["ref"]) and row["ref"] not in origins,"EI_LINE")
        origins.add(row["ref"])
        area=row["scope"]
        require((area is None if row["role"] in ("AIR","MAP") else token(area))
                and (row["role"]!="BOX" or row["side"]=="AX"),"EI_AREA")
        targets=sorted(at for at,r in sites.items() if _allowed(r,row))
        rows[key]=dict(deepcopy(row),targets=targets)
    attached={s:[0,0,0] for s in SIDES}
    for k,n in first["controllers"].items():
        side=units[k]["side"]
        attached[side]=_add(attached[side],n)
    return dict(rows=rows,attached=attached,weights=source["start"]["army"]["weights"],
                first=first["seal"],parent=v["pin"])


def _queue(data,orders,side):
    rows=data["rows"]
    pending=deque([i,t,n] for i,row in sorted(rows.items()) if row["side"]==side
                  for t,n in zip(_KINDS,row["counts"],strict=True) if n)
    for e in orders:
        require(pending and type(e) is list and len(e)==4 and e[:2]==pending[0][:2]
                and token(e[2]) and e[2] in rows[e[0]]["targets"]
                and integer(e[3],1) and e[3] in first_line._amounts(pending[0][2]),"EI_MOVE")
        pending[0][2]-=e[3]
        if not pending[0][2]:
            pending.popleft()
    return pending


def _held(data,side):
    return any(not r["targets"] and r["side"]==side for r in data["rows"].values())


def _phase(s):
    held=False
    more=False
    for side in SIDES:
        orders=s["orders"][side]
        require(type(orders) is list,"EI_ORDERS")
        if _held(s["data"],side):
            require(not orders,"EI_BLOCKED")
            held=True
        if _queue(s["data"],orders,side):
            more=True
    return "HELD" if held else "OPEN" if more else "PLACED"


def opening(v,*,expected):
    require(digest(v)==expected,"EI_PIN")
    data=_compile(v)
    s=dict(data=data,source=canonical(v).decode("ascii"),manifest=expected,seal=digest([expected,data]),
           orders={side:[] for side in SIDES})
    return s|dict(status=_phase(s))


def validate(s):
    require(type(s) is dict and s.keys()=={"data","source","manifest","seal","orders","status"}
            and type(s["data"]) is dict and type(s["orders"]) is dict
            and s["orders"].keys()==set(SIDES) and type(s["source"]) is str and s["source"].isascii()
            and sha256(s["source"].encode()).hexdigest()==s["manifest"]
            and digest([s["manifest"],s["data"]])==s["seal"],"EI_STATE")
    try:
        require(s["status"]==_phase(s),"EI_PHASE")
    except (IndexError,AttributeError,TypeError,KeyError) as exc:
        raise ValueError("EI_INVALID") from exc


def validate_initial(s):
    require(not any(s["orders"].values()) and canonical(s["data"])==
            canonical(_compile(json.loads(s["source"]))),"EI_ROOT")


def observe(s,actor):
    return dict(rows={k:deepcopy(row) for k,row in s["data"]["rows"].items() if row["side"]==actor},
                orders=deepcopy(s["orders"][actor]),attached=s["data"]["attached"][actor].copy())


def choices(s,actor):
    data=s["data"]
    if _held(data,actor):
        return
    pending=_queue(data,s["orders"][actor],actor)
    if pending:
        key,kind,n=pending[0]
        for at in data["rows"][key]["targets"]:
            for count in first_line._amounts(n):
                yield "station",[key,kind,at,count]


def apply(s,actor,op,args,dice):
    require(actor in SIDES and op=="station" and type(args) is list and len(args)==4
            and integer(args[-1],1) and (op,args) in choices(s,actor),"EI_ORDER")
    s["orders"][actor].append(args.copy())
    s["status"]=_phase(s)


def release(cp,*,expected):
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name,"EI_DOMAIN")
    s=engine.restore(cp,expected=expected).state
    data=s["data"]
    require(s["status"]=="PLACED","EI_PARTIAL")
    by={}
    for side in SIDES:
        positions={}
        total=[0,0,0]
        for k,kind,at,count in s["orders"][side]:
            r=positions.setdefault(at,dict(air=[0,0,0],general=[0,0,0]))
            field="air" if data["rows"][k]["role"]=="AIR" else "general"
            r[field][_KINDS.index(kind)]+=count
            total[_KINDS.index(kind)]+=count
        for r in positions.values():
            r["total"]=_add(r["air"],r["general"])
            r["road_halves"]=counter_sizes.auxiliary(data["weights"],sum(r["total"]),0)["road_halves"]
        by[side]=dict(positions=positions,reserve=total,attached=data["attached"][side],
                      combined=_add(data["attached"][side],total))
    output=dict(first=data["first"],parent=data["parent"],manifest=s["manifest"],by=by,
                strict="UNRESOLVED",activated=False)
    return output|dict(seal=digest(output))
