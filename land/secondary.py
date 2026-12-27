"""CR. Sealed artillery orders against specified secondary ground targets.

The host provides a finite set of plans with certified edges, eligible
counters and prepaid supply capacity. No aircraft or port effects. A held
receipt preserves the two commitments and rolls without committing damage.
"""
from collections import Counter
from copy import deepcopy
import re

from . import engineers, infrastructure
from .kernel import SIDES, canonical, digest, integer, require, token

name = "CR/secondary-v1"
_ROUTES = ("none","intact","gap","damaged")
_WORK = ("NONE","TEMP","MAJOR")
_SITE = {"owner","fort","original","city","prior","road","rail","workshop","damaged","disabled"}
_INPUT = {"proof","stamp","rules","edition","cap","sites","guns","adjacent","plans"}


def _rules(r):
    require(type(r) is dict and r.keys()=={"faces","divisor","normal","top","repair",
            "printed","tail","step","upper"} and all(integer(r[k],1) for k in
            ("faces","divisor","normal","top","step")) and 2<=r["faces"]<=9
            and r["top"]>=r["normal"] and type(r["repair"]) is list
            and len(r["repair"])==r["top"]+1 and r["repair"][0]==0
            and all(integer(k) for k in r["repair"]),"CR_RULES")
    rows,tail = r["printed"],r["tail"]
    require(type(rows) is list and len(rows)>1 and type(tail) is list and len(tail)==2
            and integer(tail[0]) and tail[0]<len(rows) and integer(tail[1],1)
            and all(type(t) is list and all(integer(x,1) for x in t) and len(set(t))==len(t)
                    for t in rows),"CR_LABELS")
    codes = {10*i+j for i in range(1,r["faces"]+1) for j in range(1,r["faces"]+1)}
    require(type(r["upper"]) is dict and r["upper"].keys()=={"fort","road","rail"}
            and all(type(t) is list and len(t)==len(rows) and
                    all(integer(q) and (q in codes or q==0) for q in t)
                    and t==sorted(t,reverse=True) for t in r["upper"].values()),"CR_HIT_TABLE")


def columns(r,power):
    """Do not silently fix a misprinted middle header or its open tail."""
    _rules(r)
    require(integer(power,1),"CR_POWER")
    at,start = r["tail"]
    earlier = [i for i,band in enumerate(r["printed"]) if power in band or i==at and power>=start]
    return dict(printed=earlier,proposal=min(len(r["printed"])-1,(power-1)//r["step"]))


def hit(r,kind,index,dice):
    _rules(r)
    require(kind in ("fort","rail","road","workshop") and integer(index) and index<len(r["printed"])
            and type(dice) is list and len(dice)==2 and all(integer(x,1) and x<=r["faces"]
            for x in dice),"CR_ROLL")
    key = "fort" if kind=="workshop" else kind
    return 10*dice[0]+dice[1]>r["upper"][key][index]


def _check_site(s,r):
    require(type(s) is dict and s.keys()==_SITE and s["owner"] in SIDES
            and all(type(s[k]) is bool for k in ("city","damaged","disabled"))
            and all(integer(s[k]) for k in ("fort","prior","original"))
            and s["fort"]+s["prior"]<=s["original"]<=(r["top"] if s["city"] else r["normal"])
            and s["road"] in _ROUTES and s["rail"] in _ROUTES and s["workshop"] in _WORK,
            "CR_SITE")
    require((s["workshop"]!="MAJOR" or s["city"]) and
            (not s["damaged"] or s["city"] and s["workshop"]!="NONE") and
            (not s["disabled"] or not s["city"] and s["workshop"]=="TEMP")
            and (not s["city"] or s["original"]>0 and (s["fort"]==s["original"]
                 or s["workshop"]=="NONE" or s["damaged"])),"CR_WORKSHOP")


def _available(site,kind):
    if kind=="fort":
        return site["fort"]>0
    if kind=="workshop":
        return not site["city"] and site["workshop"]=="TEMP" and not site["disabled"]
    return site[kind]=="intact"


def _plan(v,side,items):
    require(type(items) is list and items,"CR_PLAN")
    paid,spent = Counter(),Counter()
    used,back = set(),set()
    schedule,hold = [],False
    for item in items:
        require(type(item) is dict and item.keys()=={"kind","target","fire"} and
                item["kind"] in ("road","rail","fort","workshop") and token(item["target"])
                and item["target"] in v["sites"] and type(item["fire"]) is dict and item["fire"],
                "CR_MISSION")
        kind,key,fire = item["kind"],item["target"],item["fire"]
        target = v["sites"][key]
        require(target["owner"]!=side and _available(target,kind),"CR_TARGET")
        origins,raw,restricted = set(),0,False
        for uid,n in fire.items():
            require(uid in v["guns"] and integer(n,1),"CR_GUN")
            g = v["guns"][uid]
            origin = g["at"]
            require(g["side"]==side and key in v["adjacent"][origin],"CR_ADJACENT")
            if not g["forward"]:
                require(len(fire)==1 and uid not in back,"CR_BACK")
                back.add(uid)
            restricted |= g["italian"]
            spent[uid] += n
            paid[uid] += g["price"]*n
            require(spent[uid]<=g["steps"] and paid[uid]<=g["stock"],"CR_SUPPLY")
            raw += g["rating"]*n
            origins.add(origin)
        require(not restricted or len(origins)==1,"CR_ITALIAN")
        for at in origins:
            require((at,key,kind) not in used,"CR_REPEAT")
            used.add((at,key,kind))
        power,low = divmod(raw,v["rules"]["divisor"])
        if low:
            hold = True
            continue
        compare = columns(v["rules"],power)
        slot = compare["proposal"]
        if v["edition"]=="COMMON" and compare["printed"]!=[slot]:
            hold = True
        schedule.append([key,kind,sorted(origins),power,slot])
    return None if hold else dict(cost=dict(paid),shots=sorted(schedule))


def _compile(v):
    require(type(v) is dict and v.keys()==_INPUT and token(v["proof"])
            and re.fullmatch("[0-9a-f]{64}",v["proof"]) and v["edition"] in ("COMMON","PROPOSAL")
            and v["cap"] in ("COMMON","STAGE","EACH") and type(v["stamp"]) is list
            and len(v["stamp"])==2 and all(integer(n,1) for n in v["stamp"])
            and v["stamp"][0]<=111 and v["stamp"][1]<=3,"CR_SOURCE")
    _rules(v["rules"])
    guns,sites,edges,options = (v[k] for k in ("guns","sites","adjacent","plans"))
    require(all(type(q) is dict for q in (guns,sites,edges,options)) and guns and sites
            and options.keys()==set(SIDES),"CR_INPUT")
    for key,s in sites.items():
        require(token(key),"CR_KEY")
        _check_site(s,v["rules"])
    for at,neighbors in edges.items():
        require(token(at) and type(neighbors) is list and len(neighbors)<=6 and all(token(q) and q!=at and q in sites
                for q in neighbors) and len(set(neighbors))==len(neighbors),"CR_EDGE")
    occupied = {}
    for uid,g in guns.items():
        require(token(uid) and type(g) is dict and g.keys()=={"at","side","steps","rating","price",
                "stock","forward","italian"} and token(g["at"]) and g["at"] in edges
                and g["side"] in SIDES and type(g["forward"]) is bool and type(g["italian"]) is bool
                and (not g["italian"] or g["side"]=="AX") and integer(g["stock"])
                and all(integer(g[k],1) for k in ("steps","rating","price")),"CR_BATTERY")
        require(occupied.setdefault(g["at"],g["side"])==g["side"] and
                (g["at"] not in sites or sites[g["at"]]["owner"]==g["side"]),"CR_ORIGINS")
    require({g["at"] for g in guns.values()}==edges.keys(),"CR_ORIGINS")
    plans = {}
    for side,orders in options.items():
        require(type(orders) is dict and all(token(k) for k in orders),"CR_PLAN_ID")
        plans[side] = {k:_plan(v,side,p) for k,p in orders.items()}
    return plans


def opening(v,*,expected):
    require(digest(v)==expected,"CR_MANIFEST")
    plans = _compile(v)
    return dict(source=deepcopy(v),manifest=expected,plans=plans,committed={},phase="CHOOSE",
                sites=deepcopy(v["sites"]),stock={k:g["stock"] for k,g in v["guns"].items()},
                rolls=[],hold=None)


def validate_initial(s):
    require(canonical(opening(s["source"],expected=s["manifest"]))==canonical(s),"CR_INITIAL")


def choices(s,actor):
    if s["phase"]=="CHOOSE" and actor not in s["committed"]:
        yield "PASS",[]
        for key,p in sorted(s["plans"][actor].items()):
            if p is not None:
                yield "SEAL",[key]


def observe(s,actor):
    own = {k:n for k,n in s["stock"].items() if s["source"]["guns"][k]["side"]==actor}
    return dict(phase=s["phase"],stock=own,hold=s["hold"],locked=actor in s["committed"],
                disputed=sorted(k for k,v in s["plans"][actor].items() if v is None))


def _settle(v,plans,committed,roll):
    sites = deepcopy(v["sites"])
    stock = {k:g["stock"] for k,g in v["guns"].items()}
    out = dict(phase="CHOOSE",sites=sites,stock=stock,rolls=[],hold=None)
    if len(committed)!=len(SIDES):
        return out
    missions,paid = [],{}
    for side in SIDES:
        if committed[side] is not None:
            p = plans[side][committed[side]]
            missions += p["shots"]
            paid.update(p["cost"])
    hits = Counter()
    for at,kind,origins,power,col in sorted(missions):
        dice = [roll(v["rules"]["faces"]) for _ in range(2)]
        success = hit(v["rules"],kind,col,dice)
        out["rolls"].append([at,kind,origins,power,col,dice,success])
        if success:
            hits[at,kind] += 1
    reductions = {}
    for (at,kind),count in hits.items():
        if kind!="fort":
            continue
        s = sites[at]
        all_hits = min(count,s["fort"])
        limited = min(all_hits,max(0,1-s["prior"]))
        if v["cap"]=="COMMON" and limited!=all_hits:
            return out|dict(phase="HELD",hold="UNRESOLVED_CR_CAP")
        reductions[at] = limited if v["cap"]=="STAGE" else all_hits
    for k,n in paid.items():
        stock[k] -= n
    for at,kind in hits:
        s = sites[at]
        if kind=="fort":
            s["prior"] += reductions[at]
            s["fort"] -= reductions[at]
            if s["city"] and s["workshop"]!="NONE" and reductions[at]:
                s["damaged"] = True
        elif kind=="workshop":
            s["disabled"] = True
        else:
            s[kind] = "damaged"
    return out|dict(phase="DONE")


def validate(s):
    keys = {"source","manifest","plans","committed","phase","sites","stock","rolls","hold"}
    require(type(s) is dict and s.keys()==keys and digest(s["source"])==s["manifest"]
            and type(s["rolls"]) is list and type(s["committed"]) is dict
            and s["committed"].keys()<=set(SIDES),"CR_STATE")
    plans = _compile(s["source"])
    require(canonical(s["plans"])==canonical(plans) and all(key is None or
            token(key) and plans[side].get(key) is not None for side,key in s["committed"].items()),
            "CR_CHOICE")
    try:
        tape = iter(d for line in s["rolls"] for d in line[5])
        current = _settle(s["source"],plans,s["committed"],lambda faces:next(tape))
        require(canonical(current)==canonical({k:s[k] for k in current}),"CR_RESULT")
    except (IndexError,KeyError,StopIteration,TypeError) as exc:
        raise ValueError("CR_TRACE") from exc


def apply(s,actor,op,args,dice):
    s["committed"][actor] = args[0] if op=="SEAL" else None
    s.update(_settle(s["source"],s["plans"],s["committed"],dice))


def after(s,key):
    """Host view of the broken-vehicle modifier, not authority to update another session."""
    validate(s)
    require(s["phase"]=="DONE" and token(key) and key in s["sites"],"CR_PENDING")
    site = s["sites"][key]
    damage = site["original"]-site["fort"]
    stop,modifier = None,None
    if site["workshop"]=="NONE":
        code = "NO_WORKSHOP"
    elif site["disabled"]:
        code,stop = "DISABLED",s["source"]["stamp"].copy()
    elif site["damaged"] and not damage:
        code = "UNRESOLVED"
    else:
        code = "CHECK_SERVICE"
        modifier = s["source"]["rules"]["repair"][damage if site["city"] else 0]
    road = site["road"]
    return dict(road="track" if road in ("gap","damaged") else road,
                rail=site["rail"],repair=code,modifier=modifier,blocked_at=stop,approved=False)


def _origin(v,expected,keys):
    from . import engine
    require(digest(v)==expected and type(v) is dict and v.keys()==keys and
            type(v["shot"]) is dict and v["shot"].get("domain")==name,"CR_TRANSFER")
    return engine.restore(v["shot"],expected=digest(v["shot"])).state


def handoff(v,*,expected):
    """Bind the external checkpoint AND the construction input to a host commitment."""
    return _project(_origin(v,expected,{"shot","site"}),v["site"])


def _project(s,site):
    """Project onto a matching CO work site. Does not spend or repair anything."""
    require(type(site) is dict and infrastructure._SITE<=site.keys()
            and site.keys()<=infrastructure._SITE|infrastructure._OPTIONAL,"CR_HANDOFF")
    key = site["at"]
    after(s,key)
    before,now = s["source"]["sites"][key],s["sites"][key]
    require(site["control"]==before["owner"] and site["occupied"] in (None,before["owner"])
            and site["terrain"] in engineers._TERRAIN and (site["terrain"]=="city")==before["city"]
            and all(integer(site[k]) for k in ("ammo","water","fuel","stores"))
            and all(type(site.get(k,False)) is bool for k in ("mine","dump","village","city_restored"))
            and site["railhead"] is False and (not site.get("city_restored") or
                before["city"] and before["fort"]==before["original"])
            and site["road"]==before["road"] and site["rail"]==before["rail"]
            and integer(site["fort"]) and site["fort"]==before["fort"]
            and integer(site.get("fort_original",0)) and site.get("fort_original",0)==before["original"]
            and site["facility"] is (before["workshop"]!="NONE")
            and site.get("facility_major",False) is (before["workshop"]=="MAJOR")
            and site.get("facility_damaged",False) is before["damaged"],"CR_STALE")
    next_site = deepcopy(site)
    next_site.update(road=now["road"],rail=now["rail"],fort=now["fort"])
    if now["damaged"]:
        next_site.update(facility_damaged=True)
    if now["city"] and now["fort"]<now["original"]:
        next_site.update(city_restored=False)
    return next_site


def rebuilt(v,*,expected):
    """Recheck a one-level city restoration, retaining the separate workshop debt."""
    from . import engine, works
    s = _origin(v,expected,{"site","receipt","shot"})
    before = _project(s,v["site"])
    key,cp = before["at"],v["receipt"]
    require(before["terrain"]=="city" and before.get("facility_damaged") and
            before["fort"]<before["fort_original"] and type(cp) is dict and cp.get("domain")==works.name,
            "CR_WORK_INPUT")
    job = engine.restore(cp,expected=digest(cp))
    block = cp["start"]
    gt,os = s["source"]["stamp"]
    require(block["actor"]==before["control"] and block["date"]==[gt+int(os==3),os%3+1]
            and canonical(block["sites"])==canonical({key:before}) and len(block["jobs"])==1,
            "CR_WORK_START")
    project, = block["jobs"].values()
    result = job.state
    require(project["kind"]=="fort" and project["at"]==key and result["phase"]=="C"
            and not result["current"] and result["history"] and result["history"][-1][-1]=="COMPLETE",
            "CR_WORK_END")
    done = result["sites"][key]
    require(done["fort"]==before["fort"]+1 and done["facility_damaged"]
            and done["fort_original"]==before["fort_original"],"CR_WORK_OUTPUT")
    return result["date"],dict(done,city_restored=done["fort"]==done["fort_original"])
