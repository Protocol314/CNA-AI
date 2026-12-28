"""FB. Conditional combat assignment for the halted foot battalion, before the CRT."""
from copy import deepcopy
from itertools import combinations

from . import front_approach,fronts,initial,loadout,opening_ready,sheet_distance,strength
from . import weapon_profiles
from .kernel import SIDES,canonical,digest,integer,require,token


name="FB/front-commitment-v1"
_SEQUENCE=(("POSTURE","BACK"),("FIRE","NO_FIRE"),("RETREAT","STAND"))
_PHASES=[s for s,_ in _SEQUENCE]+["SEAL"]


def _fan(grid,origin,targets):
    require(type(targets) is list and 1<=len(targets)<=2 and targets==sorted(set(targets))
            and all(sheet_distance.distance(grid,x,y)==1 for x,y in
                    combinations([origin]+targets,2)),"UNRESOLVED_FB_FAN")
    return [[x,y] for x,y in combinations([origin]+targets,2)]


def _isolated(grid,army,mover,targets):
    for k,u in army.items():
        if k!=mover and u["side"]=="CW":
            require(all(sheet_distance.distance(grid,u["at"],x)>1 for x in targets),
                    "UNRESOLVED_FB_SUPPORT")


def _weapon(lot,char,systems):
    nation=char["nation"]
    raw=systems.get(nation,{}).get(lot["model"])
    require(raw is not None,"FB_WEAPON")
    w=weapon_profiles.at(raw,1,1)
    require(w and w["model"]==lot["model"] and w["nation"]==nation and not w["flags"]
            and set(w["unknown"])<={"vulnerability"} and not w["conditional"]
            and integer(lot["qty"],1) and not char["reserve_weapons"],"FB_MODEL")
    original=loadout._lot(char,[lot["model"],lot["qty"],None],deepcopy(w),None)
    require(canonical(lot)==canonical(original) and lot["transport"]=="ORGANIC"
            and lot["slot"]==w["role"] and lot["land"]==lot["qty"],"FB_LOAD")
    return w


def _card(q,k,systems,attack=False):
    actor=q["army"]["units"][k]
    row=q["loads"]["units"][k]
    mark=q["marks"]["units"][k]
    char=q["catalog"]["index"][row["nation"]][row["code"]]
    require(not actor["holds"] and row["audit"] in ("NONE","CHECKED")
            and set(row["issues"])<={"PARTIAL_RATING"} and not char["ambiguous"]
            and not char["emplaced"] and mark["role"]==char["role"],"FB_FACE")
    gear=[_weapon(x,char,systems) for x in row["lots"]]
    role=char["role"]
    if role=="HQ" and not gear:
        require(not attack and (char["ratings"]["defense"] is None
                or "defense" in char["conditional"]),"UNRESOLVED_FB_HEAD")
        return None
    n=row["toe"]
    require(integer(n,1) and n<=64,"FB_STRENGTH")
    if gear:
        require(not attack and sum(t["qty"] for t in row["lots"])==n,"FB_WEAPONS")
        if role in ("ARB","ATC","HQ"):
            require(all(w["role"]==("AT" if role=="ATC" else "AR") for w in gear),"FB_REAR")
            return "BACK"
    require(mark["level"]=="battalion" and mark["stack"]>=1 and actor["current"]==n
            and actor["maximum"]==n and role in ("INB","TKB"),"UNRESOLVED_FB_UNIT")
    if role=="INB":
        require(not gear and not char["conditional"],"FB_INFANTRY")
        ratings=char["ratings"]
    else:
        require(len(gear)==1 and gear[0]["role"]=="TK"
                and integer(gear[0]["ratings"]["armor"],1),"FB_ARMOR")
        ratings=gear[0]["ratings"]
    rate=ratings["attack" if attack else "defense"]
    require(integer(rate,1) and not (attack and role!="INB"),"FB_RATE")
    return dict(side=actor["side"],origin=actor["at"],steps=n,gun=0,anti=ratings["anti"] or 0,
                armor=ratings["armor"] or 0,role="armor" if role=="TKB" else "line",close=rate,
                arrived=False,pinned=False)


def _build(v,expected):
    r=front_approach.release(v["approach"],v["contact"],expected=digest(v["contact"]))
    return _formation(v,r,expected)


def _formation(v,r,expected):
    require(type(v["threshold"]) is int and v["threshold"]<0 and v["fuel"]=="ASSUMED"
            and type(v["systems"]) is dict,"FB_LIMITS")
    cal=strength.calibrate(v["reading"],expected=digest(v["reading"]))
    a=v["approach"]
    q=a["source"]["source"]
    army=q["army"]["units"]
    k,origin,targets=r["member"],r["at"],r["duties"]
    grid=a["grid"]
    edges=_fan(grid,origin,targets)
    _isolated(grid,army,k,targets)
    require(r["supply"]=="ASSUMED" and r["cohesion"]==0,"FB_ENTRY")
    units={k:_card(q,k,v["systems"],True)|{"origin":origin}}
    require(units[k]["steps"]>=len(targets),"FB_SHARES")
    minimum={}
    back={}
    support={}
    for at in targets:
        line=armor=0
        rear=[]
        count=0
        for uid,u in sorted(army.items()):
            if u["at"]!=at:
                continue
            require(u["side"]=="AX","FB_SIDE")
            c=_card(q,uid,v["systems"])
            if c=="BACK":
                rear.append(uid)
            elif c:
                units[uid]=c
                count+=1
                if c["role"]=="armor":
                    armor+=c["steps"]
                else:
                    line+=c["steps"]
        require(count>0 and line>=armor and line>0,"UNRESOLVED_FB_COMBINED")
        minimum[at]=count
        support[at]=[line,armor]
        back[at]=rear
    p=dict(proof=expected,prior=r["seal"],entry=r,scale=cal["divisor"],threshold=v["threshold"],
           member=k,targets=targets.copy(),units=units,minimum=minimum,support=support,
           rear=back,edges=edges,grid=deepcopy(grid),fuel=v["fuel"],supply=r["supply"],
           strict="UNRESOLVED",activated=False)
    return p|dict(seal=digest(p))


def bind(v,*,expected):
    require(type(v) is dict and v.keys()=={"approach","contact","reading","threshold","systems","fuel"}
            and digest(v)==expected,"FB_INPUT")
    try:
        return _build(v,expected)
    except (KeyError,IndexError,TypeError,AttributeError) as exc:
        raise ValueError("FB_SCHEMA") from exc


def _powers(attack,defense,scale):
    return [strength.strength("CLOSE",x,scale,policy="CONTEXT",other=y)
            for x,y in ((attack,defense),(defense,attack))]


def _judge(p,parts):
    k=p["member"]
    table=p["units"]
    attacker=table[k]
    n=attacker["steps"]
    targets=p["targets"]
    require(type(parts) is list and len(parts)==len(targets) and all(integer(x,1) for x in parts)
            and sum(parts)<=n,"FB_SHARES")
    rows=[[k,at,0,x] for at,x in zip(targets,parts,strict=True)]
    rows.extend([key,c["origin"],0,c["steps"]] for key,c in table.items() if key!=k)
    by=fronts.partition(table,"CW",p["edges"],rows)
    require(set(targets)==by.keys(),"FB_COVER")
    probe=sum(parts)*2<n
    failed=[]
    detail={}
    for at in targets:
        pool=by[at]
        raw=[pool[k][1]*attacker["close"],
             sum(table[uid]["close"]*row[1] for uid,row in pool.items() if uid!=k)]
        power=_powers(*raw,p["scale"])
        diff=power[0]-power[1]
        if probe and diff<p["threshold"]:
            failed.append(at)
        detail[at]=dict(toe=pool[k][1],raw=raw,points=power,basic=diff)
    return dict(held=n-sum(parts),kind="PROBE" if probe else "ASSAULT",fronts=detail,failed=failed)


def _check(p):
    require(opening_ready._sealed(p) and p["activated"] is False and p["strict"]=="UNRESOLVED"
            and p["fuel"]==p["supply"]=="ASSUMED" and initial._hash(p["proof"])
            and opening_ready._sealed(p["entry"]) and p["entry"]["seal"]==p["prior"]
            and p["entry"]["duties"]==p["targets"] and p["entry"]["member"]==p["member"]
            and type(p["threshold"]) is int and p["threshold"]<0 and integer(p["scale"],2)
            and p["scale"]%2==0,"FB_PLAN")
    k=p["member"]
    entry=p["entry"]
    require(entry["supply"]==p["supply"] and entry["strict"]==p["strict"]
            and entry["activated"] is False and integer(entry["cohesion"]) and entry["cohesion"]==0
            and entry["support"].keys()==set(p["targets"])
            and all(initial._hash(entry[field]) for field in ("manifest","assignment","proof","source")),
            "FB_SOURCE")
    origin=entry["at"]
    group=p["units"]
    require(token(k) and p["edges"]==_fan(p["grid"],origin,p["targets"]) and group[k]["side"]=="CW"
            and group[k]["origin"]==origin and group[k]["role"]=="line"
            and group[k]["steps"]<=64 and all(u["side"]=="AX" and u["origin"] in p["targets"]
                for key,u in group.items() if key!=k),"FB_GROUP")
    require(p["minimum"].keys()==p["support"].keys()==p["rear"].keys()==set(p["targets"]),
            "FB_KEYS")
    used=set(group)
    for at in p["targets"]:
        rows=[u for u in group.values() if u["origin"]==at]
        guard=[sum(u["steps"] for u in rows if u["role"]==kind) for kind in ("line","armor")]
        guns=p["rear"][at]
        e=entry["support"][at]
        line={uid:c["steps"]*c["close"] for uid,c in group.items()
              if c["origin"]==at and c["role"]=="line"}
        front_approach._terrain(e["border"],moving=False)
        require(integer(e["points"],1) and integer(e["lower"],1)
                and canonical(line)==canonical(e["witnesses"]) and sum(line.values())==e["lower"],
                "FB_COVER")
        require(guard[0]>=guard[1] and guard[0]>0 and canonical(p["support"][at])==canonical(guard)
                and integer(p["minimum"][at],1) and p["minimum"][at]==len(rows)
                and type(guns) is list and all(map(token,guns)) and len(guns)==len(set(guns))
                and used.isdisjoint(guns),"FB_MINIMUM")
        used.update(guns)
    _judge(p,[1]*len(p["targets"]))


def opening(plan,*,expected):
    try:
        require(plan["seal"]==expected,"FB_PIN")
        _check(plan)
    except (KeyError,IndexError,TypeError,AttributeError) as exc:
        raise ValueError("FB_PLAN") from exc
    return dict(plan=deepcopy(plan),status="POSTURE",defend=False,parts=None,report=None)


def choices(s,actor):
    phase=s["status"]
    if phase=="SEAL":
        if actor=="AX" and not s["defend"]:
            yield "DEFEND",[]
        if actor=="CW" and s["parts"] is None:
            p=s["plan"]
            n=p["units"][p["member"]]["steps"]
            for i in range(1,n+1):
                if len(p["targets"])==1:
                    yield "PARTS",[i]
                else:
                    for j in range(1,n-i+1):
                        yield "PARTS",[i,j]
    elif actor=="AX":
        for key,op in _SEQUENCE:
            if phase==key:
                yield op,[]


def apply(s,actor,op,args,roll):
    require(actor in SIDES and any(canonical([op,args])==canonical([label,order])
            for label,order in choices(s,actor)),"FB_ORDER")
    if s["status"]!="SEAL":
        s["status"]=_PHASES[_PHASES.index(s["status"])+1]
        return
    if op=="DEFEND":
        s["defend"]=True
    else:
        s["parts"]=args.copy()
    if s["defend"] and s["parts"] is not None:
        s["report"]=_judge(s["plan"],s["parts"])
        s["status"]="SHORTFALL" if s["report"]["failed"] else "BASIC"


def validate(s):
    p=s["plan"]
    fresh=opening(p,expected=p["seal"])
    for stage,op in _SEQUENCE:
        if stage==s["status"]:
            break
        apply(fresh,"AX",op,[],None)
    if s["defend"]:
        apply(fresh,"AX","DEFEND",[],None)
    if s["parts"] is not None:
        apply(fresh,"CW","PARTS",s["parts"],None)
    require(canonical(s)==canonical(fresh),"FB_STATE")


def validate_initial(s):
    require(s["status"]=="POSTURE","FB_REPLAY")


def observe(s,actor):
    p=s["plan"]
    out=dict(status=s["status"] if s["status"] in _PHASES else "CLOSED",targets=p["targets"].copy())
    if actor=="CW":
        out.update(member=p["member"],toe=p["units"][p["member"]]["steps"],parts=deepcopy(s["parts"]))
    else:
        out.update(defend=s["defend"],rear=deepcopy(p["rear"]))
    return out


def _inspect(plan,cp,*,expected):
    """Host-only receipt. The caller must hold the plan bound to the FA replay."""
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name and
            canonical(cp.get("start"))==canonical(opening(plan,expected=plan["seal"])),"FB_REBIND")
    s=engine.restore(cp,expected=expected).state
    require(s["status"] in ("BASIC","SHORTFALL"),"FB_INCOMPLETE")
    r={key:s[key] for key in ("status","parts","report")}
    r.update(proof=expected,prior=plan["prior"],plan=plan["seal"],minimum=deepcopy(plan["minimum"]),
             strict="UNRESOLVED",activated=False,supply=plan["supply"],fuel=plan["fuel"])
    return r|dict(seal=digest(r))


def release(v,cp,*,expected):
    return _inspect(bind(v,expected=digest(v)),cp,expected=expected)
