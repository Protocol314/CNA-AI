"""ED. One-to-one counter succession and conditional reassignment of existing units."""
from collections import defaultdict
from copy import deepcopy

from . import initial,service
from .entry_dates import _stamp
from .entry_identity import _date
from .kernel import SIDES,canonical,digest,integer,require,token


name="ED/counter-exchanges-v1"


def _fields(x,*fields):
    return type(x) is dict and x.keys()==set(fields)


def _chain(roster):
    for uid,p in roster.items():
        path={uid}
        k=p["parent"]
        while k is not None:
            require(token(k) and k in roster and k not in path and roster[k]["side"]==p["side"]
                    and (len(path)>1 or roster[k]["first"]<=p["linked"]),"ED_PARENT")
            path.add(k)
            k=roster[k]["parent"]


def _frame(v):
    require(_fields(v,"proof","units","cards","transfers","service")
            and initial._hash(v["proof"]) and v["units"] and v["cards"],"ED_FRAME")
    distinct=set()
    for group in ("units","cards","transfers","service"):
        ids=v[group]
        require(type(ids) is dict and all(map(token,ids)) and not distinct.intersection(ids),"ED_IDS")
        distinct.update(ids)
    roster,faces={},set()
    for k,p in v["units"].items():
        require(_fields(p,"side","face","first","parent","state","toe","carry")
                and token(p["face"]) and p["face"] not in faces and p["side"] in SIDES
                and _date(p["first"]) and initial._hash(p["carry"]) and integer(p["toe"])
                and p["state"] in ("LIVE","GONE","HELD")
                and (p["state"]!="GONE" or not p["toe"]),"ED_UNIT")
        faces.add(p["face"])
        roster[k]=dict(deepcopy(p),current=k,custody=None,linked=p["first"].copy())
    _chain(roster)
    targets,refs=set(),set()
    due=defaultdict(list)
    triggers=defaultdict(list)
    for alias,c in v["cards"].items():
        require(_fields(c,"unit","face","at","lead","host","authority")
                and token(c["unit"]) and c["unit"] in roster and c["unit"] not in targets
                and token(c["face"]) and c["face"] not in faces and initial._hash(c["authority"])
                and c["authority"] not in refs,"ED_COUNTER")
        k=c["unit"]
        p=roster[k]
        targets.add(k)
        faces.add(c["face"])
        refs.add(c["authority"])
        if c["at"] is not None:
            require(_stamp(c["at"]) and p["first"]<=c["at"]
                    and c["lead"] is None and c["host"] is None,"ED_DATE")
            due[p["side"],tuple(c["at"])].append(("fixed",alias))
        else:
            lead,host=c["lead"],c["host"]
            require(all(token(i) and i in roster and roster[i]["side"]==p["side"]
                        for i in (lead,host)) and len({lead,host,k})==3 and p["parent"]==host
                    and roster[lead]["parent"]!=host,"ED_TRIGGER")
            triggers[lead,host].append(alias)
    for key,t in v["transfers"].items():
        require(_fields(t,"unit","parent","at") and _stamp(t["at"])
                and all(token(k) and k in roster for k in (t["unit"],t["parent"])),"ED_LINK")
        due[roster[t["unit"]]["side"],tuple(t["at"])].append(("transfer",key))
    for key,e in v["service"].items():
        require(_fields(e,"target","at","check","prior") and _stamp(e["at"])
                and token(e["target"]) and e["target"] in v["cards"],"ED_SERVICE")
        uid=v["cards"][e["target"]]["unit"]
        require(roster[uid]["side"]=="CW","ED_SCHEDULE")
        due["CW",tuple(e["at"])].append(("service",key))
    return roster,due,triggers


def _service(s,key,at,occupied):
    e=s["source"]["service"][key]
    target=e["target"]
    k=s["source"]["cards"][target]["unit"]
    p=s["roster"][k]
    require(k not in occupied and p["current"]==target and s["changes"][target]<at,"ED_PREDECESSOR")
    occupied.add(k)
    if e["prior"] is None:
        require(p["state"]=="LIVE" and p["custody"] is None,"ED_WITHDRAW")
        if service._qualifies(e["check"]):
            p.update(state="AWAY",custody=key)
        else:
            p.update(state="LOST")
    else:
        prior=e["prior"]
        require(token(prior) and e["check"] is None and prior in s["source"]["service"]
                and prior not in s["attempts"] and p["state"] in ("AWAY","LOST"),"ED_RETURN")
        source=s["source"]["service"][prior]
        require(source["target"]==target and source["prior"] is None and source["at"]<at,
                "ED_REFERENCE")
        s["attempts"].append(prior)
        if p["state"]=="AWAY":
            require(p["custody"]==prior,"ED_CUSTODY")
            p.update(state="LIVE",custody=None)
            s["returns"][key]=prior


def _settle(s,orders,at,triggers):
    v,roster=s["source"],s["roster"]
    assigned,scheduled={},set()
    for kind,key in orders:
        if kind=="fixed":
            scheduled.add(key)
        if kind=="transfer":
            t=v["transfers"][key]
            k,parent=t["unit"],t["parent"]
            require(k not in assigned and roster[k]["parent"]!=parent,"ED_REPEATED")
            assigned[k]=parent
            for alias in triggers.get((k,parent),[]):
                if alias not in s["changes"]:
                    scheduled.add(alias)
    # Derive conditional orders from the original links before posting this slot.
    for alias in sorted(scheduled):
        c=v["cards"][alias]
        k=c["unit"]
        p=roster[k]
        require(p["current"]==k and p["first"]<=at,"ED_EARLY")
        if p["state"]!="LIVE":
            s["pending"][alias]=p["state"]
            continue
        if c["lead"] is not None:
            require(p["parent"]==c["host"] and k not in assigned,"ED_REASSIGN")
            require(all(i in s["changes"] for i in triggers.get((k,c["lead"]),[])),
                    "UNRESOLVED_ED_CASCADE")
            assigned[k]=c["lead"]
        s["retired"].append(p["face"])
        p.update(current=alias,face=c["face"])
        s["changes"][alias]=at.copy()
        del s["pending"][alias]
    for k,parent in assigned.items():
        p,q=roster[k],roster[parent]
        require(p["side"]==q["side"] and p["state"]==q["state"]=="LIVE"
                and max(p["first"],q["first"])<=at,"ED_AVAILABLE")
        p.update(parent=parent,linked=at.copy())
    _chain(roster)
    occupied=set(assigned)|set(assigned.values())
    for kind,key in sorted(orders):
        if kind=="service":
            _service(s,key,at,occupied)


def _build(v,used):
    roster,due,triggers=_frame(v)
    pending={k:"DATE" if t["at"] else "CONDITION" for k,t in v["cards"].items()}
    s=dict(source=v,proof=digest(v),roster=roster,used=used,next={},pending=pending,
           changes={},retired=[],attempts=[],returns={})
    for side in SIDES:
        slots=sorted(at for actor,at in due if actor==side)
        count=len(slots) if used is None else used[side]
        require(integer(count) and count<=len(slots),"ED_CURSOR")
        for at in slots[:count]:
            _settle(s,due[side,at],list(at),triggers)
        if count<len(slots):
            s["next"][side]=list(slots[count])
    s["status"]="OPEN" if s["next"] else "REVIEWED"
    s["retired"].sort()
    return s


def opening(v,*,expected):
    require(digest(v)==expected,"ED_PIN")
    _build(v,None)
    return _build(deepcopy(v),dict.fromkeys(SIDES,0))


def validate(s):
    require(type(s) is dict and type(s.get("used")) is dict and s["used"].keys()==set(SIDES)
            and "source" in s and canonical(s)==canonical(_build(s["source"],s["used"])),"ED_STATE")


def validate_initial(s):
    require(not any(s["used"].values()),"ED_CONTINUE")
    _build(s["source"],None)


def observe(s,actor):
    return dict(next=deepcopy(s["next"].get(actor)),roster={
        k:deepcopy(p) for k,p in s["roster"].items() if p["side"]==actor})


def choices(s,actor):
    if actor in s["next"]:
        yield "settle",[s["next"][actor].copy()]


def apply(s,actor,op,args,dice):
    require(type(args) is list and len(args)==1 and _stamp(args[0])
            and (op,args) in choices(s,actor),"ED_ORDER")
    used=s["used"].copy()
    used[actor]+=1
    s.update(_build(s["source"],used))


def release(bundle,*,expected):
    from . import engine
    require(type(bundle) is dict and bundle.get("domain")==name,"ED_DOMAIN")
    s=engine.restore(bundle,expected=expected).state
    require(s["status"]=="REVIEWED","ED_INCOMPLETE")
    r={k:s[k] for k in ("proof","roster","changes","returns","retired","pending")}
    r.update(activated=False,strict="UNRESOLVED")
    return r|dict(seal=digest(r))
