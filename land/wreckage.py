"""CW. Recover destroyed tanks only, from contact to unassigned replacements."""
from collections import defaultdict
from hashlib import sha256
import json
import re

from . import tow_routes
from .kernel import SIDES,canonical,digest,integer,require,token

name = "CW/wreckage-v1"
_RATES = {"reach","tow","mobile","quota","cpa","minor","fuel","stores","faces"}
_COLUMNS = {"field","DE","IT","CW","all"}


def _gt(os):
    return 1+(os-1)//3


def _rules(r):
    require(type(r) is dict and set(r)==_RATES|{"chart"}
            and all(integer(r[k],1) for k in _RATES) and 2<=r["faces"]<=256
            and r["tow"]<r["mobile"]<=r["cpa"] and type(r["chart"]) is dict
            and r["chart"].keys()==_COLUMNS and all(type(t) is str and set(t)<=set("-RJ")
            and len(t)==r["faces"]+r["minor"] for t in r["chart"].values())
            and "J" not in r["chart"]["field"],"CW_CHART")


def _check(v):
    require(type(v) is dict and v.keys()=={"proof","rules","network","markers","sites","teams",
            "windows","minor","relocation"} and token(v["proof"])
            and re.fullmatch("[a-f0-9]{64}",v["proof"]) and v["minor"] in ("HOLD","PLUS")
            and v["relocation"] in ("PRINTED","SHORT") and type(v["windows"]) is list
            and 1<=len(v["windows"])<=999 and all(type(v[k]) is dict
            for k in ("teams","markers","sites")) and 1<=len(v["markers"])<=24,"CW_INPUT")
    _rules(v["rules"])
    graph = tow_routes.nodes(v["network"])
    for key,x in v["markers"].items():
        require(token(key) and type(x) is dict and set(x)=={"qty","at","owner","nation","model"}
                and integer(x["qty"],1) and x["qty"]<=256 and x["owner"] in SIDES
                and x["nation"] in ("CW","DE","IT") and token(x["model"])
                and token(x["at"]) and x["at"] in graph,"CW_MARKER")
    for key,x in v["sites"].items():
        require(key in graph and type(x) is dict and set(x)=={"owner","mode","stores","fuel"}
                and x["owner"] in SIDES and x["mode"] in ("FIELD","MAJOR","TEMP")
                and integer(x["stores"]) and integer(x["fuel"]),"CW_SITE")
    for key,x in v["teams"].items():
        require(token(key) and type(x) is dict and set(x)=={"side","at","worked","towed"}
                and x["side"] in SIDES and token(x["at"]) and x["at"] in graph
                and integer(x["worked"]) and integer(x["towed"])
                and not (x["worked"] and x["worked"]==x["towed"]),"CW_TEAM")
    legs = {(a,b) for a,b,_ in v["network"]}
    previous,services = 0,set()
    for row in v["windows"]:
        require(type(row) is dict and row.get("side") in SIDES
                and integer(row.get("os"),1) and previous<=row["os"]<=333
                and row.get("mode") in ("ENTRY","SHOP"),"CW_TIMING")
        now,side = row["os"],row["side"]
        if row["mode"]=="ENTRY":
            require(row.keys()=={"side","mode","os","at","start","protected","blocked"}
                    and type(row["protected"]) is bool and token(row["start"]) and token(row["at"])
                    and (row["start"],row["at"]) in legs,"CW_CONTACT")
        else:
            require(row.keys()=={"side","mode","os","spent","storms","blocked","zoc"}
                    and (side,now) not in services and type(row["spent"]) is dict
                    and row["spent"].keys()=={k for k,t in v["teams"].items() if t["side"]==side}
                    and all(integer(x) for x in row["spent"].values()),"CW_SERVICE")
            services.add((side,now))
            for key in ("storms","zoc"):
                tow_routes._sites(graph,row[key])
        forbidden = tow_routes._sites(graph,row["blocked"])
        if row["mode"]=="ENTRY":
            require(row["at"] not in forbidden,"CW_CONTACT")
        previous = now
    first = _gt(v["windows"][0]["os"])
    require(all(max(t["worked"],t["towed"])<=first for t in v["teams"].values()),"CW_FUTURE")


def opening(v,*,expected):
    require(digest(v)==expected,"CW_MANIFEST")
    _check(v)
    raw = canonical(v)
    d = json.loads(raw)
    return dict(source=raw.decode(),manifest=expected,markers=d["markers"],sites=d["sites"],
                teams=d["teams"],phase="ENTRY" if d["windows"][0]["mode"]=="ENTRY" else "TOW",
                i=0,touched=dict.fromkeys(d["markers"],0),discarded={},tows=[],released=[],
                captures=[],book={},attempts=[])


def from_battle(checkpoint,info,v,*,expected):
    """The external manifest binds all hulls, their models and a separate service stream."""
    from . import armor_loss,engine
    require(digest([checkpoint,info,v])==expected and type(checkpoint) is dict and
            checkpoint.get("domain")==armor_loss.name and type(v) is dict
            and "markers" not in v and type(info) is dict,"CW_PARENT")
    battle = engine.restore(checkpoint,expected=digest(checkpoint)).state
    require(battle["phase"]=="DONE" and battle["wrecks"].keys()==info.keys(),"CW_FINAL")
    markers = {}
    for k,n in battle["wrecks"].items():
        u = battle["units"][k]
        require(u["kind"]=="tank" and type(info[k]) is list and len(info[k])==2,"CW_TANK")
        nation,model = info[k]
        markers[k] = dict(qty=n,owner=u["side"],at=u["at"],nation=nation,model=model)
    data = v|dict(proof=expected,markers=markers)
    seed = int(digest([name,checkpoint["seed"]])[:15],16)
    return engine.Engine(name,opening(data,expected=digest(data)),seed)


def validate_initial(s):
    require(canonical(s)==canonical(opening(json.loads(s["source"]),expected=s["manifest"])),
            "CW_REPLAY")


def _row(s,v):
    return v["windows"][s["i"]]


def _reach(s,v,w):
    keys = [k for k,m in sorted(s["markers"].items()) if m["qty"] and m["at"]==w["at"]
            and m["owner"]!=w["side"] and not w["protected"]]
    if not keys:
        return
    yield "SCRAP",[]
    limit = v["rules"]["reach"] if all(s["touched"][k]<w["os"] for k in keys) else 0
    for path in tow_routes.relocations(v["network"],w["at"],w["blocked"],limit):
        if not path or v["relocation"]=="SHORT" or len(path)==limit:
            yield "TAKE",[path]


def _near(s,w):
    for k,m in sorted(s["markers"].items()):
        if m["owner"]==w["side"] and m["qty"] and s["touched"][k]<w["os"]:
            yield k,m


def _support(s,w,at,tow):
    for k,t in sorted(s["teams"].items()):
        if t["side"]!=w["side"] or t["at"]!=at:
            continue
        if tow:
            if t["worked"]!=_gt(w["os"]) and not any(
                    x["team"]==k and x["os"]==w["os"] for x in s["tows"]):
                yield k
        elif t["towed"]!=_gt(w["os"]):
            yield k


def _tow(s,v,w):
    r = v["rules"]
    depots = [k for k,x in s["sites"].items() if x["owner"]==w["side"] and x["mode"]!="FIELD"]
    blocked = sorted(set(w["blocked"]+w["zoc"]))
    for k,m in _near(s,w):
        here = m["at"]
        teams = list(_support(s,w,here,True)) if m["qty"]<=r["quota"] else []
        for t in [None,*teams]:
            budget = r["mobile" if t else "tow"]
            for path in tow_routes.routes(v["network"],here,depots,blocked,budget):
                yield "TOW",[k,path,t]
    yield "END_TOW",[]


def _jobs(s,v,w):
    r = v["rules"]
    for k,m in _near(s,w):
        at = m["at"]
        site = s["sites"].get(at)
        if (k in s["book"] or not site or site["owner"]!=w["side"] or at in w["blocked"]
                or site["mode"]!="MAJOR" and (at in w["storms"] or at in w["zoc"])):
            continue
        teams = [None]
        if site["mode"]=="FIELD":
            if ("CW" if w["side"]=="CW" else "DE")!=m["nation"]:
                continue
            teams = [t for t in _support(s,w,at,False) if w["spent"][t]<=r["cpa"]]
        elif site["mode"]=="TEMP" and v["minor"]!="PLUS":
            continue
        limit = min(m["qty"],site["fuel"]//r["fuel"],site["stores"]//r["stores"])
        for team in teams:
            for n in range(1,limit+1):
                yield "BOOK",[k,n,team]
    yield "RESOLVE",[]


def observe(s,actor):
    markers = {k:m for k,m in s["markers"].items() if m["owner"]==actor and m["qty"]}
    view = dict(markers=markers,teams={k:g for k,g in s["teams"].items() if g["side"]==actor},
                released=[r for r in s["released"] if r["owner"]==actor])
    sites = {k:g for k,g in s["sites"].items() if g["owner"]==actor}
    if sites:
        view.update(sites=sites,book={k:r for k,r in s["book"].items() if k in markers})
    return view


def choices(s,actor):
    if s["phase"]=="DONE":
        return
    v = json.loads(s["source"])
    w = _row(s,v)
    if actor!=w["side"]:
        return
    if s["phase"]=="ENTRY":
        menu = list(_reach(s,v,w))
        yield from menu or [("PASS",[])]
    elif s["phase"]=="TOW":
        yield from list(_tow(s,v,w))
    else:
        yield from _jobs(s,v,w)


def _advance(s,v):
    s["i"] += 1
    if s["i"]==len(v["windows"]):
        s["phase"] = "DONE"
    else:
        s["phase"] = "ENTRY" if _row(s,v)["mode"]=="ENTRY" else "TOW"


def _discard(s,k,n):
    s["discarded"][k] = s["discarded"].get(k,0)+n
    s["markers"][k]["qty"] -= n


def _capture(s,w,path):
    for k,m in sorted(s["markers"].items()):
        if not m["qty"] or m["at"]!=w["at"] or m["owner"]==w["side"]:
            continue
        s["captures"].append(dict(window=s["i"],key=k,owner=w["side"],at=w["at"],os=w["os"],
                                  count=m["qty"],path=path))
        if path is None:
            _discard(s,k,m["qty"])
        else:
            m.update(owner=w["side"],at=path[-1] if path else m["at"])
        s["touched"][k] = w["os"]


def _move(s,v,w,k,path,t):
    m = s["markers"][k]
    prices = {(a,b):q for a,b,q in v["network"]}
    cost = sum(prices[x,y] for x,y in zip([m["at"]]+path,path))
    s["tows"].append(dict(window=s["i"],key=k,team=t,os=w["os"],at=m["at"],path=path,cost=cost))
    if t:
        s["teams"][t].update(at=path[-1],towed=_gt(w["os"]))
    m["at"] = path[-1]
    s["touched"][k] = w["os"]


def result(r,side,nation,mode,die):
    require(side in SIDES and nation in ("CW","DE","IT") and mode in ("FIELD","MAJOR","TEMP")
            and integer(die,1) and die<=r["faces"],"CW_RESULT")
    column = "field" if mode=="FIELD" else "all" if side=="CW" else nation
    index = die+(r["minor"] if mode=="TEMP" else 0)
    return index,r["chart"][column][index-1]


def _resolve(s,v,w,roll):
    r = v["rules"]
    for k,(n,t) in sorted(s["book"].items()):
        m = s["markers"][k]
        if t:
            s["teams"][t]["worked"] = _gt(w["os"])
        s["touched"][k] = w["os"]
        mode = s["sites"][m["at"]]["mode"]
        for _ in range(n):
            die = roll(r["faces"])
            i,code = result(r,m["owner"],m["nation"],mode,die)
            attempt = dict(window=s["i"],key=k,owner=m["owner"],at=m["at"],team=t,os=w["os"],die=die,
                           index=i,result=code)
            s["attempts"].append(attempt)
            if code=="R":
                m["qty"] -= 1
                s["released"].append(dict(key=k,owner=m["owner"],nation=m["nation"],at=m["at"],
                                          model=m["model"],os=w["os"],needs_fuel=True,
                                          needs_training=False,assigned=False))
            elif code=="J":
                _discard(s,k,1)
    s["book"] = {}


def _charge(s,v,k,n):
    site = s["sites"][s["markers"][k]["at"]]
    for commodity in ("fuel","stores"):
        site[commodity] -= v["rules"][commodity]*n
        require(integer(site[commodity]),"CW_STOCK")


def apply(s,actor,op,args,roll):
    require((op,args) in choices(s,actor),"CW_ORDER")
    v = json.loads(s["source"])
    w = _row(s,v)
    if op in ("TAKE","SCRAP","PASS"):
        if op!="PASS":
            _capture(s,w,args[0] if op=="TAKE" else None)
        _advance(s,v)
    elif op=="TOW":
        _move(s,v,w,*args)
    elif op=="END_TOW":
        s["phase"] = "BOOK"
    elif op=="BOOK":
        k,n,t = args
        _charge(s,v,k,n)
        s["book"][k] = [n,t]
    else:
        _resolve(s,v,w,roll)
        _advance(s,v)


def validate(s):
    require(type(s) is dict and set(s)=={"source","manifest","markers","sites","teams","phase",
            "i","touched","discarded","tows","released","captures","book","attempts"}
            and type(s["source"]) is str and sha256(s["source"].encode()).hexdigest()==s["manifest"]
            and s["phase"] in ("ENTRY","TOW","BOOK","DONE") and integer(s["i"])
            and type(s["book"]) is dict and (not s["book"] or s["phase"]=="BOOK"),"CW_STATE")
    v = json.loads(s["source"])
    require(type(v) is dict and type(v.get("windows")) is list and s["i"]<=len(v["windows"])
            and (s["i"]==len(v["windows"]))==(s["phase"]=="DONE")
            and (s["phase"]=="DONE" or (_row(s,v)["mode"]=="ENTRY")==(s["phase"]=="ENTRY"))
            and s["markers"].keys()==v["markers"].keys()==s["touched"].keys()
            and s["sites"].keys()==v["sites"].keys() and s["teams"].keys()==v["teams"].keys()
            and s["book"].keys()<=v["markers"].keys(),"CW_CURSOR")
    # Cross-check mutable balances, ownership and team activity from the
    # chronological record. Two sides can act in the same OS.
    groups = defaultdict(lambda: defaultdict(list))
    for key in ("captures","tows","attempts"):
        for row in s[key]:
            i = row["window"]
            require(integer(i) and (i<s["i"] or i==s["i"] and key=="tows"
                    and s["phase"] in ("TOW","BOOK")),"CW_HISTORY")
            groups[i][key].append(row)
    shadow = opening(v,expected=s["manifest"])
    for i in range(s["i"]+int(s["phase"] in ("TOW","BOOK"))):
        group = groups[i]
        side = v["windows"][i]["side"]
        if shadow["phase"]=="ENTRY":
            if group["captures"]:
                path = group["captures"][0]["path"]
                op,args = ("SCRAP",[]) if path is None else ("TAKE",[path])
            else:
                op,args = "PASS",[]
            apply(shadow,side,op,args,None)
            continue
        for a in group["tows"]:
            apply(shadow,side,"TOW",[a["key"],a["path"],a["team"]],None)
        if i==s["i"] and s["phase"]=="TOW":
            break
        apply(shadow,side,"END_TOW",[],None)
        if i==s["i"]:
            for k,(n,t) in s["book"].items():
                require(integer(n,1),"CW_QUANTITY")
                apply(shadow,side,"BOOK",[k,n,t],None)
            break
        orders = {}
        for a in group["attempts"]:
            lot = orders.setdefault(a["key"],[0,a["team"]])
            lot[0] += 1
        for k,(n,t) in orders.items():
            apply(shadow,side,"BOOK",[k,n,t],None)
        dice = iter(a["die"] for a in group["attempts"])
        apply(shadow,side,"RESOLVE",[],lambda _:next(dice))
    require(canonical(shadow)==canonical(s),"CW_CONSERVATION")
