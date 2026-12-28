"""EU. Dated arrivals for the first short scenario, before placement."""
from copy import deepcopy

from . import arrival_strength,characteristics as dn,counter_sizes as dq,depot_ground
from . import initial,loadout,opening_manifest,opening_ready,scenarios,weapon_profiles
from . import site_orders
from .kernel import SIDES,canonical,digest,integer,require,token


def _collect(v):
    w=v["window"]
    scenarios.validate(w)
    require(w["case"]=="60.22" and w["mode"]=="COMBINED" and w["start"]==[1,1]
            and w["holder"]=="AX" and w["through"]==[1,3] and w["later"]=="NORMAL"
            and not w["conflict"] and w["stop"][1]==3,"EU_WINDOW")
    b=v["base"]
    h=v["history"]
    require(opening_ready._sealed(b) and b["parents"]["history"]==h["seal"]
            and canonical(b["date"])==canonical(w["start"]) and b["activated"] is False
            and b["strict"]=="UNRESOLVED","EU_LINK")
    present,pending=opening_manifest._present(h)
    require(present.keys()==b["units"].keys() and pending==b["deferred"]
            and all(z["unit"]["physical"] in present[k] for k,z in b["units"].items()),
            "EU_PRIOR")
    omitted=b["omitted"]
    require(type(omitted) is dict and omitted.keys().isdisjoint(h["faces"]),"EU_NONLAND")
    used={p for group in h["faces"].values() for p in group}
    for k,x in omitted.items():
        require(token(k) and x["kind"]=="SHIP" and initial._hash(x["evidence"])
                and token(x["physical"]) and x["physical"] not in used,"EU_SHIP")
        used.add(x["physical"])
    for z in b["units"].values():
        u=z["unit"]
        at=u["at"]
        require(u["side"] in SIDES and (site_orders._site(at) or
                token(at) and at.startswith("BOX/") and token(at[4:])),"EU_START")
    by=[[] for _ in range(w["length"])]
    arrivals={}
    for k,trail in h["spans"].items():
        for t,owner,left,right in trail[1:]:
            if t>=len(by):
                break
            require(trail[0][2]==["BEFORE",None] and left==right==["PRESENT",None]
                    and owner==k and k not in arrivals,"UNRESOLVED_EU_CHANGE")
            arrivals[k]=[t//3+1,t%3+1]
            by[t].append(k)
    require(arrivals and type(v["people"]) is dict and arrivals.keys()==v["people"].keys(),
            "EU_COVERAGE")
    future=sorted(h["spans"].keys()-set(pending)-present.keys()-arrivals.keys())
    return sorted(present),pending,future,arrivals,[sorted(x) for x in by]


def _readers(v,when):
    a,b=v["first"],v["second"]
    require(type(v["readers"]) is list and len(v["readers"])==2
            and all(map(initial._hash,v["readers"])) and v["readers"][0]!=v["readers"][1]
            and all(type(r) is dict and r.keys()=={"cards","trucks"}
                    and type(r["cards"]) is dict and type(r["trucks"]) is list for r in (a,b))
            and set(depot_ground._storage(a)).isdisjoint(depot_ground._storage(b))
            and canonical(a["trucks"])==canonical(b["trucks"]),"EU_READERS")
    people=v["people"]
    for key,row in ((a,"row"),(b,"face")):
        require(len(key["cards"])==len(people) and key["cards"].keys()==
                {p[row] for p in people.values()},"EU_IDENTITIES")
    dates=sorted({tuple(z) for z in when.values()})
    trucks=[[0]*3 for _ in range(v["window"]["length"])]
    require(len(a["trucks"])==len(dates),"EU_GROUPS")
    for date,line in zip(dates,a["trucks"],strict=True):
        require(type(line) is list and len(line)==2 and canonical(line[0])==canonical(list(date))
                and type(line[1]) is list and len(line[1])==3 and
                all(integer(n) for n in line[1]),"EU_TRUCKS")
        trucks[scenarios._offset(line[0])]=line[1].copy()
    return trucks


def _card(v,k,p,date,seen):
    require(token(k) and type(p) is dict and p.keys()=={
            "face","row","locator","position","side","at"} and p["side"]=="CW"
            and token(p["row"]) and token(p["face"]) and arrival_strength._location(p["locator"])
            and v["history"]["faces"][k]==[p["face"]] and
            canonical(p["at"])==canonical(date),"EU_FACE")
    loc=tuple(p["locator"])
    pos=dq._key(p["position"])
    require(loc not in seen and pos not in seen,"EU_DUPLICATE")
    seen.update((loc,pos))
    a=v["first"]["cards"][p["row"]]
    b=v["second"]["cards"][p["face"]]
    require(canonical(a)==canonical(b) and type(a) is dict and a.keys()=={
            "locator","position","at","reading","mark","notes"} and
            all(canonical(p[f])==canonical(a[f]) for f in ("locator","position","at"))
            and type(a["notes"]) is list and all(t in ("LATER","ORDER","UNRESOLVED","NAME")
                for t in a["notes"]) and a["notes"]==sorted(set(a["notes"])),"EU_CARD")
    mark=dq._read([[p["position"],a["mark"]]],{pos:p["face"]})[pos]
    raw=arrival_strength._read(dict(locator=a["locator"],reading=a["reading"]),a["locator"])
    require(not raw["issues"],"UNRESOLVED_EU_PRINT")
    basic,entry=raw["morale"]
    lo,hi=v["bounds"]
    require(lo<=entry<=basic<=hi,"EU_MORALE")
    unit=raw|dict(printing=deepcopy(a["reading"]),subject=k,source=deepcopy(p),
                  evidence=digest(v["readers"]),activated=False)
    unit["receipt"]=digest(unit)
    return unit,mark,a["notes"].copy()


def _unit(v,k,date,seen,national,models):
    p=v["people"][k]
    unit,mark,notes=_card(v,k,p,date,seen)
    chart=national["index"]["CW"]
    require(unit["code"] in chart,"UNRESOLVED_EU_CODE")
    link=dn._assign(unit,"CW",chart,{})
    profiles={("CW",tag):weapon_profiles.at(models[tag],*date)
              for tag,n,fire in unit["lots"] if tag in models}
    data=dict(roster=dict(catalog=national),us=v["us"],notes={})
    details=loadout._assess(data,k,unit,link,profiles)
    issues=set(details["issues"])
    role=chart[unit["code"]]["role"]
    marks=set()
    info=dq._grade(v["weights"],mark,role,marks)
    require(info["level"] is not None and not marks and not info["garrison"],"EU_GRADE")
    return info|dict(face=p["face"],side=p["side"],at=date,source=unit["receipt"],
                     code=unit["code"],role=role,morale=unit["morale"],notes=notes,
                     toe=details["toe"],lots=details["lots"],limits=details["limits"],
                     pace=details["pace"],audit=details["audit"],issues=sorted(issues))


def audit(v,*,expected):
    """Dated headcounts and accompanying trucks. No transport or placement is implied."""
    require(digest(v)==expected and type(v) is dict and v.keys()=={"window","base","history",
            "people","national","systems","us","weights","first","second","readers","bounds"}
            and integer(v["us"],1) and type(v["bounds"]) is list and len(v["bounds"])==2
            and all(type(n) is int for n in v["bounds"])
            and v["bounds"][0]<0<v["bounds"][1],"EU_INPUT")
    try:
        present,pending,future,when,by=_collect(v)
        trucks=_readers(v,when)
        dq._table(v["weights"])
        national=dn.catalog(v["national"],expected=digest(v["national"]))
        models=weapon_profiles.catalog(v["systems"],expected=digest(v["systems"]))["index"]["CW"]
        seen=set()
        units={k:_unit(v,k,date,seen,national,models) for k,date in sorted(when.items())}
        out=dict(proof=expected,window=v["window"]["seal"],manifest=v["base"]["seal"],
                 history=v["history"]["seal"],initial=present,pending=pending,future=future,
                 units=units,calendar=by,trucks=trucks,strict="UNRESOLVED",activated=False)
        return out|dict(seal=digest(out))
    except (KeyError,TypeError,IndexError,AttributeError) as exc:
        raise ValueError("EU_SCHEMA") from exc
