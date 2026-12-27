"""CP. Sealed one-edge mine approaches in consecutive movement segments.

The host supplies formations, valid adjacency, roles and the absolute
movement ceiling for each account. Movement charges are per counter.
Nothing revealed on entry may affect the options offered before entry.
"""
from copy import deepcopy
import re

from . import accounts, minefield, terrain
from .kernel import SIDES, canonical, digest, integer, require, token

name = "CP/breaching-v1"
_SOURCE = {"proof","side","marker","origin","rates","dp","parties","ledger","waves",
           "price","dummy_loss","remove"}
_ACCOUNT = {"side","parent","size","cpa","transport","cohesion","training","spent"}
_GROUND = {"at","terrain","known","mine","mine_owner","decoy"}


def _check(v):
    require(type(v) is dict and set(v)==_SOURCE and token(v["proof"])
            and re.fullmatch("[0-9a-f]{64}",v["proof"]) and v["side"] in SIDES
            and v["price"] in ("COMMON","MINE","ENGINEERS","CHART")
            and v["dummy_loss"] in ("COMMON","INERT","EXPOSE")
            and v["remove"] in ("COMMON","REVEAL","SEGMENT","PHASE"),"CP_INPUT")
    m,r = v["marker"],v["rates"]
    require(type(m) is dict and m.keys()==_GROUND and type(m["known"]) is bool
            and m["terrain"] in terrain.LAND and v["origin"] in terrain.LAND
            and not (m["known"] and m["decoy"]),"CP_GROUND")
    minefield._marker(m)
    require(type(r) is dict and type(r["mine"]) is dict and integer(r["hit"],1) and r["hit"]<=6
            and integer(r["nonmotor_max"],1) and terrain.number(r["voluntary_factor"])>=1
            and integer(r["escort_extra"],1) and type(r["escort_total"]) is list
            and len(r["escort_total"])==2 and all(integer(x,1) for x in r["escort_total"])
            and type(r["mine_bp"]) is list and len(r["mine_bp"])==2
            and all(integer(x) for x in r["mine_bp"]),"CP_RATE")
    for mode in ("friendly","enemy","friendly_engineer","enemy_engineer"):
        values = r["mine"].get(mode)
        require(type(values) is list and len(values)==2 and all(integer(n)
                or n=="CPA" and mode=="enemy" and i==1 for i,n in enumerate(values)),"CP_RATE")
    parties,books = v["parties"],v["ledger"]
    require(type(parties) is dict and parties and type(books) is dict and parties.keys()==books.keys()
            and all(type(b) is dict and b.keys()==_ACCOUNT and b["side"]==v["side"]
                    and b["parent"] is None for b in books.values()),"CP_LEDGER")
    accounts.validate(books,v["dp"])
    for k,u in parties.items():
        require(type(u) is dict and u.keys()=={"pool","steps","role","limit","own"}
                and u["pool"] in ("foot","mounted","tank","trucks") and integer(u["steps"],1)
                and (u["pool"]!="foot" or books[k]["transport"] is None)
                and (u["role"]=="line" or (u["role"]=="engineer" or
                    u["role"]=="hq" and v["side"]=="CW") and u["pool"] in ("foot","mounted"))
                and terrain.number(u["own"])<=terrain.number(books[k]["spent"])
                and terrain.number(u["limit"])>=0,"CP_UNIT")
        terrain.quote(r,v["side"],"line",u["pool"]!="foot",v["origin"],m["terrain"],"","","","normal")
    require(sum(u["pool"]=="trucks" for u in parties.values())<=1,"CP_POOL")
    require(type(v["waves"]) is list and v["waves"],"CP_WAVES")
    groups,used = set(),set()
    for wave in v["waves"]:
        require(type(wave) is dict and wave,"CP_WAVE")
        for key,group in wave.items():
            require(token(key) and key not in groups and type(group) is list and group
                    and all(token(k) and k in parties and k not in used for k in group)
                    and len(set(group))==len(group)
                    and sum(parties[k]["role"]!="line" for k in group)<=1
                    and (len(group)==1 or all(parties[k]["pool"]!="trucks" for k in group)),"CP_GROUP")
            groups.add(key)
            used.update(group)
    require(used==parties.keys(),"CP_GROUP")


def opening(v, *, expected):
    require(digest(v)==expected,"CP_MANIFEST")
    try:
        _check(v)
    except (KeyError,AttributeError,IndexError,TypeError) as exc:
        raise ValueError("CP_SCHEMA") from exc
    return dict(source=deepcopy(v),manifest=expected,ground=deepcopy(v["marker"]),
                ledger=deepcopy(v["ledger"]),moved={},phase="MOVE",index=0,hold=None)


def validate_initial(s):
    require(canonical(s)==canonical(opening(s["source"],expected=s["manifest"])),"CP_INITIAL")


def validate(s):
    require(type(s) is dict and s.keys()=={"source","manifest","ground","ledger","moved",
            "phase","index","hold"} and digest(s["source"])==s["manifest"]
            and s["phase"] in ("MOVE","HELD","DONE") and integer(s["index"])
            and (s["hold"] is not None)==(s["phase"]=="HELD")
            and type(s["ground"]) is dict and type(s["ledger"]) is dict
            and type(s["moved"]) is dict and s["moved"].keys()<=s["ledger"].keys(),"CP_STATE")


def _price(s,k,covered):
    v,g = s["source"],s["ground"]
    u,r = v["parties"][k],v["rates"]
    motor = u["pool"]!="foot"
    cp,bp = terrain.quote(r,v["side"],"line",motor,v["origin"],g["terrain"],"","","","normal")
    if not g["mine"]:
        return cp,bp
    cpa = accounts.summary(s["ledger"],k,v["dp"])["cpa"]
    if not covered or g["mine_owner"]==v["side"]:
        return minefield.price(r,v["side"],g,dict(u,engineer=covered,cpa=cpa,from_land=v["origin"]))
    prices = dict(CHART=cp+r["mine"]["enemy_engineer"][int(motor)],
                  ENGINEERS=r["escort_total"][int(motor)],MINE=cp+r["escort_extra"])
    if v["price"]=="COMMON":
        require(len(set(prices.values()))==1,"UNRESOLVED_CP_PRICE")
    return prices.get(v["price"],prices["MINE"]),bp+(r["mine_bp"][1] if motor else 0)


def _quote(s,key):
    v = s["source"]
    group = v["waves"][s["index"]][key]
    require(s["moved"].keys().isdisjoint(group),"CP_REPEATED")
    covered = any(v["parties"][k]["role"]!="line" for k in group)
    if s["ground"]["mine"] and s["ground"]["mine_owner"]==v["side"]:
        require(all(v["parties"][k]["role"]!="hq" for k in group),"UNRESOLVED_CP_FRIENDLY_HQ")
    ledger,charges = s["ledger"],{}
    for k in sorted(group):
        cp,bp = _price(s,k,covered)
        require(terrain.number(ledger[k]["spent"])+cp<=terrain.number(v["parties"][k]["limit"]),
                "ILLEGAL_CP_LIMIT")
        unit,rate = v["parties"][k],v["rates"]
        if unit["pool"]=="foot" and ledger[k]["cpa"]<=rate["nonmotor_max"]:
            require(terrain.number(unit["own"])+cp<=ledger[k]["cpa"]*terrain.number(rate["voluntary_factor"]),
                    "ILLEGAL_CP_LIMIT")
        ledger = accounts.charge(ledger,k,v["dp"],"MOVE",str(cp))
        charges[k] = dict(cp=str(cp),bp=str(bp),steps=v["parties"][k]["steps"],die=None)
    return ledger,charges,covered


def _menu(s):
    if s["phase"]!="MOVE":
        return
    for key in sorted(s["source"]["waves"][s["index"]]):
        try:
            _quote(s,key)
        except ValueError as exc:
            if str(exc).startswith("UNRESOLVED_"):
                yield key,"disputed"
            elif str(exc) not in ("CP_REPEATED","ILLEGAL_CP_LIMIT","INCAPACITATED"):
                raise
        else:
            yield key,"legal"


def choices(s,actor):
    if actor==s["source"]["side"] and s["phase"]=="MOVE":
        for k,status in _menu(s):
            if status=="legal":
                yield "ENTER",[k]
        yield "CLOSE",[]


def observe(s,actor):
    g,v = s["ground"],s["source"]
    out = dict(mine=g["mine"],at=g["at"],phase=s["phase"],segment=s["index"])
    if g["mine"] and (g["known"] or actor==g["mine_owner"]):
        out.update(decoy=g["decoy"])
    if actor==v["side"]:
        out.update(moved=s["moved"],ledger=s["ledger"],hold=s["hold"],
                   disputed=[k for k,status in _menu(s) if status=="disputed"])
    return out


def apply(s,actor,op,args,dice):
    v,g = s["source"],s["ground"]
    if op=="CLOSE":
        s["index"] += 1
        final = s["index"]==len(v["waves"])
        if g["mine"] and g["known"] and g["decoy"] and (final or v["remove"]=="SEGMENT"):
            s["ground"] = minefield._remove(g)
        if final:
            s["phase"] = "DONE"
        return
    ledger,charges,covered = _quote(s,args[0])
    s["ledger"] = ledger
    s["moved"].update(charges)
    if not g["mine"] or g["mine_owner"]==actor:
        return
    g["known"] = True
    exposed = [k for k in charges if not covered and v["parties"][k]["pool"]!="foot"]
    if g["decoy"] and exposed and v["dummy_loss"]=="COMMON":
        s.update(phase="HELD",hold="UNRESOLVED_CP_DUMMY_LOSS")
        return
    if not g["decoy"] or v["dummy_loss"]=="EXPOSE":
        for k in exposed:
            row = charges[k]
            row["die"] = dice(6)
            row["steps"] -= int(row["die"]>=v["rates"]["hit"])
    if g["decoy"]:
        if v["remove"]=="REVEAL":
            s["ground"] = minefield._remove(g)
        elif v["remove"]=="COMMON":
            s.update(phase="HELD",hold="UNRESOLVED_CP_REMOVAL")


def clearance(v, *, expected):
    """Host audit for the specifically identified CW tank pair only (§23.15).

    The signed projection contains post-service status and the complete OS
    trace including both endpoints. Counts are special vehicles on this
    physical counter, not total TOE or assets transferable between counters.
    """
    require(digest(v)==expected,"CP_MANIFEST")
    require(type(v) is dict and v.keys()=={"proof","pair","minimum","unit","face","service","at",
            "marker","visits","complete"} and token(v["proof"]) and
            re.fullmatch("[0-9a-f]{64}",v["proof"]) and v["complete"] is True
            and type(v["at"]) is list and len(v["at"])==2 and all(integer(i,1) for i in v["at"])
            and v["at"][0]<=111 and v["at"][1]<=3 and integer(v["minimum"],1)
            and v["service"] in ("PRESENT","BEFORE","HELD","AWAY","LOST","UNRESOLVED"),
            "CP_CLEAR_SOURCE")
    pair,g = v["pair"],v["marker"]
    require(type(pair) is dict and len(pair)==2 and all(token(k) and token(f) for k,f in pair.items())
            and len(set(pair.values()))==2 and token(v["unit"]) and token(v["face"])
            and pair.get(v["unit"])==v["face"],"CP_CLEAR_ID")
    minefield._marker(g)
    require(g.keys()==_GROUND and g["known"] is True and not g["decoy"]
            and g["terrain"] in terrain.LAND,"CP_CLEAR_GROUND")
    entries = v["visits"]
    require(type(entries) is list and len(entries)>=2 and
            all(type(r) is list and len(r)==4 and token(r[0]) and integer(r[1]) for r in entries),
            "CP_CLEAR_TRACE")
    require(all(a[1]>=b[1] for a,b in zip(entries,entries[1:])),"CP_CLEAR_INCREASE")
    movement = sum(terrain.number(r[2]) for r in entries)
    other = sum(terrain.number(r[3]) for r in entries)
    out = deepcopy(g)
    if v["service"]!="PRESENT":
        status = "UNAVAILABLE"
    elif entries[-1][1]<v["minimum"]:
        status = "BELOW"
    elif any(r[0]!=g["at"] for r in entries):
        status = "LEFT"
    elif movement:
        status = "MOVED"
    elif other:
        status = "UNRESOLVED"
    else:
        status = "CLEARED"
        out = minefield.clear(g,engineer=True,began=entries[0][0],ended=entries[-1][0],
                              stayed=True,spent=0)
    return dict(status=status,ground=out,approved=False,manifest=expected)
