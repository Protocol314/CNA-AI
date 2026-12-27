"""DB. One hidden construction decision, then AN reconnaissance or CF fire.

The two segments share one writer and dice cursor. A purported tank never
enters the real combat pool. The host vouches for intervening eligibility,
location and construction stores and supplies the other sites' marker count.
"""
from copy import deepcopy
import re

from . import encounter,patrol,redirect
from .kernel import SIDES,canonical,digest,integer,require,token

name = "DB/decoys-v1"
empty_at_start = ("ledger",)
_DONE = ("DONE","RETREAT_DUE","RECHECK")
_TYPES = {"L6":"light","STUART":"light","MECH":"motor","PANZERGRENADIER":"motor"}


def _nat(side,k):
    return k=="CW" if side=="CW" else k in ("IT","DE")


def _project(v):
    b = deepcopy(v["body"])
    if v["edition"]=="ERRATA":
        for k,kind in v["extras"].items():
            b["units"][k]["kind"] = _TYPES[kind]
    return b


def _contact(v):
    b = v["body"]
    at = v["at"]
    if v["kind"]=="FIGHT":
        redirect.validate_initial(b)
        t = b["front"]["battle"]
        owner = encounter.foe(t["active"])
        targets = {k:u for k,u in t["units"].items() if u["side"]==owner and u["role"]!="rear"}
        require(targets and {u["origin"] for u in targets.values()}=={at}
                and not v["extras"] and b["phase"] in ("FIRE","ASSIGN"),"DB_CONTACT")
        return owner,targets,t["units"],{u["origin"] for u in t["units"].values()}
    patrol.validate_initial(b)
    patrol.validate(b)
    owner = encounter.foe(b["active"])
    require(len(b["units"])<512 and all(u["kind"]!="dummy"
            and (u["kind"] not in ("light","motor") or u["motor"]) for u in b["units"].values())
            and type(b["excluded"]) is list and all(token(i) for i in b["excluded"]),
            "DB_PATROL")
    for uid,kind in v["extras"].items():
        u = b["units"].get(uid)
        require(u and token(kind) and kind in _TYPES and u["side"]==b["active"]
                and u["kind"]=="line" and u["motor"] and (kind!="L6" or u["side"]=="AX")
                and (kind!="STUART" or u["side"]=="CW"),"DB_SUPPLEMENT")
    # Expansion can exceed AN's enumeration bound even on a valid base.
    # Check now, before advertising either construction decision.
    if v["edition"]=="ERRATA" and v["extras"]:
        patrol.validate_initial(_project(v))
    targets = patrol._combat({k:u for k,u in b["units"].items() if u["side"]==owner and u["at"]==at})
    return owner,targets,b["units"],set(b["cells"])


def _check(v):
    require(type(v) is dict and v.keys()=={"kind","body","at","proof","edition","crew","limit",
            "price","stock","room","claims","tag","prior","extras"}
            and token(v["proof"]) and re.fullmatch("[a-f0-9]{64}",v["proof"])
            and v["kind"] in ("SCOUT","FIGHT") and type(v["body"]) is dict
            and v["edition"] in ("COMMON","ERRATA","BODY") and token(v["at"]) and token(v["tag"])
            and type(v["extras"]) is dict and type(v["crew"]) is dict and v["crew"]
            and integer(v["limit"],1) and integer(v["price"],1) and integer(v["stock"])
            and integer(v["room"]) and type(v["prior"]) is dict and len(v["prior"])<=v["limit"]
            and type(v["claims"]) is list and 0<len(v["claims"])<=128,"DB_CONTRACT")
    owner,targets,units,sites = _contact(v)
    require(v["tag"] not in units and all(k in targets and _nat(owner,n) for k,n in v["crew"].items())
            and len(v["crew"])*len(v["claims"])<=4096,"DB_CREW")
    for site,r in v["prior"].items():
        require(token(site) and (site not in sites or site==v["at"])
                and type(r) is list and len(r)==3 and _nat(owner,r[0]) and r[0]!="IT"
                and token(r[1]) and integer(r[2],1) and len(canonical(r))<2048,"DB_HISTORY")
    require(all(type(c) is list and len(c)==2 and token(c[0]) and integer(c[1],1)
                and len(canonical(c))<2048 for c in v["claims"])
            and len(set(map(canonical,v["claims"])))==len(v["claims"]),"DB_CLAIMS")
    return owner


def opening(v,*,expected):
    v = deepcopy(v)
    require(digest(v)==expected,"DB_SOURCE")
    try:
        owner = _check(v)
    except (IndexError,KeyError,TypeError,AttributeError) as exc:
        raise ValueError("DB_SHAPE") from exc
    return dict(plan=v,pin=expected,owner=owner,phase="BUILD",body=None,removed=None,ledger=[],
                markers=deepcopy(v["prior"]),stock=v["stock"],room=v["room"],sent={})


def _build(s,op,args):
    v = s["plan"]
    site = v["at"]
    if op=="BUILD":
        builder,label,n = args
        s["markers"][site] = [v["crew"][builder],label,n]
        s["stock"]-=v["price"]
        s["room"]-=1
    b = s["body"] = _project(v)
    if v["kind"]=="SCOUT":
        if site in s["markers"]:
            _,label,n = s["markers"][site]
            # Only the reporting adapter sees this marker. It cannot pay
            # for any loss, supply personnel, or displace a real ID.
            b["units"][v["tag"]] = dict(kind="dummy",designation=label,cover=n,side=s["owner"],
                    battalion=True,motor=True,cpa=0,training=False,cohesion=0,spent="0",at=site,steps=1)
        patrol.validate_initial(b)
    s["phase"] = b["phase"]


def choices(s,actor):
    v,b = s["plan"],s["body"]
    if s["phase"]=="BUILD":
        if actor!=s["owner"]:
            return
        if (s["stock"]>=v["price"] and s["room"] and v["at"] not in s["markers"]
                and len(s["markers"])<v["limit"]):
            for k,nation in sorted(v["crew"].items()):
                if nation!="IT":
                    for label,count in v["claims"]:
                        yield "BUILD",[k,label,count]
        yield "PASS",[]
        return
    if v["kind"]=="FIGHT":
        yield from redirect.choices(b,actor)
        return
    for op,args in patrol.choices(b,actor):
        if op=="REPORT" and args[0]==v["tag"] and args[1]!=s["markers"][v["at"]][2]:
            continue
        if op=="PATROL" and any(s["sent"].get(k,0)+n>v["body"]["units"][k]["steps"]
                               for k,n in args[1].items()):
            continue
        yield op,args


def _fire(s,actor,op,args,roll):
    b = s["body"]
    target = s["plan"]["at"]
    screened = target in s["markers"]
    redirect.apply(b,actor,op,args,roll,screened=screened)
    if not screened:
        return
    if b["phase"]=="REDIRECT":
        attacker = b["front"]["battle"]["active"]
        redirect.apply(b,attacker,"TRANSFER",[0],roll,screened=True)
        reason = "UNARMORED"
    else:
        r = b["report"]
        if not r:
            return
        battle = b["front"]["battle"]
        left = r["survivors"][s["owner"]]
        if r["shots"][battle["active"]] and not any(battle["units"][k]["armor"] for k in left):
            reason = "DEPLETED"
        elif r["result"]:
            reason = "CLOSE"
        else:
            return
    del s["markers"][target]
    s.update(removed=reason,room=s["room"]+1)


def _step(s,actor,op,args,roll):
    require(actor in SIDES and token(op) and type(args) is list and any(
            x==op and canonical(a)==canonical(args) for x,a in choices(s,actor)),"DB_ORDER")
    if s["phase"]=="BUILD":
        _build(s,op,args)
        return
    b = s["body"]
    if s["plan"]["kind"]=="FIGHT":
        _fire(s,actor,op,deepcopy(args),roll)
    else:
        if op=="PATROL":
            for k,n in args[1].items():
                s["sent"][k]=s["sent"].get(k,0)+n
        patrol.apply(b,actor,op,deepcopy(args),roll)
        v = s["plan"]
        if v["tag"] in b["units"] and not patrol._combat({
                k:u for k,u in b["units"].items() if u["at"]==v["at"] and u["side"]==s["owner"]}):
            # Keep the construction record. Once unsupported, the marker
            # cannot occupy or block a path on the patrol board.
            del b["units"][v["tag"]]
        patrol.validate(b)
    s["phase"] = b["phase"]


def apply(s,actor,op,args,roll):
    dice = []
    def draw(n):
        result = roll(n)
        require(integer(result,1) and result<=n,"DB_ROLL")
        dice.append([n,result])
        return result

    proposed = deepcopy(s)
    _step(proposed,actor,op,args,draw)
    proposed["ledger"].append([actor,op,deepcopy(args),dice])
    s.update(proposed)


def validate(s):
    try:
        require(type(s["ledger"]) is list,"DB_EVENTS")
        check = opening(s["plan"],expected=s["pin"])
        for row in s["ledger"]:
            require(type(row) is list and len(row)==4 and type(row[3]) is list,"DB_RECORD")
            stream = iter(row[3])
            def draw(n):
                item = next(stream,None)
                require(type(item) is list and len(item)==2 and integer(item[0]) and item[0]==n
                        and integer(item[1],1) and item[1]<=n,"DB_ROLL")
                return item[1]
            _step(check,*row[:3],draw)
            require(not list(stream),"DB_UNUSED")
        check["ledger"]=s["ledger"]
        require(canonical(s)==canonical(check),"DB_LEDGER")
    except (IndexError,KeyError,TypeError,AttributeError) as exc:
        raise ValueError("DB_STATE") from exc


def observe(s,actor):
    b = s["body"]
    v = s["plan"]
    if b is None:
        out = dict(phase=s["phase"])
    elif v["kind"]=="SCOUT":
        out = patrol.observe(b,actor)
    else:
        out = redirect.observe(b,actor)
    if actor==s["owner"]:
        out.update(markers=s["markers"],stock=s["stock"],room=s["room"],removed=s["removed"])
    return deepcopy(out)


def release(bundle,*,expected):
    from .engine import restore
    game = restore(bundle,expected=expected)
    s = game.state
    require(bundle["domain"]==name and s["phase"] in _DONE,"DB_INCOMPLETE")
    v,b = s["plan"],s["body"]
    out = dict(proof=expected,strict=False,ranked=False,markers=s["markers"],removed=s["removed"],
               stock=s["stock"],room=s["room"],phase=s["phase"],at=v["at"],owner=s["owner"])
    if v["kind"]=="FIGHT":
        out.update(combat=b["report"],transfer=b["transfer"])
    else:
        units = {k:u for k,u in b["units"].items() if k!=v["tag"]}
        for k in v["extras"].keys() & units.keys():
            units[k]["kind"]=v["body"]["units"][k]["kind"]
        out.update(units=units,prisoners=b["prisoners"],stores=b["cells"],next=b["next"],
                   reports=b["reports"],sent=s["sent"])
    return out
