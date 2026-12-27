"""DC. Timed command presence, initiative, and optional raids (§§7,17,27,31).

Host windows specify an observed raid opportunity *after* entry and spotting
or a complete movement trace for a single operation. Effects are projections,
not new movement, automatic resource grants, or orders on the wider map.
"""
from copy import deepcopy
import re

from . import objectives,orders,special
from .kernel import SIDES,canonical,digest,integer,require,token
from .terrain import number

name = "DC/leadership-v1"
empty_at_start = ("ledger",)


def _keys(x,names):
    return type(x) is dict and x.keys()==set(names.split())


def _date(x):
    return (type(x) is list and len(x)==2 and integer(x[0],1) and x[0]<=111
            and integer(x[1],1) and x[1]<=3)


def _rules(r):
    positive = ("faces absent_sum absent_initiative cpa cpa_bonus morale_bonus rommel_cost "
                "campaign_limit scenario_limit personal temporary allowance")
    require(_keys(r,positive+" bounds rommel cw ax")
            and all(integer(r[k],1) for k in positive.split())
            and r["faces"]==6 and 2<=r["absent_sum"]<=2*r["faces"]
            and r["personal"]==1 and r["scenario_limit"]<=r["campaign_limit"]
            and r["rommel_cost"]<=r["allowance"] and r["temporary"]==2 and r["morale_bonus"]==1
            and type(r["bounds"]) is list and len(r["bounds"])==2
            and all(type(i) is int for i in r["bounds"]) and r["bounds"][0]<0<r["bounds"][1],
            "DC_RATES")
    objectives._ready(r)
    require(_keys(r["ax"],"other leader german") and all(integer(n) for n in r["ax"].values())
            and type(r["cw"]) is list,"DC_RATINGS")
    start = 1
    for row in r["cw"]:
        require(type(row) is list and len(row)==3 and all(integer(i) for i in row)
                and row[0]==start<=row[1]<=111,"DC_INTERVAL")
        start = row[1]+1
    require(start==112,"DC_CALENDAR")


def _cp(value):
    require(integer(value) or token(value) and re.fullmatch("[0-9]+/[1-9][0-9]*",value),"DC_CREDIT")
    return number(value)


def _encode(value):
    require(token(str(value)),"DC_PRECISION")
    return int(value) if value.denominator==1 else str(value)


def _watch(w,r,forbidden):
    require(_keys(w,"at units frames") and type(w["units"]) is dict and w["units"]
            and type(w["frames"]) is list and 2<=len(w["frames"])<=256,"DC_OBSERVATIONS")
    lo,hi = r["bounds"]
    units = w["units"]
    for k,u in units.items():
        require(token(k) and k not in forbidden and type(u) is list and len(u)==2
                and integer(u[0],1) and type(u[1]) is int and lo<=u[1]<=hi,"DC_FRIENDLY")
    prev,spent = None,0
    for f in w["frames"]:
        require(_keys(f,"post positions cost contact approach")
                and token(f["post"])
                and (f["post"]!=prev if _cp(f["cost"]) else prev is None or f["post"]==prev)
                and (prev is not None or not _cp(f["cost"]))
                and f["approach"] in ("NONE","OTHER","LRDG")
                and type(f["positions"]) is dict and f["positions"].keys()==units.keys()
                and all(token(t) for t in f["positions"].values())
                and (f["contact"] is None or token(f["contact"]) and f["contact"] in units),
                "DC_FRAME")
        prev = f["post"]
        spent+=_cp(f["cost"])
        _encode(spent)
    require(spent<=r["cpa"],"DC_BUDGET")


def _check(v):
    require(_keys(v,"first last arrival entry id campaign attempts german raids escorts windows "
                    "preset edition guard rules proof") and token(v["id"]) and token(v["proof"])
            and re.fullmatch("[0-9a-f]{64}",v["proof"]) and v["edition"] in ("COMMON","CHART","GENERAL")
            and v["guard"] in ("COMMON","SELF","OTHER") and type(v["campaign"]) is bool
            and integer(v["first"],1) and integer(v["last"],v["first"]) and v["last"]<=111
            and (v["preset"]=="" or v["preset"] in SIDES and v["first"]==1)
            and _date(v["arrival"]) and (v["entry"] is None or
                _date(v["entry"]) and v["arrival"]<=v["entry"]) and type(v["german"]) is list
            and len(v["german"])==v["last"]-v["first"]+1 and all(type(i) is bool for i in v["german"]),
            "DC_PLAN")
    r = v["rules"]
    _rules(r)
    limit = r["campaign_limit" if v["campaign"] else "scenario_limit"]
    entry = v["entry"]
    elapsed = max(0,3*(v["first"]-entry[0])+1-entry[1]) if entry else 0
    require(integer(v["attempts"]) and v["attempts"]<=min(limit,elapsed),"DC_PRIOR")
    events,teams = {},{v["id"]}
    require(type(v["windows"]) is list and len(v["windows"])<=333,"DC_WINDOWS")
    prev = []
    for at in v["windows"]:
        require(_date(at) and prev<at and v["first"]<=at[0]<=v["last"],"DC_WINDOW_ORDER")
        events[tuple(at)]="window"
        prev=at
    for section in ("raids","escorts"):
        require(type(v[section]) is list and len(v[section])<=333,"DC_WINDOW")
        prev = []
        for row in v[section]:
            require(type(row) is dict and _date(row.get("at")) and row["at"]>prev
                    and v["first"]<=row["at"][0]<=v["last"]
                    and events.get(tuple(row["at"]))==("window" if section=="raids" else None),"DC_SLOT")
            prev = row["at"]
            if section=="raids":
                require(_keys(row,"at team left combat hq confirmed personal")
                        and token(row["team"]) and row["team"]!=v["id"] and _cp(row["left"])<=r["allowance"]
                        and all(type(row[k]) is bool for k in ("combat","hq","confirmed","personal")),
                        "DC_MISSION")
                if _cp(row["left"])>=r["rommel_cost"]:
                    _encode(_cp(row["left"])-r["rommel_cost"])
                teams.add(row["team"])
            else:
                _watch(row,r,teams)
            events[tuple(prev)] = section
    return sorted([list(k) for k in events])



def opening(v,*,expected):
    v = deepcopy(v)
    require(digest(v)==expected,"DC_SEAL")
    slots = _check(v)
    return dict(plan=v,pin=expected,slots=slots,gt=v["first"],phase="TURN",
                turns=[],raids=[],escorts=[],removed=False,pending=0,dead=[],
                attempts=v["attempts"],ledger=[],reason="",position=0)


def _turn(s,roll):
    gt,v = s["gt"],s["plan"]
    r = v["rules"]
    preset = gt==1 and v["preset"]
    available = not s["removed"] and v["entry"] is not None and v["entry"][0]<gt
    dice = [roll(),roll()] if available else []
    check = special.rommel(dice,r,available=available)
    present = check["present"]
    ratings = orders.ratings(r,gt,leader=present,german=v["german"][gt-v["first"]])
    reduced = s["pending"]>0 and not preset
    if s["removed"] and ratings["AX"]!=r["absent_initiative"]:
        if v["edition"]=="COMMON":
            s.update(phase="UNRESOLVED",reason="UNRESOLVED_DC_REMOVAL")
            return
        if v["edition"]=="CHART":
            ratings["AX"] = r["absent_initiative"]
    if reduced or check["initiative"] is not None:
        ratings["AX"] = r["absent_initiative"]
    row = dict(gt=gt,present=present,dice=dice,ratings=ratings,reduced=reduced,scores=[])
    if preset:
        row["winner"] = preset
    else:
        orders.apply(row,"AX","INITIATIVE",[],roll)
        del row["phase"]
    s["pending"]-=int(reduced)
    s["turns"].append(row)


def _present(s,at):
    entry = s["plan"]["entry"]
    return (not s["removed"] and entry is not None and entry<=at
            and (entry[0]==at[0] or s["turns"][-1]["present"]))


def _escort(s,w):
    v = s["plan"]
    r = v["rules"]
    here = _present(s,w["at"])
    units = w["units"]
    entire = {k for k in units if here and v["entry"]<w["at"]}
    effects,spent = [],0
    for f in w["frames"]:
        stacked = {k for k,t in f["positions"].items() if here and t==f["post"]}
        entire.intersection_update(stacked)
        morale = {}
        if f["contact"] in stacked:
            morale = {k:units[k][1]+r["morale_bonus"] for k in sorted(stacked)}
        react = here and f["approach"]=="OTHER"
        effects.append(dict(morale=morale,react=react,retreat_zoc=react))
        if here:
            spent+=_cp(f["cost"])
    maximum = {k:u[0]+(r["cpa_bonus"] if k in entire else 0) for k,u in units.items()}
    s["escorts"].append(dict(at=w["at"],present=here,maximum=maximum,spent=_encode(spent),effects=effects))


def _current(s,section):
    at = s["slots"][s["position"]]
    return next((x for x in s["plan"][section] if x["at"]==at),None)


def _advance(s):
    while s["position"]<len(s["slots"]) and s["slots"][s["position"]][0]==s["gt"]:
        escort = _current(s,"escorts")
        if escort is None:
            s["phase"]="RAID"
            return
        _escort(s,escort)
        s["position"]+=1
    if s["gt"]==s["plan"]["last"]:
        s["phase"]="CLOSED"
    else:
        s["gt"]+=1
        s["phase"]="TURN"


def choices(s,actor):
    if actor=="AX" and s["phase"]=="TURN":
        return [("TURN",[])]
    if actor!="CW" or s["phase"]!="RAID":
        return []
    v,m = s["plan"],_current(s,"raids")
    r = v["rules"]
    menu = [("SKIP",[])]
    limit = r["campaign_limit" if v["campaign"] else "scenario_limit"]
    if (m is not None and m["confirmed"] and m["team"] not in s["dead"] and _cp(m["left"])>=r["rommel_cost"]
            and _present(s,m["at"]) and s["attempts"]<limit):
        menu.append(("RAID",[]))
    return menu


def _raid(s,roll):
    v,m = s["plan"],_current(s,"raids")
    r = v["rules"]
    left = _cp(m["left"])
    scaled = r|{"rommel_cost":r["rommel_cost"]*left.denominator}
    post = special.rommel_raid("LRDG",s["attempts"],scaled,campaign=v["campaign"],present=True,
                               colocated=True,remaining=left.numerator)
    s["attempts"]=post["attempts"]
    dice = [roll(),roll()]
    total = sum(dice)+int(m["personal"])*r["personal"]
    row = dict(at=m["at"],team=m["team"],dice=dice,total=total,left=_encode(left-r["rommel_cost"]),
               lost=True if post["eliminated"] else None,tag=None)
    s["raids"].append(row)
    if post["eliminated"]:
        s["dead"].append(m["team"])
    if total>2*r["faces"]:
        s.update(phase="UNRESOLVED",reason="UNRESOLVED_DC_TABLE")
        return
    tag = r["rommel"][total-2]
    row["tag"]=tag
    protected = m["combat"] or m["hq"]
    if tag=="guard" and not (protected or post["eliminated"]) and v["guard"]=="COMMON":
        s.update(phase="UNRESOLVED",reason="UNRESOLVED_DC_GUARD")
        return
    # AU uses an unmodified total. Keep the observed pair in the ledger.
    high = min(total-1,r["faces"])
    impact = objectives.effect(r,[high,total-high],guarded=protected or v["guard"]=="SELF")
    row["lost"] = post["eliminated"] or impact["lost"]
    if row["lost"] and not post["eliminated"]:
        s["dead"].append(m["team"])
    s["removed"] = not impact["present"]
    s["pending"] = 0 if s["removed"] else max(s["pending"],impact["checks"])


def _step(s,actor,op,args,roll):
    require(actor in SIDES and args==[] and (op,args) in choices(s,actor),"DC_ORDER")
    if op=="TURN":
        _turn(s,roll)
    else:
        if op=="RAID":
            _raid(s,roll)
        s["position"]+=1
    if s["phase"]!="UNRESOLVED":
        _advance(s)


def apply(s,actor,op,args,roll):
    dice = []
    def draw(n=6):
        d = roll(n)
        require(integer(d,1) and d<=n,"DC_ROLL")
        dice.append(d)
        return d
    proposed = deepcopy(s)
    _step(proposed,actor,op,args,draw)
    proposed["ledger"].append([actor,op,deepcopy(args),dice])
    s.update(proposed)


def validate(s):
    try:
        require(type(s["ledger"]) is list,"DC_EVENTS")
        check = opening(s["plan"],expected=s["pin"])
        for row in s["ledger"]:
            require(type(row) is list and len(row)==4 and type(row[3]) is list,"DC_RECORD")
            stream = iter(row[3])
            def draw(n=6):
                d = next(stream,None)
                require(integer(d,1) and d<=n,"DC_ROLL")
                return d
            _step(check,*row[:3],draw)
            require(not list(stream),"DC_UNUSED")
        check["ledger"]=s["ledger"]
        require(canonical(s)==canonical(check),"DC_LEDGER")
    except (IndexError,KeyError,TypeError,AttributeError) as exc:
        raise ValueError("DC_STATE") from exc


def observe(s,actor):
    out = dict(gt=s["gt"],phase=s["phase"],winner=s["turns"][-1]["winner"] if s["turns"] else None)
    if s["phase"]=="RAID":
        out.update(phase="CW_WINDOW",at=s["slots"][s["position"]])
        if actor=="CW" and (m:=_current(s,"raids")) is not None:
            out.update(team=m["team"],left=m["left"],attempts=s["attempts"])
    return deepcopy(out)


def release(bundle,*,expected):
    from .engine import restore
    game = restore(bundle,expected=expected)
    s = game.state
    require(bundle["domain"]==name and s["phase"]=="CLOSED","DC_INCOMPLETE")
    return dict(proof=expected,strict=False,ranked=False,turns=s["turns"],escorts=s["escorts"],
                raids=s["raids"],attempts=s["attempts"],dead=s["dead"],removed=s["removed"],
                pending=s["pending"])
