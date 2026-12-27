"""CV. One anti-armour exchange with sealed role allocations and owner losses."""
from collections import Counter
from hashlib import sha256
import json
import re

from . import fire_lanes, gunnery
from .kernel import SIDES,canonical,digest,integer,require,token

name = "CV/armor-loss-v1"
_TYPES = ("line","tank","armor","sp","rear","halftrack")
_PHASES = ("PLAN","LOSS","DONE","UNRESOLVED")


def options(points,pool,half,limit):
    """Apply one shared capacity before resolving irredundant owner choices."""
    require(type(pool) is dict and len(pool)<=64 and isinstance(half,set)
            and half<=pool.keys() and integer(limit) and integer(points)
            and all(token(k) and type(v) is list and len(v)==2 and integer(v[0])
                    and integer(v[1],1) for k,v in pool.items()),"CV_POOL")
    claims = gunnery.allocate(points,pool,limited=half,cap=limit)
    require(claims,"UNRESOLVED_CV_ABSORB")
    return claims


def _unit(u):
    require(type(u) is dict and set(u)=={"side","at","kind","toe","armor","anti","close",
            "bracket","arrived","haul","vuln","cost"} and u["side"] in SIDES and token(u["at"])
            and u["kind"] in _TYPES and integer(u["toe"],1) and u["toe"]<=256
            and all(integer(u[k]) for k in ("armor","anti","close","haul","vuln","cost"))
            and type(u["arrived"]) is bool and type(u["bracket"]) is bool,"CV_UNIT")
    kind = u["kind"]
    require((kind=="line")==(u["armor"]==0)
            and (kind=="halftrack")==bool(u["haul"])
            and (kind!="halftrack" or u["side"]=="AX")
            and (kind in ("sp","rear"))==bool(u["vuln"])
            and (not u["anti"] or u["cost"]>0) and (not u["bracket"] or u["anti"])
            and not (kind=="rear" and u["arrived"]),"CV_TYPE")


def _check(v):
    require(type(v) is dict and set(v)=={"proof","context","edition","rules","used","ammo",
            "units","plans"} and token(v["proof"]) and re.fullmatch("[0-9a-f]{64}",v["proof"])
            and v["edition"] in ("COMMON","BODY","ERRATA")
            and type(v["rules"]) is dict and set(v["rules"])=={"loss_limit","boost","vulnerable"}
            and all(integer(x,1) for x in v["rules"].values()) and integer(v["used"])
            and v["used"]<=v["rules"]["loss_limit"] and v["rules"]["boost"]>=2
            and type(v["units"]) is dict and 2<=len(v["units"])<=24
            and type(v["ammo"]) is dict and type(v["plans"]) is dict
            and v["ammo"].keys()==v["plans"].keys()==set(SIDES)
            and all(integer(n) for n in v["ammo"].values()),"CV_INPUT")
    context = v["context"]
    lanes = fire_lanes.lanes(context,[],expected=digest([context,[]]))
    e = context["scene"]
    active,target = e["active"],e["target"]["at"]
    units = v["units"]
    for key,u in units.items():
        require(token(key) and len(canonical(key))<=96,"CV_ID")
        _unit(u)
        require((not u["arrived"] and e["assault"].get(key)==u["at"]) if u["side"]==active
                else u["at"]==target,"CV_POSITION")
    require(not e["support"] and set(e["assault"])=={k for k,u in units.items()
            if u["side"]==active},"CV_MEMBERS")
    for side in SIDES:
        own = {k:u for k,u in units.items() if u["side"]==side}
        plans = v["plans"][side]
        regular = any(u["anti"] and not u["bracket"] for u in own.values())
        require(own and type(plans) is dict and 1<=len(plans)<=64,"CV_PLANS")
        for tag,p in plans.items():
            require(token(tag) and type(p) is dict and p.keys()==own.keys(),"CV_KEYS")
            cost,committed = 0,set()
            for k,u in own.items():
                require(type(p[k]) is list and len(p[k])==2 and all(map(integer,p[k]))
                        and sum(p[k])<=u["toe"],"CV_ASSIGNMENT")
                a,c = p[k]
                require(not a or u["anti"] and not (u["bracket"] and regular)
                        and (u["at"] not in lanes["forbidden"] if side==active
                             else lanes["exposed"]),"CV_FIRE")
                require((not c or u["close"]) and (not (a+c) or not u["arrived"]
                        and u["kind"]!="rear"),"CV_ROLE")
                cost += a*u["cost"]
                if a+c:
                    committed.add(u["at"])
            require(cost<=v["ammo"][side] and (side!=active or
                    committed==set(e["assault"].values())),"CV_PAYMENT")
    return active


def opening(v,*,expected):
    require(digest(v)==expected,"CV_MANIFEST")
    active = _check(v)
    raw = canonical(v)
    src = json.loads(raw)
    return dict(source=raw.decode(),manifest=expected,phase="PLAN",active=active,reason=None,
                ammo=src["ammo"],units=src["units"],used=v["used"],selected={},shots={},
                claims={},wrecks={},trucks={},close={},pools={},menus={})


def validate_initial(s):
    require(canonical(s)==canonical(opening(json.loads(s["source"]),expected=s["manifest"])),
            "CV_REPLAY")


def _roles(s,v):
    return {k:share for owner,tag in s["selected"].items()
            for k,share in v["plans"][owner][tag].items()}


def _paid(v,roles,side):
    return sum(a*v["units"][k]["cost"] for k,(a,c) in roles.items()
               if v["units"][k]["side"]==side)


def _tally(s,v):
    remaining,trucks,wrecks = {},{},{}
    used,close = v["used"],dict.fromkeys(SIDES,0)
    roles = _roles(s,v)
    for k,u in v["units"].items():
        side = u["side"]
        loss = s["claims"][side]
        n = sum(loss.get(i+k,0) for i in "012")
        require(n<=u["toe"],"CV_OVERDRAW")
        remaining[k] = u|dict(toe=u["toe"]-n)
        close[side] += (roles[k][1]-loss.get("1"+k,0))*u["close"]
        if n and u["kind"]=="tank":
            wrecks[k] = n
        if n and u["kind"]=="halftrack":
            trucks[k] = n*u["haul"]
            used += n
    return dict(units=remaining,used=used,wrecks=wrecks,trucks=trucks,close=close)


def validate(s):
    require(type(s) is dict and set(s)=={"source","manifest","phase","active","reason","ammo",
            "units","used","selected","shots","claims","wrecks","trucks","close","pools","menus"}
            and type(s["source"]) is str and sha256(s["source"].encode()).hexdigest()==s["manifest"]
            and s["phase"] in _PHASES and (s["phase"]=="UNRESOLVED")==bool(s["reason"])
            and type(s["selected"]) is dict and s["selected"].keys()<=set(SIDES)
            and (s["phase"]=="PLAN")==(len(s["selected"])<2)
            and type(s["claims"]) is dict and s["claims"].keys()<=set(SIDES)
            and (s["phase"]=="DONE")==(len(s["claims"])==2),"CV_STATE")
    v = json.loads(s["source"])
    require(type(v) is dict and type(v.get("plans")) is dict and
            all(token(k) and k in v["plans"][side] for side,k in s["selected"].items()),
            "CV_SELECTION")
    roles = _roles(s,v)
    require(s["active"]==v["context"]["scene"]["active"] and canonical(s["ammo"])==
            canonical({j:n-(_paid(v,roles,j) if len(s["selected"])==2 else 0)
                       for j,n in v["ammo"].items()}),"CV_STOCK")
    require(not s["claims"] or s["phase"] in ("LOSS","DONE") and all(
            side in s["menus"] and any(canonical(c)==canonical(r) for r in s["menus"][side])
            for side,c in s["claims"].items()),"CV_CLAIM")
    if s["phase"]=="DONE":
        final = _tally(s,v)
    else:
        final = dict(units=v["units"],used=v["used"],trucks={},wrecks={},close={})
    require(canonical(final)==canonical({k:s[k] for k in final}),"CV_BALANCE")


def choices(s,actor):
    if s["phase"]=="PLAN" and actor not in s["selected"]:
        for tag in sorted(json.loads(s["source"])["plans"][actor]):
            yield "PLAN",[tag]
    if s["phase"]=="LOSS" and actor not in s["claims"]:
        for claim in s["menus"][actor]:
            yield "LOSS",[claim]


def observe(s,actor):
    own = {k:u for k,u in s["units"].items() if u["side"]==actor}
    return dict(phase=s["phase"],units=own,ammo=s["ammo"][actor],choice=s["selected"].get(actor),
                plans=json.loads(s["source"])["plans"][actor],
                wrecks={k:n for k,n in s["wrecks"].items() if k in own},
                trucks={k:n for k,n in s["trucks"].items() if k in own},close=s["close"].get(actor))


def _exposure(s,roles,side,lanes):
    result = {}
    for k,u in s["units"].items():
        if u["side"]!=side or not u["armor"] or u["kind"]=="rear":
            continue
        if side==s["active"] and u["at"] not in lanes["exposed"]:
            continue
        for index,n in enumerate([*roles[k],u["toe"] if u["arrived"] else 0]):
            if n:
                result[str(index)+k] = n
    return result


def _claims(s,v,slots,damage,edition):
    units,r = s["units"],v["rules"]
    half = {k for k in slots if units[k[1:]]["kind"]=="halftrack"}
    limit = r["loss_limit"]-s["used"] if edition=="ERRATA" else sum(slots.values())
    pool = {}
    for key,n in slots.items():
        u = units[key[1:]]
        rating = u["armor"]
        if u["kind"]=="sp" and edition=="BODY":
            rating += r["vulnerable"] if key[0]=="0" else u["vuln"]
        if key in half and len(half)==len(slots):
            rating *= r["boost"]
        pool[key] = [n,rating]
    return options(damage,pool,half,limit)


def _resolve(s,v,roll):
    active = s["active"]
    passive = next(j for j in SIDES if j!=active)
    sides = active,passive
    roles = _roles(s,v)
    powers = {j:Counter() for j in sides}
    for k,(a,c) in roles.items():
        u = s["units"][k]
        if a:
            powers[u["side"]][u["at"]] += a*u["anti"]
    for j in sides:
        s["ammo"][j] -= _paid(v,roles,j)
    ctx = v["context"]
    firing = sorted(powers[active])
    lanes = fire_lanes.lanes(ctx,firing,expected=digest([ctx,firing]))
    s["pools"] = {j:_exposure(s,roles,j,lanes) for j in sides}
    pairs = [(active,passive,"outgoing"),(passive,active,"incoming")]
    for j,target,direction in pairs:
        if not powers[j]:
            continue
        require(any(u["armor"] and u["side"]==target for u in s["units"].values()),
                "UNRESOLVED_CV_REDIRECT")
        require(lanes[direction],"UNRESOLVED_CV_LANE")
    damage = dict.fromkeys(sides,0)
    for j,target,direction in pairs:
        if not powers[j] or not s["pools"][target]:
            continue
        dice = [roll(ctx["table"]["faces"]) for _ in range(2)]
        shot = fire_lanes._shot(ctx,sum(powers[j].values()),lanes[direction],dice,j==active)
        s["shots"][j] = shot|dict(dice=dice)
        damage[target] = shot["damage"]
    require(None not in damage.values(),"UNRESOLVED_CV_TABLE")
    menus = {}
    for j in sides:
        modes = ("BODY","ERRATA") if v["edition"]=="COMMON" else [v["edition"]]
        trial = [_claims(s,v,s["pools"][j],damage[j],m) for m in modes]
        require(trial[0]==trial[-1],"UNRESOLVED_CV_EDITION")
        menus[j] = trial[0]
    s.update(phase="LOSS",menus=menus)


def apply(s,actor,op,args,roll):
    require((op,args) in choices(s,actor),"CV_COMMAND")
    v = json.loads(s["source"])
    if op=="PLAN":
        s["selected"][actor] = args[0]
        if len(s["selected"])==2:
            try:
                _resolve(s,v,roll)
            except ValueError as exc:
                if not str(exc).startswith("UNRESOLVED_"):
                    raise
                s.update(phase="UNRESOLVED",reason=str(exc))
    else:
        s["claims"][actor] = args[0]
        if len(s["claims"])==2:
            s.update(_tally(s,v),phase="DONE")
