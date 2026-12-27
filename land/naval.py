"""CY. Dated arrivals, harbor assignments and one sealed home port raid."""
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
import re

from . import fleet
from .kernel import canonical,digest,integer,require,token

name = "CY/naval-v1"
_PHASES = ("BASE","PLAN","ASSIGN","LOSS","BARRAGE","DONE","UNRESOLVED")


def _check(v):
    require(type(v) is dict and set(v)=={"proof","roster","remote","rules","first","end",
            "campaign","timing","delay","raid","sea","hits"} and token(v["proof"])
            and re.fullmatch("[0-9a-f]{64}",v["proof"]) and type(v["campaign"]) is bool
            and v["timing"] in ("COMMON","INTERVAL","FOLLOWING")
            and integer(v["first"],1) and v["first"]<=333 and integer(v["end"],1) and v["end"]<=333
            and type(v["delay"]) is list and len(v["delay"])==2
            and all(integer(x,1) for x in v["delay"]) and v["delay"][0]<v["delay"][1]
            and type(v["raid"]) is list and 2<=len(v["raid"])<=12
            and all(integer(x) and x<=12 for x in v["raid"]),"CY_INPUT")
    roster = v["roster"]
    require(type(roster) is dict and 1<=len(roster)<=48 and type(v["remote"]) is list
            and type(v["hits"]) is list and len(v["hits"])<=512 and type(v["sea"]) is dict
            and len(v["sea"])<=128 and type(v["rules"]) is dict
            and set(v["rules"])==set(fleet._PRICES),"CY_ROSTER")
    for k,r in roster.items():
        require(token(k) and type(r) is dict and set(r)=={"due","gun","aa","heavy"}
                and integer(r["due"],1) and r["due"]<=333 and integer(r["gun"],1)
                and integer(r["aa"]) and type(r["heavy"]) is bool,"CY_HULL")
    require(any(x["due"]==1 for x in roster.values()),"CY_FIRST")
    assigned = set()
    require(integer(v["rules"]["away_limit"],1),"CY_REMOTE_LIMIT")
    for pair in v["remote"]:
        require(type(pair) is list and len(pair)==2 and type(pair[1]) is list,"CY_GROUP")
        n,ids = pair
        require(integer(n,1) and n<=len(ids) and all(token(k) and k in roster
                and roster[k]["due"]==1 for k in ids) and len(set(ids))==len(ids)
                and assigned.isdisjoint(ids),"CY_ELIGIBLE")
        assigned.update(ids)
    for i,away in enumerate(bases(v)):
        require(i<4096,"UNRESOLVED_CY_BASES")
        require(len(canonical(["BASE",[away]]))<=8192,"ORDER_SIZE")
    for hit in v["hits"]:
        require(type(hit) is dict and set(hit)=={"stage","ship","at","kind","damage"}
                and integer(hit["stage"],1) and token(hit["ship"]) and hit["ship"] in roster
                and roster[hit["ship"]]["due"]<=hit["stage"]<=v["end"] and token(hit["at"])
                and (hit["at"] in v["sea"] or hit["at"] in ("HOME","AWAY"))
                and hit["kind"] in ("coast","air","fixed") and integer(hit["damage"]),"CY_EVENT")


def _arrivals(v,os):
    return {k:dict(gun=u["gun"],aa=u["aa"],heavy=u["heavy"],maximum=u["gun"])
            for k,u in v["roster"].items() if u["due"]==os}


def _exposure(v,os):
    return [x for x in v["hits"] if x["stage"]==os]


def opening(v,*,expected):
    require(digest(v)==expected,"CY_MANIFEST")
    _check(v)
    raw = canonical(v).decode()
    board = fleet.opening(_arrivals(v,1),v["sea"],v["rules"],hits=_exposure(v,1),stages=v["end"])
    return dict(source=raw,manifest=expected,phase="BASE",board=board,
                remote=None,order=None,strike=None,held=None,moves=[])


def validate_initial(s):
    require(canonical(s)==canonical(opening(json.loads(s["source"]),expected=s["manifest"])),
            "CY_INITIAL")


def bases(v):
    def visit(i,placed,room):
        if not room or i==len(v["remote"]):
            yield sorted(placed)
            return
        n,group = v["remote"][i]
        for size in range(min(n,room)+1):
            for part in combinations(sorted(group),size):
                yield from visit(i+1,placed+part,room-size)
    yield from visit(0,(),v["rules"]["away_limit"])


def _due(v,os):
    delay = v["delay"][int(v["timing"]=="FOLLOWING")]
    return fleet.chariot(os,dict(first=v["first"],delay=delay),campaign=v["campaign"],used=False)


def _targets(b):
    return sorted(k for k,u in b["ships"].items() if u["gun"] and u["at"]=="HOME")


def choices(s,actor):
    p,b = s["phase"],s["board"]
    if p=="BASE" and actor=="CW":
        for away in bases(json.loads(s["source"])):
            yield "BASE",[away]
    elif p=="PLAN" and actor=="AX":
        yield "WAIT",[]
        v = json.loads(s["source"])
        if (s["order"] is None and v["campaign"] and b["stage"]>=v["first"]
                and b["stage"]+v["delay"][int(v["timing"]!="INTERVAL")]<=b["stages"]):
            yield "SEAL",[]
    elif p=="ASSIGN" and actor=="CW":
        yield "RECALL",[]
        if not fleet._assigned(b):
            yield from fleet.choices(b,actor)
    elif p=="LOSS" and actor=="AX":
        for key in _targets(b):
            yield "HIT",[key]
    elif p=="BARRAGE" and actor=="CW":
        yield from fleet.choices(b,actor)


def observe(s,actor):
    b = s["board"]
    view = dict(stage=b["stage"],phase=s["phase"],strike=s["strike"])
    if actor=="CW":
        return view | fleet.observe(b,actor)
    if s["phase"]=="LOSS":
        view["targets"] = _targets(b)
    return view|dict(order=s["order"])


def _settle(s):
    event = s["strike"]
    if event["left"] and _targets(s["board"]):
        s["phase"] = "LOSS"
    else:
        event["wasted"] = event["left"]
        event["left"] = 0
        s["phase"] = "BARRAGE"


def _positioned(s,v,roll,origins):
    b = s["board"]
    moves = {k:h["at"] for k,h in b["ships"].items() if origins[k]!=h["at"]}
    if moves:
        s["moves"].append([b["stage"],moves])
    s["phase"] = "BARRAGE"
    if not s["order"] or s["order"][1]!=b["stage"]:
        return
    if v["timing"]=="COMMON":
        s.update(phase="UNRESOLVED",held="UNRESOLVED_CY_DELAY")
        return
    faces = len(v["raid"])
    first = roll(faces)
    dice = [roll(faces) for _ in range(v["raid"][first-1])]
    s["strike"] = dict(os=b["stage"],dice=[first]+dice,assigned={},left=sum(dice),wasted=0)
    _settle(s)


def _recall(b):
    # Keep remote ships in port if possible. Mandatory slots are reserved
    # by the AV destination check even during an exchange of berths.
    for k in sorted(fleet._survivors(b)-b["orders"].keys()):
        options = fleet._destinations(b,k)
        at = b["ships"][k]["at"]
        to = "AWAY" if at=="AWAY" and "AWAY" in options else "HOME"
        require(to in options,"CY_RETURN")
        b["orders"][k] = to
    fleet._position(b)


def _next(s,v):
    b = s["board"]
    if b["done"]:
        s["phase"] = "DONE"
        return
    arrival = _arrivals(v,b["stage"])
    if arrival:
        extra = fleet.opening(arrival,{},v["rules"])
        require(b["ships"].keys().isdisjoint(arrival),"CY_DUPLICATE")
        b["ships"].update(extra["ships"])
    b["hits"] = _exposure(v,b["stage"])
    s["phase"] = "PLAN"


def apply(s,actor,op,args,roll):
    require((op,args) in choices(s,actor),"CY_ORDER")
    b,v = s["board"],json.loads(s["source"])
    if op in ("ASSIGN","RECALL"):
        origins = {k:h["at"] for k,h in b["ships"].items()}
    if op=="BASE":
        s["remote"] = list(args[0])
        for k in s["remote"]:
            b["ships"][k]["at"] = "AWAY"
        s["phase"] = "PLAN"
    elif op in ("WAIT","SEAL"):
        if op=="SEAL":
            s["order"] = [b["stage"],_due(v,b["stage"])]
        s["phase"] = "ASSIGN"
    elif op=="HIT":
        k, = args
        fleet._damage(b,k,"chariot",1)
        event = s["strike"]
        event["left"] -= 1
        event["assigned"][k] = event["assigned"].get(k,0)+1
        _settle(s)
    elif op=="RECALL":
        _recall(b)
        _positioned(s,v,roll,origins)
    else:
        fleet.apply(b,actor,op,args,roll)
        if op=="ASSIGN" and fleet._assigned(b):
            _positioned(s,v,roll,origins)
        elif op=="END_FLEET":
            _next(s,v)


def _validate_raid(s,v,b):
    os = b["stage"]
    order,event = s["order"],s["strike"]
    losses = [x for x in b["losses"] if x["kind"]=="chariot"]
    if order is None:
        require(event is None and not losses and s["phase"] not in ("LOSS","UNRESOLVED"),"CY_UNUSED")
        return
    require(v["campaign"] and type(order) is list and len(order)==2 and
            integer(order[0],v["first"]) and order[0]<=os and order[1]==_due(v,order[0])
            and order[0]+v["delay"][int(v["timing"]!="INTERVAL")]<=v["end"]
            and (order[0]!=os or s["phase"] not in ("BASE","PLAN")),"CY_PLAN")
    active = os>order[1] or (os==order[1] and s["phase"] not in ("BASE","PLAN","ASSIGN"))
    if not active or v["timing"]=="COMMON":
        require(event is None and not losses and s["phase"]!="LOSS" and
                (s["phase"]=="UNRESOLVED")==active and (not active or os==order[1]),"CY_WINDOW")
        return
    require(type(event) is dict and set(event)=={"dice","os","left","assigned","wasted"}
            and event["os"]==order[1] and type(event["dice"]) is list and event["dice"]
            and all(integer(d,1) and d<=len(v["raid"]) for d in event["dice"])
            and len(event["dice"])==1+v["raid"][event["dice"][0]-1]
            and all(x["stage"]==order[1] and x["loss"]==1 for x in losses),"CY_DICE")
    assigned = dict(Counter(x["ship"] for x in losses))
    require(canonical(assigned)==canonical(event["assigned"])
            and integer(event["wasted"]) and integer(event["left"])
            and len(losses)+event["wasted"]+event["left"]==sum(event["dice"][1:])
            and (s["phase"]=="LOSS")==bool(event["left"])
            and (not event["left"] or os==order[1] and _targets(b) and not event["wasted"])
            and (not event["wasted"] or os!=order[1] or not _targets(b)),"CY_DAMAGE")


def _refit(gun,progress,days,maximum,period):
    if not gun or gun==maximum:
        return gun,0
    restored,remain = divmod(progress+days,period)
    return (maximum,0) if gun+restored>=maximum else (gun+restored,remain)


def _hulls(s,v,b):
    # Reconcile the sparse assignment changes and original exposures. Between
    # events an undisturbed repair run has an exact quotient and remainder.
    upto = b["stage"]-int(s["phase"] in ("BASE","PLAN","ASSIGN"))
    last = 0
    changes = {k:{} for k in b["ships"]}
    require(type(s["moves"]) is list,"CY_MOVES")
    for os,moves in s["moves"]:
        require(integer(os,last+1) and os<=upto and type(moves) is dict
                and moves and moves.keys()<=changes.keys(),"CY_HISTORY")
        for k,at in moves.items():
            require(os>=v["roster"][k]["due"] and token(at)
                    and (at in ("HOME","AWAY") or at in b["sea"]),"CY_ROUTE")
            changes[k][os] = at
        last = os
    hits = {k:{} for k in b["ships"]}
    for hit in v["hits"]:
        if hit["stage"]<=upto:
            hits[hit["ship"]].setdefault(hit["stage"],[]).append(hit)
    event = s["strike"]
    if event:
        for k,n in event["assigned"].items():
            require(k in hits and v["roster"][k]["due"]<=event["os"]<=upto,"CY_DOCK")
            hits[k].setdefault(event["os"],[]).extend(
                [dict(kind="chariot",damage=1,at="HOME")]*n)
    audit = {k:[] for k in b["ships"]}
    for entry in b["losses"]:
        require(type(entry) is dict and token(entry.get("ship")) and entry["ship"] in audit,
                "CY_UNKNOWN_LOSS")
        audit[entry["ship"]].append(entry)
    for k,u in b["ships"].items():
        at = "AWAY" if k in (s["remote"] or ()) else "HOME"
        gun,progress = u["maximum"],0
        last = v["roster"][k]["due"]-1
        period = b["rules"]["repair_period"]
        expected = []
        for os in sorted(changes[k].keys()|hits[k].keys()):
            if at=="HOME":
                gun,progress = _refit(gun,progress,os-last-1,u["maximum"],period)
            dest = changes[k].get(os,at)
            require(os not in changes[k] or (dest!=at and gun),"CY_COURSE")
            if dest=="HOME" and at!="AWAY":
                gun,progress = _refit(gun,progress,1,u["maximum"],period)
            else:
                progress = 0
            at,last = dest,os
            for hit in hits[k].get(os,()):
                if hit["at"]==at and gun:
                    loss = min(gun,hit["damage"])
                    gun -= loss
                    if not gun:
                        progress = 0
                    expected.append(dict(stage=os,ship=k,kind=hit["kind"],loss=loss))
        if at=="HOME":
            gun,progress = _refit(gun,progress,upto-last,u["maximum"],period)
        require((at,gun,progress)==(u["at"],u["gun"],u["progress"])
                and canonical(expected)==canonical(audit[k]),"CY_ACCOUNT")


def validate(s):
    require(type(s) is dict and set(s)=={"source","manifest","phase","board","remote",
            "order","strike","held","moves"} and s["phase"] in _PHASES and type(s["source"]) is str
            and sha256(s["source"].encode()).hexdigest()==s["manifest"] and
            (s["held"]=="UNRESOLVED_CY_DELAY" if s["phase"]=="UNRESOLVED" else s["held"] is None),
            "CY_STATE")
    v,b = json.loads(s["source"]),s["board"]
    fleet.validate(b)
    os = b["stage"]
    p = s["phase"]
    require(b["stages"]==v["end"] and b["rules"]==v["rules"] and b["sea"]==v["sea"]
            and b["hits"]==_exposure(v,os) and b["done"]==(p=="DONE")
            and (not b["orders"] if p in ("BASE","PLAN","DONE") else True)
            and (p not in ("BARRAGE","LOSS","UNRESOLVED") or fleet._assigned(b))
            and b["ships"].keys()=={k for k,x in v["roster"].items() if x["due"]<=os},"CY_WAVE")
    require((p=="BASE" and s["remote"] is None and os==1) or
            (p!="BASE" and s["remote"] in bases(v)),"CY_BERTH")
    for k,hull in b["ships"].items():
        row = v["roster"][k]
        require((hull["maximum"],hull["aa"],hull["heavy"])==(row["gun"],row["aa"],row["heavy"]),
                "CY_RATING")
    _validate_raid(s,v,b)
    _hulls(s,v,b)
