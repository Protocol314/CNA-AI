"""CO. Direct construction footprints, serial rail extensions and facilities.

The host supplies an audited westbound order for eligible track only. For
the development cases, the crew stands in the first unbuilt hex. A facility
flag reports its presence, not its fitness for vehicle servicing.
"""
from copy import deepcopy
import re

from . import engineers, works
from .kernel import canonical, digest, integer, require, token

name = "CO/infrastructure-v1"
_KINDS = {"road","rail","facility","dismantle"}
_RATES = _KINDS | {"rail_joint","rail_repair","facility_repair"}
_SETUP = {"workers","sites","jobs","windows","actor","date"}
_INPUT = {"proof","setup","rules","line","targets","adjacent","basis"}
_LIMITS = {"road_span","rail_span","rail_team","facility_cap","infantry","fort_limit"}
_WORKER = {"side","at","steps","role","level"}
_SITE = {"at","terrain","control","occupied","mine","fort","road","rail","facility","dump",
         "railhead","stores","water","ammo","fuel"}
_OPTIONAL = {"village","fort_original","facility_major","facility_damaged","city_restored"}


def _rules(v):
    rules = v["rules"]
    require(type(rules) is dict and rules.keys()==_LIMITS | {"variants","hot","returns"}
            and all(integer(rules[k],1) for k in _LIMITS) and integer(rules["hot"])
            and type(rules["returns"]) is dict and rules["returns"].keys()=={"stores","fuel"}
            and all(integer(n) for n in rules["returns"].values()),"CO_RULES")
    variants = rules["variants"]
    require(type(variants) is dict and variants.keys()=={"TEXT","CHART"}
            and v["basis"] in ("TEXT","CHART","COMMON"),"CO_BASIS")
    for rates in variants.values():
        require(type(rates) is dict and rates.keys()==_RATES and all(type(t) is list and len(t)==3
                and integer(t[0],1) and all(integer(c) for c in t[1:]) for t in rates.values())
                and rates["rail_joint"][1:]==rates["rail"][1:]
                and rates["dismantle"][1:]==[0,0]
                and all(not rates[k][2] and rates[k][1]>0 for k in
                        ("road","rail","rail_repair")),"CO_RATE")
    rows = variants["CHART" if v["basis"]=="CHART" else "TEXT"]
    out = {key:val for key,val in rules.items() if key!="variants"}
    return dict(out,banned=[],durations={k:t[0] for k,t in rows.items()},
                supplies={k:dict(stores=t[1],fuel=t[2]) for k,t in rows.items()})


def _head(sites,line):
    # Damage behind the head does not make previously laid track unbuilt.
    head = next((k for k in line if sites[k]["rail"]=="gap"),None)
    for k in line:
        sites[k]["railhead"] = k==head


def _distinct(items,keys):
    return type(items) is list and all(token(k) and k in keys for k in items) and len(set(items))==len(items)


def _prepare(v,expected):
    require(type(v) is dict and v.keys()==_INPUT and token(v["proof"])
            and re.fullmatch("[0-9a-f]{64}",v["proof"]) and type(v["setup"]) is dict
            and v["setup"].keys()==_SETUP,"CO_INPUT")
    setup = deepcopy(v["setup"])
    rules = _rules(v)
    sites,jobs,adj,line = setup["sites"],setup["jobs"],v["adjacent"],v["line"]
    require(type(sites) is dict and sites and type(jobs) is dict and jobs
            and type(adj) is dict and adj.keys()==sites.keys() and type(v["targets"]) is dict
            and v["targets"].keys()==jobs.keys(),"CO_SITES")
    require(all(_distinct(ends,sites) and k not in ends and len(ends)<=6 for k,ends in adj.items())
            and all(k in adj[j] for k,ends in adj.items() for j in ends),"CO_ADJACENT")
    # Workers and sites reach the active side's observation. Admit no private
    # annotations, and require explicit occupation even off the anchor site.
    require(type(setup["workers"]) is dict and all(type(u) is dict and u.keys()==_WORKER
            and u["role"] in ("engineer","infantry","rail","road","hq")
            and u["level"] in ("company","battalion","hq")
            and (u["level"]=="hq")==(u["role"]=="hq")
            for u in setup["workers"].values()),"CO_FIELDS")
    for site in sites.values():
        require(type(site) is dict and _SITE <= site.keys() <= _SITE|_OPTIONAL,"CO_FIELDS")
        engineers._validate(site,rules)
        require(not site["railhead"],"CO_HEAD")
    require(sum(s["facility"] and not s.get("facility_major") for s in sites.values())
            <= rules["facility_cap"],"CO_CAP")
    require(_distinct(line,sites) and (not line or len(line)>1
            and sites[line[0]]["rail"]=="intact" and all(b in adj[a] for a,b in zip(line,line[1:]))
            and all(sites[k]["rail"]!="none" for k in line)
            and all(sites[a]["rail"]!="gap" or sites[b]["rail"]=="gap"
                    for a,b in zip(line,line[1:]))),"CO_LINE")
    _head(sites,line)
    for k,j in jobs.items():
        cells = v["targets"][k]
        require(type(j) is dict and j.keys()=={"kind","crew","at"} and j["kind"] in _KINDS
                and _distinct(cells,sites) and cells and cells[0]==j["at"]
                and set(cells[1:])<=set(adj[cells[0]]) and (len(cells)==1 or
                j["kind"] in ("road","rail")),"CO_TARGET")
    require(all(type(w) is dict and w.keys()=={"events","weather"} and type(w["weather"]) is dict
                and w["weather"].keys()==sites.keys() for w in setup["windows"]),"CO_WEATHER")
    base = works.opening(**setup,rules=rules)
    return dict(source=deepcopy(v),manifest=expected,base=base,phase=base["phase"])


def opening(v, *, expected):
    require(digest(v)==expected,"CO_MANIFEST")
    try:
        return _prepare(v,expected)
    except (TypeError,KeyError,IndexError,AttributeError) as err:
        raise ValueError("CO_SCHEMA") from err


def validate_initial(s):
    require(canonical(opening(s["source"],expected=s["manifest"]))==canonical(s),"CO_INITIAL")


def validate(s):
    require(type(s) is dict and s.keys()=={"source","manifest","base","phase"}
            and digest(s["source"])==s["manifest"] and type(s["base"]) is dict
            and s["phase"] in ("C","OPEN","DONE") and s["base"].get("phase")==s["phase"],
            "CO_STATE")
    try:
        works.validate(s["base"])
    except (KeyError,AttributeError,TypeError,IndexError) as exc:
        raise ValueError("CO_STATE") from exc


def _extra(s,k):
    v,b = s["source"],s["base"]
    job = b["jobs"][k]
    at,kind,cells = job["at"],job["kind"],v["targets"][k]
    site = b["sites"][at]
    crew = {uid:b["workers"][uid] for uid in job["crew"]}
    quote = engineers.authorize(crew,site,kind,b["rules"])
    require(len(cells)<=quote["footprint"],"CO_SPAN")
    key = kind
    if kind=="rail":
        key = "rail_repair" if site["rail"]=="damaged" else "rail_joint" if len(crew)>1 else "rail"
    if kind=="facility" and site["facility"]:
        key = "facility_repair"
    if key=="facility" and site["terrain"]=="town" and not site.get("village"):
        require(v["basis"]=="CHART","UNRESOLVED_CO_TOWN")
    rates = v["rules"]["variants"]
    require(v["basis"]!="COMMON" or rates["TEXT"][key]==rates["CHART"][key],
            "UNRESOLVED_CO_PRICE")
    for other in b["current"]:
        if k==other:
            continue
        shared = set(cells).intersection(v["targets"][other])
        require(not shared or b["jobs"][other]["kind"]!=kind,"CO_RESERVED")
        require(all(works._weather(b,t)!="hot" for t in shared),"UNRESOLVED_CO_HEAT")
    for t in cells[1:]:
        remote = b["sites"][t]
        require(remote["control"] in (None,b["actor"]) and remote.get("occupied") in (None,b["actor"])
                and remote[kind] in (("damaged",) if kind=="rail" else ("damaged","gap")),"CO_REMOTE")
        require(works._weather(b,t)==works._weather(b,at)!="hot","UNRESOLVED_CO_WEATHER")
    cost,_ = works._quote(b,k)
    extra = cost.get("stores",0)*(len(cells)-1)
    require(site["stores"] >= extra+cost.get("stores",0),"CO_STOCK")
    return extra


def choices(s,actor):
    for op,args in works.choices(s["base"],actor):
        if op in ("START","CONTINUE"):
            try:
                _extra(s,args[0])
            except ValueError:
                continue
        yield op,args


def apply(s,actor,op,args,dice):
    b = s["base"]
    ready = []
    if op=="OPEN":
        ready = [k for k,j in b["current"].items() if j["progress"]==j["duration"]]
    extra = _extra(s,args[0]) if op in ("START","CONTINUE") else 0
    works.apply(b,actor,op,args,dice)
    if extra:
        b["sites"][b["jobs"][args[0]]["at"]]["stores"] -= extra
        b["history"][-1][-1]["stores"] += extra
    for k in ready:
        for t in s["source"]["targets"][k][1:]:
            b["sites"][t][b["jobs"][k]["kind"]] = "intact"
    if ready:
        _head(b["sites"],s["source"]["line"])
    s["phase"] = b["phase"]


def observe(s,actor):
    b = s["base"]
    view = works.observe(b,actor)
    if actor==b["actor"]:
        view["dismantling"] = sorted(b["jobs"][k]["at"] for k in b["current"]
                                   if b["jobs"][k]["kind"]=="dismantle")
    return view
