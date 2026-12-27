"""DF. Modernization in a sealed reorganization window.

The host authenticates deployment profiles, arrivals, active assignments,
physical identities, remaining stocks and finite combinations of supplies.
Rates and candidate letters are manifest data, never player arguments.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
import json
import re

from . import accounts,hierarchy,organization,schedule
from .kernel import SIDES,canonical,digest,integer,require,token

name = "DF/modernization-v1"
empty_at_start = ("ledger",)
_NATIONS = {"IT","DE","CW"}
_TARGETS = ("car","recce","infantry")


def _keys(x,names):
    return type(x) is dict and x.keys()==set(names.split())


def _positive(x,n):
    return type(x) is list and len(x)==n and all(integer(a,1) for a in x)


def _rates(r):
    fields = "start block cost bonus_limit static_cpa idle_gain vacate_gain"
    require(_keys(r,fields+" collapse infantry new listed text chart inf_codes uses classes costs recon")
            and all(integer(r[k],1) for k in fields.split()) and type(r["collapse"]) is int
            and r["collapse"]<0 and _positive(r["infantry"],7)
            and max(r["start"],r["infantry"][0])<=111 and _positive(r["new"],2)
            and _positive(r["costs"],4) and type(r["listed"]) is list and r["listed"]
            and all(integer(x,1) for x in r["listed"]) and token(r["recon"])
            and all(type(r[f]) is dict and r[f].keys()==_NATIONS
                    for f in ("text","chart","uses","classes")),"DF_RULES")
    for nation,rows in r["classes"].items():
        require(type(rows) is dict and rows and all(schedule._ids(r[f][nation])
                for f in ("text","chart","uses")) and "infantry" not in r["uses"][nation],"DF_COUNTRY")
        for code,row in rows.items():
            require(token(code) and type(row) is list and len(row)==5
                    and (row[0]=="scout" or row[0]=="infantry" and nation=="CW")
                    and all(integer(x) for x in row[1:4]) and integer(row[4],1),"DF_PROFILE")
    require(r["recon"] in r["uses"]["IT"] and not any(r["recon"] in r["uses"][k]
            for k in ("DE","CW")),"DF_RECON")
    require(schedule._ids(r["inf_codes"])<={k for k,row in r["classes"]["CW"].items()
            if row[0]=="infantry"},"DF_CODES")


def _authority(v,k):
    """Assess the identity at entry independently of current effectiveness."""
    u,r = v["units"][k],v["rules"]
    kind,code,nation = u["kind"],u["code"],u["nation"]
    require(kind in _TARGETS,"DF_OTHER")
    _,aa,off,defense,_ = r["classes"][nation][code]
    issue = "" if u["known"] else "UNRESOLVED_DF_IDENTITY"
    if kind=="infantry":
        require(v["clock"][0]>=r["infantry"][0],"DF_FOOT_DATE")
        text = [off,defense]==r["infantry"][1:3]
        chart = code in r["inf_codes"]
    else:
        require(not aa and v["clock"][0]>=r["start"],"DF_SCOUT_ENTRY")
        if nation=="CW":
            j = u["assigned"]
            while j:
                parent = v["units"][j]
                if not parent["known"]:
                    issue = issue or "UNRESOLVED_DF_LINEAGE"
                    break
                require(parent["kind"] not in ("infantry_division","exception"),"DF_INF_DIVISION")
                j = parent["assigned"]
        text,chart = [code in r[f][nation] for f in ("text","chart")]
        if off not in r["listed"]:
            require(v["assault"]!="LISTED","DF_ASSAULT")
            if v["assault"]=="COMMON":
                issue = issue or "UNRESOLVED_DF_ATTACK"
    if text!=chart and v["policy"]=="COMMON":
        issue = issue or "UNRESOLVED_DF_CODE"
    else:
        require(chart if v["policy"]=="CHART" else text,"DF_CODE")
    return issue


def _ratings(v,k,changed):
    u,r = v["units"][k],v["rules"]
    kind,aa,off,defense,_ = r["classes"][u["nation"]][u["code"]]
    if not changed:
        return [aa,off,defense]
    if kind=="infantry":
        return [aa,*r["infantry"][3:5]]
    return [*r["new"],defense]


def _roster(v):
    units,r = v["units"],v["rules"]
    hierarchy.validate(units)
    require(0<len(units)<=512,"DF_SIZE")
    for k,u in units.items():
        require(_keys(u,"side nation kind level at assigned attached spent training cohesion cpa "
                        "code steps changed known arrived")
                and u["side"]==v["side"] and u["nation"] in _NATIONS
                and (u["side"]=="CW")== (u["nation"]=="CW") and integer(u["cpa"],1)
                and type(u["cohesion"]) is int and all(type(u[f]) is bool
                     for f in ("known","training","changed")),"DF_UNIT")
        schedule._date(u["arrived"])
        require(u["arrived"]<=v["clock"],"DF_ARRIVAL")
        accounts._points["allowance"](organization._account(u),r)
        kind = u["kind"]
        if u["level"] in ("division","brigade"):
            require(kind in ("infantry_division","exception","other_hq")
                    and (kind!="infantry_division" or u["level"]=="division")
                    and (kind!="exception" or u["level"]=="brigade")
                    and u["code"] is u["steps"] is None and not u["changed"],"DF_PARENT")
        else:
            require(u["level"]=="battalion" and integer(u["steps"],1) and token(u["code"])
                    and kind in (*_TARGETS,"other"),"DF_BATTALION")
            rows = r["classes"][u["nation"]]
            if kind=="other":
                require(not u["changed"] and u["code"] not in rows,"DF_UNRELATED")
            else:
                row = rows[u["code"]]
                require((row[0]=="infantry")== (kind=="infantry") and u["steps"]<=row[4],"DF_TOE")
    ratings = {}
    for k,u in units.items():
        if u["kind"] in _TARGETS:
            if u["changed"]:
                require(not _authority(v,k),"DF_PRIOR")
            ratings[k]=_ratings(v,k,u["changed"])
    return ratings


def _inventory(v):
    stock,offers = v["stock"],v["offers"]
    require(type(stock) is dict and stock.keys().isdisjoint(v["units"])
            and type(offers) is dict and len(offers)<=128,"DF_STORE")
    for k,t in stock.items():
        require(token(k) and _keys(t,"nation to at model count trained purpose spent")
                and t["nation"] in _NATIONS and t["to"] in v["units"] and token(t["at"])
                and integer(t["count"],1) and type(t["trained"]) is bool and token(t["model"])
                and t["purpose"] in ("IMPROVE","RESTORE"),"DF_LOT")
        accounts._cost(t["spent"])
    for key,request in offers.items():
        require(token(key) and type(request) is list and len(request)==2 and request[0]
                in ("IMPROVE","RESTORE") and type(request[1]) is list and request[1],"DF_OFFER")
        seen = set()
        for pair in request[1]:
            require(type(pair) is list and len(pair)==2 and pair[0] in stock and pair[0] not in seen
                    and integer(pair[1],1),"DF_PACKAGE")
            seen.add(pair[0])


def opening(v,*,expected):
    require(digest(v)==expected,"DF_PIN")
    # Break possible aliases between independent lots before posting expenses.
    v = json.loads(canonical(v))
    try:
        require(_keys(v,"proof clock side rules policy assault rounding units stock offers"
                      +(" retired" if "retired" in v else ""))
                and token(v["proof"]) and re.fullmatch("[0-9a-f]{64}",v["proof"])
                and v["side"] in SIDES and v["policy"] in ("COMMON","TEXT","CHART")
                and v["assault"] in ("COMMON","LISTED","ALL_ZERO")
                and v["rounding"] in ("COMMON","EXACT","UP","DOWN"),"DF_MANIFEST")
        schedule._date(v["clock"])
        _rates(v["rules"])
        ratings = _roster(v)
        _inventory(v)
        require(schedule._ids(v.get("retired",[])).isdisjoint(v["stock"].keys()|v["units"].keys()),
                "DF_RETIRED")
        return dict(plan=v,pin=expected,units=deepcopy(v["units"]),ratings=ratings,
                    stock=deepcopy(v["stock"]),receipts=[],phase="ORG",reason="",ledger=[])
    except (TypeError,KeyError,IndexError,AttributeError) as exc:
        raise ValueError("DF_SCHEMA") from exc


def _fill(s,key):
    v = s["plan"]
    op,draw = v["offers"][key]
    r = v["rules"]
    first = s["stock"][draw[0][0]]
    k,model = first["to"],first["model"]
    u = s["units"][k]
    foot = u["kind"]=="infantry"
    require(u["kind"] in _TARGETS and u["changed"]==(op=="RESTORE"),"DF_ORDER")
    for lot,n in draw:
        item = s["stock"][lot]
        require(item["to"]==k and item["at"]==u["at"] and item["nation"]==u["nation"]
                and item["model"]==model and item["count"]>=n and item["purpose"]==op
                and (foot and op=="IMPROVE" or item["trained"])
                and accounts._cost(item["spent"])<=u["cpa"],"DF_AVAILABLE")
    total = sum(n for _,n in draw)
    cap = r["classes"][u["nation"]][u["code"]][4]
    if foot:
        require(model=="infantry","DF_CATEGORY")
        if op=="IMPROVE":
            require(total==u["steps"]*r["infantry"][5],"DF_SIMULTANEOUS")
            gain = 0
        else:
            gain,extra = divmod(total,r["infantry"][6])
            require(not extra and u["steps"]+gain<=cap,"DF_ROOM")
    else:
        require(op=="IMPROVE" and model in r["uses"][u["nation"]],"DF_MODEL")
        index = 2*int(model!=r["recon"])+int(u["kind"]=="car")
        require(total==r["costs"][index],"DF_CONVERSION")
        gain = int(u["steps"]<cap)
    issue = _authority(v,k)
    due = Fraction(total*r["cost"],r["block"])
    if due.denominator>1:
        if v["rounding"]=="COMMON":
            issue = issue or "UNRESOLVED_DF_PRICE"
        elif v["rounding"]=="UP":
            due = -(-due//1)
        elif v["rounding"]=="DOWN":
            due = due//1
    billed = [k]
    if u["attached"]:
        billed.append(u["attached"])
    for j in billed:
        if not s["units"][j]["known"]:
            issue = issue or "UNRESOLVED_DF_IDENTITY"
        try:
            organization._price(dict(rules=r,units=s["units"]),j,due)
        except ValueError as exc:
            if str(exc)!="UNRESOLVED_FRACTIONAL_DP":
                raise
            issue = issue or str(exc)
        require(s["units"][j]["cohesion"]>r["collapse"],"DF_INACTIVE")
    if issue:
        return issue
    for lot,n in draw:
        s["stock"][lot]["count"]-=n
    u["steps"]+=gain
    u["changed"]=True
    s["ratings"][k]=_ratings(v,k,True)
    s["receipts"].append(dict(id=key,action=op,unit=k,draw=deepcopy(draw),model=model,
                              gain=gain,cp=str(due),billed=billed))
    return ""


def choices(s,actor):
    if actor!=s["plan"]["side"] or s["phase"]!="ORG":
        return
    used = {row["id"] for row in s["receipts"]}
    for key in sorted(s["plan"]["offers"].keys()-used):
        try:
            _fill(deepcopy(s),key)
        except ValueError:
            continue
        yield "APPLY",[key]
    yield "END",[]


def _step(s,actor,op,a):
    require(actor==s["plan"]["side"] and s["phase"]=="ORG" and type(a) is list,"DF_TURN")
    if op=="END":
        require(not a,"DF_END")
        s["phase"]="DONE"
    else:
        require(op=="APPLY" and len(a)==1 and token(a[0]) and a[0] in s["plan"]["offers"]
                and not any(e["id"]==a[0] for e in s["receipts"]),"DF_KEY")
        trial = deepcopy(s)
        issue = _fill(trial,a[0])
        if issue:
            s.update(phase="UNRESOLVED",reason=issue)
        else:
            s.update(trial)
    s["ledger"].append([actor,op,deepcopy(a)])


def apply(s,actor,op,args,roll):
    _step(s,actor,op,args)


def validate(s):
    try:
        check = opening(s["plan"],expected=s["pin"])
        require(type(s["ledger"]) is list,"DF_LEDGER")
        for row in s["ledger"]:
            require(type(row) is list and len(row)==3,"DF_EVENT")
            _step(check,*row)
        require(canonical(check)==canonical(s),"DF_REPLAY")
        used,gain = Counter(),Counter()
        for item in s["receipts"]:
            gain[item["unit"]]+=item["gain"]
            for lot,n in item["draw"]:
                used[lot]+=n
        require(all(lot["count"]==s["stock"][k]["count"]+used[k] for k,lot in s["plan"]["stock"].items())
                and all(s["units"][k]["steps"]==s["plan"]["units"][k]["steps"]+gain[k]
                        for k in s["ratings"]),"DF_BALANCE")
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError("DF_STATE") from exc


def observe(s,actor):
    view = dict(phase=s["phase"],clock=s["plan"]["clock"])
    if actor==s["plan"]["side"]:
        view.update({k:s[k] for k in ("reason","units","ratings","stock","receipts")})
        view["offers"]=s["plan"]["offers"]
    return deepcopy(view)


def release(bundle,*,expected):
    from .engine import restore
    game = restore(bundle,expected=expected)
    s = game.state
    require(bundle["domain"]==name and s["phase"]=="DONE","DF_INCOMPLETE")
    stock = {k:p for k,p in s["stock"].items() if p["count"]}
    return dict(proof=expected,strict=False,ranked=False,stock=stock,
                **{k:s[k] for k in ("units","ratings","receipts")})


def followup(bundle,window,*,expected,authorized):
    """Use an immediate next OS with a second, externally verified delivery.

    The host checks that no other event altered these profiles, attachments,
    strength, cohesion or stocks during the intervening phases.
    """
    from .engine import restore
    game = restore(bundle,expected=expected)
    s = game.state
    require(bundle["domain"]==name and s["phase"]=="DONE","DF_INCOMPLETE")
    window = json.loads(canonical(window))
    require(digest(window)==authorized and _keys(window,"prior clock quiet arrivals offers")
            and window["prior"]==expected and window["quiet"] is True
            and type(window["arrivals"]) is dict,"DF_INTERVAL")
    v = s["plan"]
    gt,os = v["clock"]
    schedule._date(window["clock"])
    require(window["clock"]==([gt+1,1] if os==3 else [gt,os+1]),"DF_SEQUENCE")
    stock = {k:p for k,p in s["stock"].items() if p["count"]}
    retired = set(v.get("retired",[])) | (s["stock"].keys()-stock.keys())
    require((stock.keys() | retired).isdisjoint(window["arrivals"]),"DF_REUSED_LOT")
    require(all(accounts._cost(row["spent"])<=s["units"][row["to"]]["cpa"]
                for row in stock.values()),"UNRESOLVED_DF_POINT_COLLAPSE")
    for row in [*s["units"].values(),*stock.values()]:
        row["spent"]="0"
    child = v|dict(units=s["units"],clock=window["clock"],offers=window["offers"],
                   proof=authorized,stock=stock|window["arrivals"],retired=sorted(retired))
    return opening(child,expected=digest(child))
