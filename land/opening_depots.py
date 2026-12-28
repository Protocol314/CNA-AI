"""EO. Initial depot placement with separate ground and facility source ledgers."""
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import json

from . import depot_ground,initial,sheet_distance
from .kernel import SIDES,canonical,digest,require,token

name="EO/opening-dumps-v1"
_KINDS=("OTHER","VILLAGE","CITY","BOX")
_FIELDS=("AIRFIELD","STRIP","BASIN","ALIGHTING")
_ROLES=("FIXED","CHOOSE","DUMMY","AIR")


def _sites(v,area):
    places=v["sites"]
    caps=v["caps"]
    require(type(places) is dict and places and type(caps) is dict
            and set(caps)==set(_KINDS),"EO_PLACES")
    for kind,cap in caps.items():
        if kind in ("CITY","BOX"):
            require(cap is None,"EO_UNBOUNDED")
        else:
            initial._line(cap,4)
    grid=v["prior"]["grid"]
    cells={}
    used=set()
    troops={sheet_distance.position(grid,k):s for s in SIDES for k in v["prior"]["occupied"][s]}
    for k,p in sorted(places.items()):
        require(token(k) and type(p) is dict and p.keys()=={"side","kind","facility","unlimited"}
                and p["side"] in SIDES and p["kind"] in _KINDS
                and p["facility"] in ("NONE",*_FIELDS),"EO_METADATA")
        side,kind,field=p["side"],p["kind"],p["facility"]
        real=dummy=False
        if kind=="BOX":
            require(side=="AX" and k.startswith("BOX/") and token(k[4:])
                    and field in ("NONE","AIRFIELD"),"EO_BOX")
        else:
            pos=sheet_distance.position(grid,k)
            require(pos not in used and troops.get(pos,side)==side,"EO_OCCUPANT")
            used.add(pos)
            if k[0] in ("C","D"):
                require(area["index"][k]==k,"EO_ALIAS")
                row=area["cells"][k]
                require(row["area"]==side and row["air"]==(field!="NONE")
                        and set(row["hold"])<={"RADIUS"},"EO_DISTRICT")
                real=k in area["menus"][side]["real"]
                dummy=k in area["menus"][side]["dummy"]
            else:
                require((side=="CW")==(k[0]=="E") and int(k[3:])<=grid["pitch"]
                        and not (k[0]=="E" and pos[0]%2 and k[3:]=="01"),"EO_REGION")
        grant=p["unlimited"]
        require(grant is None or side=="CW" and kind=="CITY" and k[0]=="E" and token(grant),
                "EO_GRANT")
        pooled=kind!="BOX" and (field=="AIRFIELD" if side=="AX" else field in _FIELDS)
        cells[k]=dict(p,cap=deepcopy(caps[kind]),real=real,dummy=dummy,pooled=pooled)
    cities=defaultdict(set)
    for at,row in cells.items():
        if row["unlimited"] is not None:
            cities[row["unlimited"]].add(at)
    require(len(cities)<=2,"EO_CITIES")
    for group in cities.values():
        queue=[group.pop()]
        while queue:
            at=queue.pop()
            adjacent={k for k in group if sheet_distance.distance(grid,at,k)==1}
            queue.extend(adjacent)
            group-=adjacent
        require(not group,"EO_AREA")
    return cells


def _compile(v):
    require(type(v) is dict and v.keys()=={"proof","prior","pin","lots","caps","sites"}
            and initial._hash(v["proof"]) and initial._hash(v["pin"])
            and type(v["lots"]) is dict and v["lots"],"EO_PACKET")
    area=depot_ground.inspect(v["prior"],expected=v["pin"])
    sites=_sites(v,area)
    taken=set()
    refs=set()
    for key,r in v["lots"].items():
        require(token(key) and key not in sites and type(r) is dict
                and r.keys()=={"side","role","at","stock","ref"}
                and r["side"] in SIDES and r["role"] in _ROLES
                and initial._hash(r["ref"]) and r["ref"] not in refs,"EO_LOT")
        refs.add(r["ref"])
        at=r["at"]
        if r["role"]=="FIXED":
            require(token(at) and at in sites and sites[at]["side"]==r["side"]
                    and at not in taken,"EO_FIXED")
            taken.add(at)
        else:
            require(at is None,"EO_CHOICE")
        if r["role"]=="DUMMY":
            require(r["stock"] is None,"EO_DUMMY")
        else:
            initial._line(r["stock"],4,True)
            require(any(r["stock"]),"EO_EMPTY")
    return dict(sites=sites,lots=deepcopy(v["lots"]),district=area["seal"])


def _add(a,b):
    return [x+(y or 0) for x,y in zip(a,b,strict=True)]


def _over(q,cap):
    if cap is None:
        return [0]*4
    return [max(0,x-y) for x,y in zip(q,cap,strict=True)]


def _initial(data,side):
    board={}
    pending=[]
    for key,r in sorted(data["lots"].items(),key=lambda item:(_ROLES.index(item[1]["role"]),item[0])):
        if r["side"]!=side:
            continue
        if r["role"]=="FIXED":
            board[r["at"]]=dict(ground=_add([0]*4,r["stock"]),air=[0]*4,lot=key)
        elif r["role"]!="AIR":
            pending.append([key,None,None])
        else:
            pending.extend([key,i,n] for i,n in enumerate(r["stock"]) if n)
    return board,pending


def _options(data,side,board,decoys,pending):
    if not pending:
        return
    key,i,remaining=pending[0]
    lot=data["lots"][key]
    for at,site in sorted(data["sites"].items()):
        if site["side"]!=side or at in decoys:
            continue
        if i is None:
            if at in board or site["unlimited"] is not None:
                continue
            if lot["role"]=="DUMMY":
                if site["dummy"] and site["kind"]!="CITY":
                    yield ["locate",[key,at]]
            elif site["real"] and not any(_over(_add([0]*4,lot["stock"]),site["cap"])):
                yield ["locate",[key,at]]
        elif site["pooled"]:
            room=remaining
            if site["cap"] is not None:
                used=board.get(at)
                total=_add(used["ground"],used["air"]) if used else [0]*4
                if any(_over(total,site["cap"])):
                    continue
                room=min(remaining,site["cap"][i]-total[i])
            if room>0:
                # An exact split is always reachable by ones. Offer the largest first.
                for n in sorted({room,room//2,1}-{0},reverse=True):
                    yield ["allocate",[key,at,i,n]]


def _resolve(data,side,orders):
    require(type(orders) is list,"EO_ORDERS")
    board,pending=_initial(data,side)
    decoys={}
    for item in orders:
        wanted=canonical(item)
        require(any(canonical(x)==wanted for x in _options(data,side,board,decoys,pending)),
                "EO_ASSIGNMENT")
        key,i,n=pending[0]
        at=item[1][1]
        lot=data["lots"][key]
        if i is None:
            if lot["role"]=="DUMMY":
                decoys[at]=key
            else:
                board[at]=dict(ground=_add([0]*4,lot["stock"]),air=[0]*4,lot=key)
        else:
            assigned=item[1][3]
            cell=board.setdefault(at,dict(ground=[0]*4,air=[0]*4,lot=None))
            cell["air"][i]+=assigned
            pending[0][2]=n-assigned
            if n>assigned:
                continue
        pending.pop(0)
    return board,decoys,pending


def _conflicts(data,stock):
    issues={}
    for at,row in stock.items():
        extra=_over(_add(row["ground"],row["air"]),data["sites"][at]["cap"])
        if any(extra):
            issues[at]=extra
    return issues


def _phase(s):
    more=held=over=False
    data=s["data"]
    for side in SIDES:
        board,decoys,pending=_resolve(data,side,s["orders"][side])
        if pending:
            if next(_options(data,side,board,decoys,pending),None):
                more=True
            else:
                held=True
        if _conflicts(data,board):
            over=True
    return "OPEN" if more else "HELD" if held else "CONFLICT" if over else "PLACED"


def opening(v,*,expected):
    require(digest(v)==expected,"EO_SOURCE")
    data=_compile(v)
    s=dict(source=canonical(v).decode("ascii"),manifest=expected,data=data,
           seal=digest([expected,data]),orders={side:[] for side in SIDES})
    return s|dict(status=_phase(s))


def validate(s):
    require(type(s) is dict and s.keys()=={"data","source","manifest","seal","orders","status"}
            and type(s["data"]) is dict and type(s["orders"]) is dict
            and set(s["orders"])==set(SIDES) and type(s["source"]) is str
            and s["source"].isascii() and sha256(s["source"].encode()).hexdigest()==s["manifest"]
            and digest([s["manifest"],s["data"]])==s["seal"],"EO_STATE")
    try:
        require(s["status"]==_phase(s),"EO_PHASE")
    except (KeyError,IndexError,TypeError,AttributeError) as exc:
        raise ValueError("EO_STRUCTURE") from exc


def validate_initial(s):
    require(not any(s["orders"].values()) and canonical(_compile(json.loads(s["source"])))==
            canonical(s["data"]),"EO_ROOT")


def choices(s,actor):
    board,decoys,pending=_resolve(s["data"],actor,s["orders"][actor])
    for command,args in _options(s["data"],actor,board,decoys,pending):
        yield command,args


def observe(s,actor):
    data=s["data"]
    board,decoys,pending=_resolve(data,actor,s["orders"][actor])
    return dict(lots={k:deepcopy(row) for k,row in data["lots"].items() if row["side"]==actor},
                stock=board,dummy=decoys,conflicts=_conflicts(data,board),
                next=pending[0] if pending else None)


def apply(s,actor,op,args,dice):
    require(actor in SIDES and op in ("locate","allocate") and type(args) is list
            and any(canonical([op,args])==canonical([k,x]) for k,x in choices(s,actor)),"EO_ORDER")
    s["orders"][actor].append([op,args.copy()])
    s["status"]=_phase(s)


def review(cp,*,expected):
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name,"EO_DOMAIN")
    s=engine.restore(cp,expected=expected).state
    require(s["status"] in ("PLACED","CONFLICT"),"EO_INCOMPLETE")
    by={}
    data=s["data"]
    for side in SIDES:
        board,dummy,pending=_resolve(data,side,s["orders"][side])
        require(not pending,"EO_PENDING")
        ground=[0]*4
        air=[0]*4
        unlimited=defaultdict(list)
        merged=[]
        for at,p in sorted(data["sites"].items()):
            if p["side"]!=side:
                continue
            if p["unlimited"] is not None:
                unlimited[p["unlimited"]].append(at)
            if p["kind"]!="BOX" and p["facility"]!="NONE":
                if at in board and board[at]["lot"] is not None:
                    merged.append(at)
        for row in board.values():
            row["total"]=_add(row["ground"],row["air"])
            ground=_add(ground,row["ground"])
            air=_add(air,row["air"])
        by[side]=dict(stock=board,dummy=dummy,merged=merged,unlimited=dict(unlimited),
                      conflicts=_conflicts(data,board),ground=ground,air=air)
    r=dict(manifest=s["manifest"],district=data["district"],proof=expected,by=by,
           status=s["status"],strict="UNRESOLVED",activated=False)
    return r|dict(seal=digest(r))
