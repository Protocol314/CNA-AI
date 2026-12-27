"""DA. Authenticated land-only box network for §§8.81-89 and SEP-018-1.

The host certifies the open road, remaining room, composition and the cost
of one full stage of driving. The route uses the terminal box column for
the road gate, independently of the location of the nearby port symbol.
"""
from copy import deepcopy
import re

from .kernel import canonical,digest,integer,require,token

name = "DA/offmap-v1"
empty_at_start = ("ledger",)


def _keys(x,names):
    return type(x) is dict and x.keys()==set(names.split())


def _room(v,units,tile,extra=None):
    present = [u["stack"] for u in units.values() if u["at"]==tile["id"]]
    if extra is not None:
        present.append(extra)
    return (None not in present and tile["fixed"]+sum(present)<=min(v["road"],tile["cap"])
            and tile["zeros"]+present.count(0)<=v["zero"])


def _rules(v):
    require(_keys(v,"proof first last edition path boxes ports limits road zero tiles distances units")
            and token(v["proof"]) and re.fullmatch("[0-9a-f]{64}",v["proof"])
            and v["edition"] in ("COMMON","BODY","ERRATA") and v["path"] in ("COMMON","MAP")
            and integer(v["first"],1) and integer(v["last"],v["first"]) and v["last"]<=333
            and integer(v["road"],1) and integer(v["zero"],1),"DA_PLAN")
    sites,ports,tiles = v["boxes"],v["ports"],v["tiles"]
    require(type(sites) is list and len(sites)==4 and all(map(token,sites))
            and type(ports) is list and len(ports)==2 and all(p in sites for p in ports)
            and ports[0]!=ports[1] and type(tiles) is list and 1<=len(tiles)<=64,"DA_BOXES")
    for t in tiles:
        require(_keys(t,"id cap fixed zeros open") and token(t["id"]) and type(t["open"]) is bool
                and all(integer(t[k]) for k in ("cap","fixed","zeros")),"DA_TILE")
    points = sites+[t["id"] for t in tiles]
    require(len(set(points))==len(points),"DA_NAMES")
    limits = v["limits"]
    require(type(limits) is list and len(limits)==3 and all(integer(i,1) for i in limits)
            and limits[0]<=limits[1]<limits[2] and type(v["distances"]) is list
            and len(v["distances"])==10,"DA_BANDS")
    for row in v["distances"]:
        require(type(row) is list and len(row)==3 and all(integer(n,1) for n in row)
                and row==sorted(row),"DA_DISTANCE")
    require(type(v["units"]) is dict and 0<len(v["units"])<=96,"DA_UNITS")
    for k,u in v["units"].items():
        require(token(k) and _keys(u,"side at start basic spent arrival stack motor truck handled fuel charge")
                and u["side"]=="AX" and u["at"] in points and u["start"] in points
                and (u["arrival"]=="DEPLOYED" or (u["at"] in sites and u["at"]==u["start"]
                     and u["arrival"] in ("REINFORCEMENT","REPLACEMENT")))
                and integer(u["basic"]) and integer(u["spent"]) and integer(u["fuel"])
                and (integer(u["stack"]) or u["stack"] is None and u["at"] in sites),"DA_UNIT")
        require(all(type(u[n]) is bool for n in ("truck","motor","handled"))
                and (not u["truck"] or u["motor"]) and (not u["handled"] or u["truck"])
                and (u["charge"] is None or integer(u["charge"],1) if u["motor"]
                     else not u["fuel"] and integer(u["charge"]) and not u["charge"]),"DA_TRUCK")
    require(all(_room(v,v["units"],t) for t in tiles),"DA_OPENING_STACK")


def _new(v):
    return dict(plan=v,pin=digest(v),os=v["first"],phase="ORDERS",ledger=[],entered=[],
                units={k:u|dict(leg=None) for k,u in v["units"].items()})


def opening(v,*,expected):
    v = deepcopy(v)
    require(digest(v)==expected,"DA_COMMITMENT")
    _rules(v)
    return _new(v)


def _endpoints(v):
    return v["boxes"]+[v["tiles"][0]["id"]]


def span(v,basic,a,b):
    sites = _endpoints(v)
    require(a in sites and b in sites and a!=b and integer(basic,1),"DA_SPAN")
    low,high,fast = v["limits"]
    i,j = sorted((sites.index(a),sites.index(b)))
    row = v["distances"][j*(j-1)//2+i]
    if basic>=fast:
        return row[0]
    if basic<=high:
        return row[1 if basic>=low else 2]
    return None


def _place(s,weight):
    v,units = s["plan"],s["units"]
    entered = [units[k] for k in s["entered"]]
    total = sum(u["stack"] for u in entered)+weight
    if weight>v["road"]:
        return "ILLEGAL",None
    for i,t in enumerate(v["tiles"]):
        if i and v["path"]=="COMMON":
            return "UNRESOLVED",None
        if not t["open"]:
            return "ILLEGAL",None
        if _room(v,units,t,weight):
            return "OFFER",t["id"]
        if total<=v["road"] or not any(u["at"]==t["id"] for u in entered):
            return "ILLEGAL",None
    return "UNRESOLVED",None


def _possible(v,weight):
    """Only static barriers apply in advance. A live stack can depart."""
    preceding = 0
    for i,tile in enumerate(v["tiles"]):
        free = min(v["road"],tile["cap"])-tile["fixed"]
        if not tile["open"] or not free and tile["zeros"]==v["zero"]:
            break
        # Even filling every preceding cell with new arrivals would
        # not permit the first occupant of this spill cell.
        if i and preceding+free<=v["road"]:
            break
        if weight is None:
            return True
        # A unit too small to open this cell must also leave room for
        # an earlier entrant large enough to make the spread legal.
        first = v["road"]+1-preceding if i and preceding+weight<=v["road"] else 0
        if first+weight<=free and _room(v,{},tile,weight):
            return True
        preceding+=free
    return False


def assess(s,k,goal):
    v = s["plan"]
    no,hold = dict(status="ILLEGAL"),dict(status="UNRESOLVED")
    points = _endpoints(v)
    if (s["phase"]!="ORDERS" or not token(k) or k not in s["units"] or goal not in points):
        return no
    u = s["units"][k]
    if (not u["basic"] or u["spent"] or u["handled"] or u["at"]!=u["start"]
            or u["charge"] is not None and u["charge"]>u["fuel"]):
        return no
    leg = u["leg"]
    gate = points[-1]
    arriving = u["arrival"]!="DEPLOYED" and u["at"] in v["ports"]
    if arriving and v["edition"]=="BODY" or goal==gate and not _possible(v,u["stack"]):
        return no
    if leg is None:
        if u["at"] not in points or u["at"]==goal or u["at"]==gate and not v["tiles"][0]["open"]:
            return no
        duration = span(v,u["basic"],u["at"],goal)
        if duration is None:
            return hold
        leg = dict(origin=u["at"],goal=goal,span=duration,progress=0,back=False)
    elif goal not in (leg["origin"],leg["goal"]):
        return no
    elif leg["back"] and goal!=leg["origin"]:
        return hold
    if u["charge"] is None or u["stack"] is None:
        return hold
    back = goal==leg["origin"]
    progress = leg["progress"]+(-1 if back else 1)
    step = leg|dict(progress=progress,back=back)
    at = None
    if progress in (0,leg["span"]):
        at,step = goal,None
        if at==gate:
            status,at = _place(s,u["stack"])
            if status!="OFFER":
                return dict(status=status)
    if arriving and v["edition"]=="COMMON":
        return hold
    return dict(status="OFFER",at=at,leg=step,spent=u["basic"],fuel=u["charge"])


def choices(s,actor):
    if actor!="AX" or s["phase"]!="ORDERS":
        return
    for uid in sorted(s["units"]):
        for goal in _endpoints(s["plan"]):
            if assess(s,uid,goal)["status"]=="OFFER":
                yield "MOVE",[uid,goal]
    yield "NEXT",[]


def _move(s,uid,goal):
    quote = assess(s,uid,goal)
    require(quote.pop("status")=="OFFER","DA_PERMISSION")
    u = s["units"][uid]
    u.update(at=quote["at"],leg=quote["leg"],fuel=u["fuel"]-quote["fuel"],spent=quote["spent"])
    if u["at"] is not None and u["at"] not in s["plan"]["boxes"]:
        s["entered"].append(uid)
    s["ledger"].append(dict(os=s["os"],op="MOVE",uid=uid,goal=goal,**deepcopy(quote)))


def _next(s):
    require(s["phase"]=="ORDERS","DA_END")
    s["ledger"].append(dict(os=s["os"],op="NEXT"))
    if s["os"]==s["plan"]["last"]:
        s["phase"]="CLOSED"
        return
    s["os"]+=1
    s["entered"]=[]
    for u in s["units"].values():
        u.update(start=u["at"],spent=0,handled=False,arrival="DEPLOYED")


def apply(s,actor,op,args,roll):
    require(actor=="AX" and type(args) is list,"DA_ACTOR")
    if op=="NEXT" and not args:
        _next(s)
    else:
        require(op=="MOVE" and len(args)==2,"DA_ARGS")
        _move(s,*args)


def validate(s):
    require(_keys(s,"plan pin os phase ledger units entered") and type(s["ledger"]) is list,
            "DA_STATE")
    check = opening(s["plan"],expected=s["pin"])
    for r in s["ledger"]:
        require(type(r) is dict,"DA_ROW")
        if r.get("op")=="NEXT":
            _next(check)
        else:
            _move(check,r.get("uid"),r.get("goal"))
        require(canonical(check["ledger"][-1])==canonical(r),"DA_RECEIPT")
    require(canonical(s)==canonical(check),"DA_BALANCE")


def observe(s,actor):
    if actor!="AX":
        return {}
    return deepcopy({k:s[k] for k in ("phase","os","units","entered")})


def release(bundle,*,expected):
    """Replay through the closing order. Preserve unfinished travel as such."""
    from .engine import restore
    game = restore(bundle,expected=expected)
    s = game.state
    require(bundle["domain"]==name and s["phase"]=="CLOSED","DA_RELEASE")
    return dict(os=s["os"],units=s["units"],entered=s["entered"],proof=expected,
                edition=s["plan"]["edition"],path=s["plan"]["path"],strict=False,ranked=False)
