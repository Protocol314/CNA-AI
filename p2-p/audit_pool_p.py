"""Rebuild a P2-P joint-custody journal from validated combat or P2-O evidence.

Only the guard orders come from the presented command log. Prisoner amounts,
unit locations, recovery contacts and outside events are derived separately.
"""
import re

import check_escape_o as escape
import check_pool_p as pool
import check_prison_n
from custody import check,digest
from fixtures_p import CASES,REMOTE,ROUTES,corridor,ORIGINS
from window_k import _same


_PROFILE = "DEV-LAND-HANDOFF"
_PARENT = "4ad5cff2d727bdcebf51f5abc28c0c5ba252115061b96d50110973b3c8a7314a"


def _source(records,key):
    matches = [r for r in records if r["id"]==key]
    check(len(matches)==1,"POOL_SOURCE")
    source, = matches
    check(source["hash"]==digest({k:v for k,v in source.items() if k!="hash"}),"POOL_SOURCE_HASH")
    return source


def _from_battle(episode,paths,rules):
    check(episode["profile"]==_PROFILE and episode["parent"]==_PARENT
          and len(episode["rounds"])==1,"POOL_BATTLE")
    combats = episode["rounds"][0]["combats"]
    check(len(combats)==2 and {c["info"]["target"] for c in combats}==paths.keys()=={"w","s"},
          "POOL_TARGETS")
    rows,placements,lots = [],[],[]
    for c in combats:
        h = c["info"]["target"]
        check(c["battle"]["surrender"]==["AX"] and c["vacancy"]["at"]==h,"POOL_SURRENDER")
        for k,n,taken in c["claims"]["AX"]:
            check(n==taken>0 and c["removed"][k]["at"]==h,"POOL_LOSS")
            lot = dict(round=1,target=h,source=k,at=h,captor="CW",count=taken,cause="SURRENDER")
            lots.append(lot)
            site = check_prison_n.relocate(c["units"],rules,[lot],paths[h])
            placements.append([k,site])
            rows.append([k,site["at"],taken])
    check(_same(lots,episode["prisoners"]["lots"]),"POOL_INTAKE")
    return pool.initial(episode["before"]["units"],"CW",rows,rules),placements


def _initial(p,episodes,key):
    check(type(key) is str and key in CASES,"POOL_CASE")
    rules = p.dp.movement
    if key in ROUTES:
        name,paths = ROUTES[key]
        source = _source(episodes,name)
        check(source["hash"]==ORIGINS[name],"POOL_ORIGIN")
        state,placements = _from_battle(source,paths,rules)
    else:
        check(key in REMOTE,"POOL_FIXTURE")
        source = _source(p.parent["fates"],"recapture")
        units,rows = corridor(key)
        state = pool.initial(units,"AX",rows,rules,layout=source["initial"]["layout"])
        placements = []
    head = dict(profile=_PROFILE,id=key,parent=_PARENT,source=source["hash"],
                placements=placements,initial=digest(state))
    return state,head,source


def _entry(state,prior,donor,lot):
    """Only an isolated escape group may receive a host-certified entry."""
    at = lot["at"]
    check(lot["phase"]=="FREE" and at not in state["sites"]
          and all(u["at"]!=at for u in state["units"].values())
          and not any(g["at"]==at and g["guards"] for g in state["groups"].values())
          and not any(r["closing"]["at"]==at and r["closing"]["phase"]=="FREE" for r in prior),
          "POOL_ENTRY_SITE")
    u = state["units"][donor]
    neighbors = escape._map(state["layout"],lot["contacts"],at)[at]
    check(u["side"]==state["captor"]=="AX" and state["line"][donor]==u["toe"]
          and u["at"] in neighbors,"POOL_ENTRANT")
    # The state is a fresh replay snapshot returned by the independent reader.
    u["at"] = at


def _lot(key,state,lots,source,rules):
    index = len(lots)
    e = state["escapes"][index]
    friends = sorted({u["at"] for u in state["units"].values() if u["side"]!=state["captor"]})
    initial = escape.start(state["layout"],int(rules["terrain"]["clear"][0]),friends,
                           e["at"],e["count"])
    entrant,orders = REMOTE.get(key,{}).get(e["id"],(None,[]))
    current,events = initial,[]
    for j,(kind,args) in enumerate(orders):
        if kind=="ENTRY":
            check(j+1==len(orders),"POOL_ENTRY_ORDER")
            _entry(state,lots,entrant,current)
        current = escape.event(current,kind,args)
        events.append(dict(kind=kind,args=args,state=current))
    if key=="archive" and e["id"]=="origin":
        expected = [{k:r[k] for k in ("kind","args","state")} for r in source["events"]]
        check(_same(initial,source["initial"]) and _same(events,expected)
              and _same(current,source["closing"]),"POOL_ARCHIVE")
    if entrant is not None:
        check(events and events[-1]["kind"]=="ENTRY","POOL_ENTRY_MISSING")
        state = pool.recapture(state,index,current,rules)
    receipt = dict(index=index,initial=initial,events=events,entrant=entrant,closing=current)
    return state,receipt


def _totals(s,lots,initial):
    groups = s["groups"].values()
    totals = dict(initial=initial,held=sum(g["held"] for g in groups),
                  guards=sum(u["toe"]-s["line"][k] for k,u in s["units"].items()),
                  reissued=sum(q["closing"]["recaptured"] for q in lots))
    for name in ("lost","active","waiting","training"):
        totals[name] = sum(q["closing"][name] for q in lots)
    check(all(g["phase"] in ("SECURE","EMPTY") for g in groups),"POOL_PHASE")
    check(initial==sum(totals[k] for k in ("held","lost","active","waiting","training"))
          and totals["reissued"]==sum(g["initial"] for g in groups)-initial,
          "POOL_BALANCE")
    return totals


def _read(p,episodes,row):
    key = row["id"]
    state,header,source = _initial(p,episodes,key)
    initial = sum(g["initial"] for g in state["groups"].values())
    tip = digest(header)
    rules,seen,lots = p.dp.movement,set(),[]
    check(type(row["commands"]) is list,"POOL_COMMANDS")
    for i,e in enumerate(row["commands"]):
        cmd,action,args = e["id"],e["action"],e["args"]
        check(type(cmd) is str and re.fullmatch("[a-zA-Z0-9_-]{1,40}",cmd)
              and cmd not in seen,"POOL_ID")
        seen.add(cmd)
        actor = state["captor"]
        state = pool.step(state,actor,action,args,rules)
        if len(state["escapes"])!=len(lots):
            check(len(state["escapes"])==len(lots)+1,"POOL_LOT_COUNT")
            state,extra = _lot(key,state,lots,source,rules)
            lots.append(extra)
        command = dict(id=cmd,version=i,actor=actor,action=action,args=args,prev=tip,
                       state=digest([state,lots]))
        tip = digest(command)
        check(_same(e,command|dict(hash=tip)),"POOL_COMMAND")
    result = header|dict(commands=row["commands"],state=state,lots=lots,
                         totals=_totals(state,lots,initial))
    receipt = digest(result)
    check(_same(row,result|dict(hash=receipt)),"POOL_JOURNAL")
    return receipt


def verify(p,episodes,row):
    """Verify one JSON custody log against already audited combat episodes."""
    try:
        return _read(p,episodes,row)
    except (AttributeError,IndexError,KeyError,TypeError,ArithmeticError,RecursionError) as exc:
        raise ValueError("POOL_SCHEMA") from exc
