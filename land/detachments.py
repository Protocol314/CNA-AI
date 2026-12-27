"""DE. A sealed organization window followed by certified combat losses.

The host supplies independent equivalencies, actual attachment and original
assignment, current site reservations, indexed offers and a complete AT
census (or a missing-census flag). End losses are external findings and
never a player choice. All released receipts remain development records.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
import re

from . import accounts,hierarchy,organization,schedule,stacking
from .kernel import SIDES,canonical,digest,integer,require,token

name = "DE/detachments-v1"
empty_at_start = ("ledger",)
_TYPES = ("infantry","armor","gun","machine","heavy","other","hq")


def _keys(x,names):
    return type(x) is dict and x.keys()==set(names.split())


def _ints(v,n,lo=1):
    return type(v) is list and len(v)==n and all(integer(i,lo) for i in v)


def _rates(r):
    positive = ("active_it guns foreign artillery_max free detach company_max route_stack bonus_limit "
                "static_cpa idle_gain vacate_gain minimum maximum threshold de_gt it_gt cw_gt cw_cpa "
                "cw_defense block cost command_max")
    require(_keys(r,positive+" de it artillery_at attach collapse de_codes cw_codes cw_attack cw_max command_at")
            and all(integer(r[k],1) for k in positive.split())
            and type(r["collapse"]) is int and r["collapse"]<0 and r["minimum"]<=r["maximum"]
            and r["threshold"]<=100 and max(r["cw_gt"],r["de_gt"],r["it_gt"])<=111
            and _ints(r["attach"],2) and _ints(r["cw_max"],2) and _ints(r["cw_attack"],2)
            and all(_ints(r[k],4) for k in ("de","it")) and schedule._ids(r["de_codes"])
            and schedule._ids(r["cw_codes"]) and type(r["artillery_at"]) is list
            and len(r["artillery_at"])==2,"DE_RULES")
    for at in r["artillery_at"]:
        schedule._date(at)
    schedule._date(r["command_at"])


def _stock(v):
    units,stock,ready = v["units"],v["stock"],v["registry"]
    require(type(v["guns"]) is dict and all(token(k) and integer(n,1) for k,n in v["guns"].items())
            and type(v["targets"]) is dict and v["targets"].keys()<=units.keys()
            and type(v["equipped"]) is dict and v["equipped"].keys()<=v["targets"].keys()
            and type(ready) is dict and type(v["coverage"]) is bool and type(stock) is dict
            and stock.keys().isdisjoint(units),"DE_INVENTORY")
    for k,t in v["targets"].items():
        u = units[k]
        require(type(t) is list and t and token(t[0]),"DE_TARGET")
        if v["side"]=="CW":
            require(len(t)==5 and _ints(t[1:4],3,0) and type(t[4]) is bool
                    and u["kind"]=="infantry" and u["level"]=="battalion","DE_INFANTRY")
            cap = v["rules"]["cw_max"][int(t[4])]
        else:
            require(len(t)==2 and type(t[1]) is bool and u["kind"]=="hq"
                    and u["level"]=="brigade","DE_HQ")
            cap = v["rules"]["maximum"]
        if k in v["equipped"]:
            e = v["equipped"][k]
            require(type(e) is list and len(e)==2 and e[0] in v["guns"]
                    and integer(e[1],1) and e[1]<=cap,"DE_CARRIED")
    for k,a in ready.items():
        require(token(k) and type(a) is list and len(a)==4 and a[0] in ("MAP","BOX")
                and (a[1] is None or a[1] in units and units[a[1]]["level"] in ("brigade","division"))
                and integer(a[2]) and integer(a[3],1) and a[2]<=a[3],"DE_CENSUS")
    for k,b in stock.items():
        require(token(k) and _keys(b,"weapon to at count trained captured") and token(b["at"])
                and b["weapon"] in v["guns"] and b["to"] in v["targets"]
                and integer(b["count"],1) and type(b["trained"]) is type(b["captured"]) is bool,
                "DE_LOT")


def _check(v):
    require(_keys(v,"proof clock side rules sites units groups retained casualties policy rounding "
                    "offers stock equipped guns targets coverage registry depleted") and token(v["proof"])
            and re.fullmatch("[0-9a-f]{64}",v["proof"]) and v["side"] in SIDES
            and v["policy"] in ("COMMON","TEXT","CHART")
            and v["rounding"] in ("COMMON","EXACT","UP","DOWN"),"DE_MANIFEST")
    schedule._date(v["clock"])
    _rates(v["rules"])
    groups,units = v["groups"],v["units"]
    hierarchy.validate(units)
    require(0<len(units)<=512 and type(groups) is dict and groups.keys()<=units.keys()
            and (not groups or v["side"]=="AX") and schedule._ids(v["retained"])<=groups.keys()
            and schedule._ids(v["casualties"])<=units.keys()-groups.keys()
            and type(v["sites"]) is dict,"DE_MAP")
    for at,limits in v["sites"].items():
        require(token(at) and type(limits) is list and len(limits)==3 and _ints(limits[:2],2,0)
                and limits[0]>=limits[1] and type(limits[2]) is bool,"DE_SPACE")
    for k,u in units.items():
        if "ordinary_cpa" in u:
            require(v["side"]=="AX" and k in v["equipped"] and integer(u["ordinary_cpa"],1),
                    "DE_BASE_ALLOWANCE")
        require(_keys(u,"side nation kind level at assigned attached spent cpa cohesion training shell stack"
                      +(" ordinary_cpa" if "ordinary_cpa" in u else ""))
                and u["side"]==v["side"] and u["nation"] in (("DE","IT") if v["side"]=="AX" else ("CW",))
                and u["at"] in v["sites"] and u["kind"] in _TYPES
                and (u["kind"]=="hq")==(u["level"] in ("brigade","division"))
                and u["assigned"] not in groups and integer(u["stack"])
                and type(u["shell"]) is type(u["training"]) is bool
                and integer(u["cpa"],1) and token(u["spent"])
                and re.fullmatch("[0-9]+(/[1-9][0-9]*)?",u["spent"]),"DE_COUNTER")
        accounts._points["allowance"](organization._account(u),v["rules"])
        if k in v["casualties"]:
            require(u["kind"]!="hq" and all(t["attached"]!=k and t["assigned"]!=k
                    for t in units.values()),"DE_CASUALTY")
        if k in groups:
            role = groups[k]
            require(role in ("DE","IT","A1","A2","COMMAND") and u["level"]=="brigade"
                    and (role=="IT")== (u["nation"]=="IT")
                    and u["attached"] is None and u["assigned"] is None,"DE_GROUP")
            if role in ("A1","A2"):
                require(list(groups.values()).count(role)==1
                        and v["clock"]>=v["rules"]["artillery_at"][int(role[1])-1],"DE_ARTILLERY")
            if role=="COMMAND":
                require(list(groups.values()).count(role)==1
                        and v["clock"]>=v["rules"]["command_at"],"DE_COMMAND")
        if u["attached"] in groups:
            require(u["level"] in ("battalion","company")
                    and not any(t["attached"]==k for t in units.values()),"DE_NESTING")
    _stock(v)
    for k,u in units.items():
        if "ordinary_cpa" in u:
            require(u["cpa"]==v["guns"][v["equipped"][k][0]],"DE_CARRIED_ALLOWANCE")
    require(type(v["depleted"]) is dict and v["depleted"].keys()<=v["equipped"].keys()
            and all(integer(n,1) and n<=v["equipped"][k][1] for k,n in v["depleted"].items()),
            "DE_DEPLETED")
    require(type(v["offers"]) is list and len(v["offers"])<=128
            and len(set(map(canonical,v["offers"])))==len(v["offers"]),"DE_OFFERS")
    for row in v["offers"]:
        require(type(row) is list and len(row)==2 and type(row[1]) is list,"DE_PROPOSAL")
        op,a = row
        if op=="ARM":
            require(len(a)==2 and a[0] in v["stock"] and integer(a[1],1),"DE_ISSUE")
        else:
            require(op in ("JOIN","LEAVE","SHIFT") and len(a)==(1 if op=="LEAVE" else 2)
                    and a[0] in units and units[a[0]]["level"] in ("company","battalion")
                    and (op=="LEAVE" or a[1] in groups) and v["side"]=="AX","DE_MOVE")


def _children(s,k):
    return [j for j,u in s["units"].items() if u["attached"]==k]


def _branch(v,text,chart,reason):
    if text!=chart and v["policy"]=="COMMON":
        return reason
    require(chart if v["policy"]=="CHART" else text,"DE_LIMIT")
    return ""


def _capacity(s):
    v,units = s["plan"],s["units"]
    r = v["rules"]
    hierarchy.validate(units)
    active,hold,foreign,italian = [],"",0,0
    retained = set(s["retained"])
    for key,role in sorted(v["groups"].items()):
        members = [units[j] for j in _children(s,key)]
        germans = sum(u["nation"]=="DE" for u in members)
        if key in retained:
            require(role!="IT" and not germans,"DE_RETAIN")
        if not members and key not in retained:
            require(key not in s["equipped"],"DE_IDLE_ARMS")
            continue
        active.append(key)
        if role=="IT":
            italian+=1
            require(not germans,"DE_ITALIAN")
        else:
            require(germans or key in retained,"DE_ANCHOR")
            foreign+=len(members)-germans
            guns = sum(u["kind"]=="gun" for u in members)
            if role=="COMMAND":
                require(guns==len(members)<=r["command_max"]
                        and all(u["level"]=="battalion" for u in members),"DE_BATTERIES")
                continue
            require(guns<=(r["artillery_max"] if role in ("A1","A2") else r["guns"]),"DE_GUNS")
        limit,armor,infantry,companies = r["it" if role=="IT" else "de"]
        bns = [u["kind"] for u in members if u["level"]=="battalion"]
        small = [u for u in members if u["level"]=="company"]
        require(len(bns)<=limit and bns.count("armor")<=armor
                and bns.count("infantry")<=infantry,"DE_ARMS")
        free = min(r["free"],sum(not u["shell"] for u in small))
        issue = _branch(v,len(small)<=companies,len(members)-free<=limit,
                        "UNRESOLVED_DE_COMPANIES")
        hold = hold or issue
    require(italian<=r["active_it"] and foreign<=r["foreign"],"DE_NATIONAL")
    # Weapons carried by an otherwise empty HQ add no independent piece.
    view = {k:dict(side=u["side"],at=u["at"],size=u["level"],kind=u["kind"],stack=u["stack"],
                   company=u["level"]=="company",combat=u["kind"]!="hq",on_route=False,
                   motor=False,parent=u["attached"] or "") for k,u in units.items()}
    stacks = {}
    for at,(limit,used,city) in v["sites"].items():
        a = stacking.check(view,at,limit-used,r["route_stack"],r["company_max"],city=city)
        stacks[at]=a["stack"]+used
    s.update(active=active,stacks=stacks)
    return hold


def opening(v,*,expected):
    v = deepcopy(v)
    require(digest(v)==expected,"DE_SEAL")
    try:
        _check(v)
        s = dict(pin=expected,plan=v,units=deepcopy(v["units"]),retained=sorted(v["retained"]),
                 stock=deepcopy(v["stock"]),equipped=deepcopy(v["equipped"]),history=[],returned=[],
                 losses={},depleted={},ledger=[],reason="",phase="ORG",serial=0,used=[])
        for u in s["units"].values():
            u["cpa"]=u.pop("ordinary_cpa",u["cpa"])
        s["ordinary"]={k:u["cpa"] for k,u in s["units"].items()}
        # Host-certified losses precede this window. The CP entry is the
        # ordinary allowance, overridden only while guns remain with an HQ.
        for k,n in v["depleted"].items():
            weapon,count = s["equipped"].pop(k)
            s["depleted"][k]=[weapon,n]
            if n<count:
                s["equipped"][k]=[weapon,count-n]
        if v["side"]=="AX":
            for k,(weapon,_) in s["equipped"].items():
                s["units"][k]["cpa"]=v["guns"][weapon]
        require(not _capacity(s),"DE_INITIAL_CAPACITY")
        return s
    except (TypeError,KeyError,IndexError,AttributeError) as exc:
        raise ValueError("DE_SCHEMA") from exc


def _charge(s,k,n):
    organization._price({"units":s["units"],"rules":s["plan"]["rules"]},k,n)
    require(s["units"][k]["cohesion"]>s["plan"]["rules"]["collapse"],"DE_INACTIVE")


def _link(s,k,parent,window=1):
    u = s["units"][k]
    require(u["attached"]!=parent,"DE_DUPLICATE")
    s["history"].append(dict(time=s["plan"]["clock"]+[window,s["serial"]],unit=k,
                             relation="attached",before=u["attached"],after=parent))
    u["attached"]=parent


def _move(s,op,a):
    v,units = s["plan"],s["units"]
    k = a[0]
    old = units[k]["attached"]
    new = a[1] if op!="LEAVE" else None
    require((old is None)==(op=="JOIN") and old!=new and not _children(s,k),"DE_LINK")
    if op=="LEAVE":
        require(old in v["groups"],"DE_LEAVE")
    if new:
        parent = units[new]
        require(parent["at"]==units[k]["at"] and not parent["training"]
                and parent["cohesion"]>v["rules"]["collapse"],"DE_LOCATION")
    if old:
        price = v["rules"]["detach"]
        _charge(s,old,price)
    else:
        price = v["rules"]["attach"][1]
        _charge(s,new,price)
    _charge(s,k,price)
    _link(s,k,new)
    if new in s["retained"] and units[k]["nation"]=="DE":
        s["retained"].remove(new)
    if old in v["groups"]:
        left = _children(s,old)
        final = (v["groups"][old]!="IT" and units[k]["nation"]=="DE"
                 and all(units[p]["nation"]!="DE" for p in left))
        if final or (not left and v["groups"][old]=="IT"):
            if v["groups"][old]=="IT" and old in s["equipped"]:
                return "UNRESOLVED_DE_ITALIAN_EXIT"
            for j in sorted(left):
                _link(s,j,None)
            if old in s["equipped"]:
                weapon,n = s["equipped"].pop(old)
                s["returned"].append(dict(source=old,at=units[old]["at"],weapon=weapon,count=n))
                units[old]["cpa"]=s["ordinary"][old]
    return _capacity(s)


def _arm(s,a):
    v,u = s["plan"],s["units"]
    r = v["rules"]
    p,n = a
    lot = s["stock"][p]
    k = lot["to"]
    target,weapon = v["targets"][k],lot["weapon"]
    item = u[k]
    require(lot["trained"] and not lot["captured"] and lot["at"]==item["at"]
            and n<=lot["count"] and (k not in v["groups"] or k in s["active"]),"DE_STOCK")
    previous,size = s["equipped"].get(k,[weapon,0])
    require(previous==weapon,"DE_WEAPON")
    gt = v["clock"][0]
    parent = item["attached"]
    for j in (k,parent):
        if j:
            require(not u[j]["training"] and u[j]["cohesion"]>r["collapse"],"DE_INACTIVE")
    if v["side"]=="AX":
        require((size or n>=r["minimum"]) and size+n<=r["maximum"] and target[1],"DE_SIZE")
        require(all(a*100>=b*r["threshold"] for _,_,a,b in v["registry"].values()),"DE_FRACTION")
        german = item["nation"]=="DE"
        chart = gt>=r["de_gt" if german else "it_gt"] and (not german or target[0] in r["de_codes"])
        issue = _branch(v,True,chart,"UNRESOLVED_DE_AUTHORITY")
        if accounts._cost(item["spent"])>v["guns"][weapon]:
            issue = issue or "UNRESOLVED_DE_CPA"
        item["cpa"]=v["guns"][weapon]
    else:
        code,base,off,defense,historical = target
        require(gt>=r["cw_gt"] and size+n<=r["cw_max"][int(historical)],"DE_BRITISH")
        owners = set()
        j = item["assigned"]
        while j:
            owners.add(j)
            j=u[j]["assigned"]
        require(all(a==b for _,holder,a,b in v["registry"].values() if holder in owners),"DE_PARENT")
        text = base==r["cw_cpa"] and off in r["cw_attack"] and defense==r["cw_defense"]
        issue = _branch(v,text,code in r["cw_codes"],"UNRESOLVED_DE_AUTHORITY")
    if not v["coverage"]:
        issue = issue or "UNRESOLVED_DE_COVERAGE"
    due = Fraction(n*r["cost"],r["block"])
    if due.denominator!=1:
        if v["rounding"]=="COMMON":
            issue = issue or "UNRESOLVED_DE_PRICE"
        elif v["rounding"]=="UP":
            due = -(-due//1)
        elif v["rounding"]=="DOWN":
            due = due//1
    if issue:
        return issue
    _charge(s,k,due)
    if parent:
        _charge(s,parent,due)
    lot["count"]-=n
    s["equipped"][k]=[weapon,size+n]
    return ""


def _end(s):
    v = s["plan"]
    for k in v["casualties"]:
        u = s["units"][k]
        parent = u["attached"]
        if parent:
            _link(s,k,None,2)
            if (v["groups"].get(parent)=="IT" and parent in s["equipped"]
                    and not _children(s,parent)):
                return "UNRESOLVED_DE_ITALIAN_EXIT"
            if (parent in v["groups"] and u["nation"]=="DE"
                    and not any(s["units"][j]["nation"]=="DE" for j in _children(s,parent))):
                s["retained"].append(parent)
        if k in s["equipped"]:
            s["losses"][k]=s["equipped"].pop(k)
        del s["units"][k]
    s["retained"].sort()
    s["phase"]="DONE"
    return _capacity(s)


def _action(s,op,args):
    s["serial"]+=1
    if op=="END":
        return _end(s)
    if op=="ARM":
        return _arm(s,args)
    return _move(s,op,args)


def choices(s,actor):
    if actor!=s["plan"]["side"] or s["phase"]!="ORG":
        return
    for op,args in s["plan"]["offers"]:
        if [op,args] in s["used"]:
            continue
        try:
            _action(deepcopy(s),op,args)
        except ValueError:
            continue
        yield op,deepcopy(args)
    yield "END",[]


def _step(s,actor,op,args):
    require(actor in SIDES and actor==s["plan"]["side"] and s["phase"]=="ORG"
            and token(op) and type(args) is list and [op,args] not in s["used"]
            and ((op=="END" and not args) or any(canonical(row)==canonical([op,args])
                for row in s["plan"]["offers"])),"DE_ORDER")
    trial = deepcopy(s)
    issue = _action(trial,op,args)
    if issue:
        s.update(phase="UNRESOLVED",reason=issue)
    else:
        trial["used"].append([op,deepcopy(args)])
        s.update(trial)


def apply(s,actor,op,args,roll):
    _step(s,actor,op,args)
    s["ledger"].append([actor,op,deepcopy(args)])


def _amounts(s):
    totals = Counter()
    for b in s["stock"].values():
        totals[b["weapon"]]+=b["count"]
    for v in s["equipped"].values():
        totals[v[0]]+=v[1]
    return totals


def validate(s):
    try:
        require(type(s["ledger"]) is list,"DE_EVENTS")
        check = opening(s["plan"],expected=s["pin"])
        for row in s["ledger"]:
            require(type(row) is list and len(row)==3,"DE_EVENT")
            _step(check,*row)
        check["ledger"]=s["ledger"]
        require(canonical(s)==canonical(check),"DE_REPLAY")
        counts = _amounts(s)
        for b in s["returned"]:
            counts[b["weapon"]]+=b["count"]
        for weapon,n in (*s["losses"].values(),*s["depleted"].values()):
            counts[weapon]+=n
        require(counts==_amounts(s["plan"]),"DE_BALANCE")
        snapshot = hierarchy.snapshot(s["plan"]["units"],s["history"],
                                      s["plan"]["clock"]+[2,s["serial"]+1])
        require(all(snapshot[k]["attached"]==u["attached"] and snapshot[k]["assigned"]==u["assigned"]
                    for k,u in s["units"].items()),"DE_HISTORY")
    except (TypeError,KeyError,IndexError,AttributeError) as exc:
        raise ValueError("DE_STATE") from exc


def observe(s,actor):
    out = dict(phase=s["phase"],clock=s["plan"]["clock"])
    if actor==s["plan"]["side"]:
        out.update({k:s[k] for k in ("units","active","stacks","stock","equipped","returned","reason")})
    return deepcopy(out)


def release(bundle,*,expected):
    from .engine import restore
    game = restore(bundle,expected=expected)
    s = game.state
    require(bundle["domain"]==name and s["phase"]=="DONE","DE_INCOMPLETE")
    u = s["units"]
    if s["plan"]["side"]=="AX":
        for k in s["equipped"]:
            u[k]["ordinary_cpa"]=s["ordinary"][k]
    stock,pending,reassign = {},{},{}
    for key,lot in s["stock"].items():
        if not lot["count"]:
            continue
        if lot["to"] in u:
            stock[key]=lot
        else:
            reassign[key]=lot["to"]
            pending[key]=lot|{"to":None}
    targets = {k:t for k,t in s["plan"]["targets"].items() if k in u}
    return dict(proof=expected,strict=False,ranked=False,stock=stock,targets=targets,pending=pending,
                reassign=reassign,**{k:s[k] for k in ("units","active","stacks","equipped","returned",
                                                       "retained","losses","depleted","history")})
