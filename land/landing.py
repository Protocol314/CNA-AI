"""CZ. A single landing detachment taking over the exact CY assignment window."""
from copy import deepcopy
from hashlib import sha256
import json
import re

from . import commando, fleet, naval, special
from .kernel import canonical,digest,integer,require,token

name = "CZ/landing-v1"


def _check(v,navy):
    b = navy["board"]
    os = b["stage"]
    require(navy["phase"]=="ASSIGN" and not b["orders"],"CZ_WINDOW")
    require(type(v) is dict and set(v)=={"kind","proof","effect","site","motor","home_since",
            "terrain","mp","cpa","forced","loss","toe","maximum","reserve","trained","mission","rules"}
            and v["kind"] in ("SAS","LAY") and token(v["proof"]) and re.fullmatch("[0-9a-f]{64}",v["proof"])
            and v["effect"] in ("COMMON","ADDENDUM") and token(v["site"]) and v["site"] in b["sea"]
            and type(v["motor"]) is type(v["forced"]) is bool
            and all(integer(v[k]) for k in ("loss","reserve","trained","terrain"))
            and all(integer(v[k],1) for k in ("toe","maximum","home_since","cpa","mp"))
            and v["loss"]<=v["toe"]<=v["maximum"]<=256 and v["home_since"]<=os,"CZ_JOB")
    r = v["rules"]
    require(type(r) is dict and all(integer(r.get(k),1) for k in
            ("base","supply_duration","sea_block","sea_cost","training_period","replacement_cost"))
            and r["supply_duration"]<=333,"CZ_RULE")
    if v["kind"]=="LAY":
        require(v["mission"] is None,"CZ_LAY")
    else:
        w = v["mission"]
        require(v["terrain"]==0 and not v["forced"] and v["cpa"]==r["base"]
                and type(w) is dict and set(w)=={"dates","previous","stages","air"}
                and type(w["stages"]) is list and len(w["stages"])==1
                and type(w["stages"][0]) is dict and w["stages"][0].get("before")==0,
                "CZ_SAS")


def _mission(v,os):
    return dict(v["mission"],proof=v["proof"],first=os-1,mode="sea",motor=False,
                coastal=True,distance=v["mp"],rules=v["rules"],toe=v["toe"],maximum=v["maximum"],
                trained=v["trained"],reserve=v["reserve"],loss=v["loss"],refit=False)


def _quote(v,navy):
    b = navy["board"]
    os = b["stage"]
    cell = b["sea"][v["site"]]
    lay = v["kind"]=="LAY"
    if (v["motor"] or not cell["coastal"] or not cell["distance"] or
            cell["distance"]>b["rules"]["range"] or lay and v["home_since"]>3*((os-1)//3)-2):
        return None,None
    distance = cell["distance"] if lay else v["mp"]
    try:
        q = special.deploy(v["kind"],"sea",distance,v["rules"],home=True,ready=True,
                           coastal=True,terrain=v["terrain"])
        if q["cost"]>v["cpa"]:
            return None,"UNRESOLVED_CZ_EXCESS"
        if not lay:
            data = _mission(v,os)
            commando.opening(data,expected=digest(data))
    except ValueError as e:
        if str(e) in ("UNRESOLVED_AU_LAY_SEA_ROUNDING","UNRESOLVED_CS_COHESION"):
            return None,str(e)
        raise
    return q,None


def _initial(source):
    bundle = json.loads(source)
    v,navy = bundle["job"],bundle["initial"]
    quote,held = _quote(v,navy)
    return dict(source=source,manifest=sha256(source.encode()).hexdigest(),navy=navy,
                phase="BERTH",quote=quote,held=held,carrier=None,sortie=None,spent=0,raid=None,
                retreated=False,toe=v["toe"],reserve=v["reserve"],supplied=[],actions=[])


def _opening(cp,v):
    from . import engine
    require(type(cp) is dict and cp.get("domain")==naval.name,"CZ_PARENT")
    navy = engine.restore(cp,expected=digest(cp)).state
    _check(v,navy)
    return _initial(canonical(dict(parent=cp,initial=navy,job=v)).decode())


def from_fleet(checkpoint,v,*,expected):
    from . import engine
    require(digest([checkpoint,v])==expected,"CZ_MANIFEST")
    start = _opening(checkpoint,v)
    return engine.Engine(name,start,checkpoint["seed"])


def initial_cursor(s,seed):
    parent = json.loads(s["source"])["parent"]
    require(parent["seed"]==seed,"CZ_SEED")
    return parent["record"]["cursor"]


def validate_initial(s):
    data = json.loads(s["source"])
    require(canonical(s)==canonical(_opening(data["parent"],data["job"])),"CZ_LINK")


def _maximum(s,v):
    r = v["rules"]
    if not s["toe"] or v["trained"]<r["training_period"]:
        return 0
    return min(v["maximum"]-s["toe"],s["reserve"]//r["replacement_cost"])


def choices(s,actor):
    p = s["phase"]
    if p=="LOSS":
        yield from naval.choices(s["navy"],actor)
    if actor!="CW":
        return
    v = json.loads(s["source"])["job"]
    if p=="BERTH":
        if s["quote"]:
            b = s["navy"]["board"]
            for k in sorted(fleet._survivors(b)):
                if b["ships"][k]["at"]=="HOME" and v["site"] in fleet._destinations(b,k):
                    yield "EMBARK",[k]
        yield "CANCEL",[]
    elif p=="RAID":
        yield from commando.choices(s["raid"],actor)
    elif p=="SHORE":
        if not v["forced"]:
            yield "STAY",[]
        yield "RETURN",[]
    elif p=="REFIT":
        for n in range(_maximum(s,v)+1):
            yield "REFIT",[n]


def observe(s,actor):
    if actor=="AX":
        return naval.observe(s["navy"],actor) if s["phase"]=="LOSS" else {}
    own = {k:s[k] for k in ("phase","held","carrier","sortie","spent","toe","reserve",
                            "supplied","quote","retreated")}
    if s["raid"] is not None:
        own["hidden"] = bool(s["toe"] and s["raid"]["hidden"])
        if s["phase"]!="RAID":
            own.update(phase="CLOSED",held=None)
    return own


def _land(s,v):
    navy = s["navy"]
    if navy["phase"]=="UNRESOLVED":
        s.update(phase="UNRESOLVED",held=navy["held"])
        return
    if navy["phase"]=="LOSS":
        s["phase"] = "LOSS"
        return
    require(navy["phase"]=="BARRAGE","CZ_TIMING")
    os = navy["board"]["stage"]
    ship = deepcopy(navy["board"]["ships"][s["carrier"]])
    require(ship["at"]==v["site"],"CZ_SITE")
    s["sortie"] = ship
    if not ship["gun"]:
        if v["effect"]=="ADDENDUM":
            s.update(toe=0,phase="SUNK")
        else:
            s.update(toe=None,phase="UNRESOLVED",held="UNRESOLVED_CZ_ADDENDUM")
        return
    s["spent"] = s["quote"]["cost"]
    s["supplied"] = list(range(os,min(334,os+s["quote"]["supplied"])))
    if v["kind"]=="LAY":
        s["toe"] -= v["loss"]
        s["phase"] = "SHORE" if s["toe"] else "LOST"
        if not s["toe"]:
            s["supplied"] = []
    else:
        data = _mission(v,os)
        s["raid"] = commando.opening(data,expected=digest(data))
        s["phase"] = "RAID"


def _step(s,actor,op,args,roll):
    v = json.loads(s["source"])["job"]
    if op=="CANCEL":
        s["phase"] = "CANCELLED"
    elif op in ("EMBARK","HIT"):
        navy = s["navy"]
        if op=="EMBARK":
            s["carrier"] = args[0]
            naval.apply(navy,actor,"ASSIGN",[args[0],v["site"]],roll)
            if navy["phase"]=="ASSIGN":
                naval.apply(navy,actor,"RECALL",[],roll)
        else:
            naval.apply(navy,actor,"HIT",args,roll)
        naval.validate(navy)
        _land(s,v)
    elif op=="STAY":
        s["phase"] = "LANDED"
    elif op=="RETURN":
        result = special.reembark(ship_here=s["sortie"]["at"]==v["site"],coastal=True,
                                  forced=v["forced"])
        s["sortie"].update(at="HOME",sea=0)
        s.update(retreated=result["retreat_satisfied"],supplied=[],
                 phase="REFIT" if _maximum(s,v) else "HOME")
    elif op=="REFIT":
        n, = args
        if n:
            s["reserve"] -= special.replenish("LAY",n,v["rules"],lost=v["maximum"]-s["toe"],
                                              available=s["reserve"],trained=v["trained"],home=True)
            s["toe"] += n
        s["phase"] = "HOME"
    else:
        raid = s["raid"]
        commando.apply(raid,actor,op,args,roll)
        commando.validate(raid)
        s.update(spent=raid["spent"],toe=raid["toe"])
        if not s["toe"]:
            s["supplied"] = []
        if raid["phase"]=="UNRESOLVED":
            s.update(phase="UNRESOLVED",held="UNRESOLVED_CZ_RAID")
        else:
            s["phase"] = "LANDED" if s["toe"] else "LOST"


def apply(s,actor,op,args,roll):
    require((op,args) in choices(s,actor),"CZ_ORDER")
    tape = []

    def draw(faces):
        value = roll(faces)
        require(integer(value,1) and value<=faces,"CZ_DIE")
        tape.append([faces,value])
        return value

    _step(s,actor,op,args,draw)
    s["actions"].append([actor,op,deepcopy(args),tape])


def validate(s):
    require(type(s) is dict and type(s.get("source")) is str and
            sha256(s["source"].encode()).hexdigest()==s.get("manifest")
            and type(s.get("actions")) is list and len(s["actions"])<=150,"CZ_STATE")
    other = _initial(s["source"])
    for actor,op,args,dice in s["actions"]:
        tape = iter(dice)

        def again(faces):
            pair = next(tape,None)
            require(type(pair) is list and len(pair)==2 and pair[0]==faces,"CZ_TAPE")
            return pair[1]

        apply(other,actor,op,args,again)
    require(canonical(other)==canonical(s),"CZ_HISTORY")


def release(checkpoint,*,expected):
    """The sortie is authoritative after return. Consume its prior order once."""
    from . import engine
    require(type(checkpoint) is dict and checkpoint.get("domain")==name,"CZ_CHILD")
    s = engine.restore(checkpoint,expected=expected).state
    require(s["phase"] in ("HOME","SUNK","LANDED","LOST"),"CZ_PENDING")
    b = deepcopy(s["navy"]["board"])
    k = s["carrier"]
    b["ships"][k] = s["sortie"]
    if k in b["orders"]:
        b["orders"][k] = s["sortie"]["at"]
    fleet.validate(b)
    hidden = bool(s["toe"] and s["raid"] and s["raid"]["hidden"])
    escort = json.loads(s["raid"]["source"])["stages"][0]["escort"] if hidden else None
    # The prior CY state is evidence for the exposure, not a second live branch.
    return dict(proof=expected,os=b["stage"],board=b,carrier=k,at=s["sortie"]["at"],
                phase=s["phase"],toe=s["toe"],spent=s["spent"],reserve=s["reserve"],
                retreated=s["retreated"],supplied=s["supplied"],hidden=hidden,escort=escort)
