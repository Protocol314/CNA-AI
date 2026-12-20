"""BF. Rebuild the archived, independent battalion cohort from both placements."""
from collections import Counter
from copy import deepcopy

from .replay_audit import _digest, audit
from .replay_outcome import probe, stamp

SIDES = ("AX","CW")
DOMAINS = ("BC/linked-os-v1","BD/campaign-v1","BE/short-v1")


def need(ok, code):
    if not ok:
        raise ValueError("BF_REBUILD_"+code)


def _plan(setup, short, seed, receipt):
    c = setup["config"]
    placed = {}
    roster = {}
    locations = {row["id"]:row["sites"] for row in c["entries"]}
    need(c["approved"] is True and len(c["entries"]) == len(locations) and
         set(locations) == c["pieces"].keys() == c["catalog"].keys() and
         all(set(row) == {"id","sites"} for row in c["entries"]),"ROSTER")
    board = c["board"]
    need(board["seal"] == _digest({k:v for k,v in board.items() if k != "seal"}),"BOARD")
    physical = set()
    for key,item in c["catalog"].items():
        unit = c["pieces"][key]
        need(item["assigned"] is None and item["level"] == "battalion" and item["side"] in SIDES
             and not unit["motor"] and unit["combat"] and unit["kind"] == "line"
             and unit["stack"] == 1 and not unit["on_route"] and unit["physical"] not in physical,
             "PIECE")
        physical.add(unit["physical"])
        roster[key] = dict(item,sites=sorted(locations[key]),parent="",attached=None,over=False)
    start = dict(config=c,seal=_digest(c),roster=roster,phase="SETUP",placed={},picks={},reason="")
    need(_digest(start) == _digest(setup),"SETUP")
    package = dict(domain="AZ/short-setup-v1" if short else "BA/group-five-v1",
                   start=setup,seed=seed,record=receipt,profile="DEV-LAND")
    result = audit(package,expected=_digest(package))
    need(result["commands"] == 2 and result["draws"] == 0,"HANDOVER")
    for e in receipt["events"]:
        side = e["actor"]
        need(e["action"] == "PLACE" and len(e["args"]) == 1 and side not in start["picks"],"PLAN")
        pick, = e["args"]
        plan = c["plans"][side][pick]
        start["picks"][side] = pick
        members = {k for k,u in roster.items() if u["side"] == side}
        need(members and plan["at"].keys() == members and plan["loads"].keys() <= members,"OWNERS")
        cargo = Counter()
        for key in members:
            at = plan["at"][key]
            need(at in locations[key] and at in board["cells"],"SITE")
            trucks = plan["loads"].get(key,{})
            need(all(type(n) is int and n > 0 for n in trucks.values()),"STOCK")
            cargo.update({(at,m):n for m,n in trucks.items()})
            placed[key] = c["pieces"][key] | dict(side=side,size="battalion",at=at,
                          assigned=None,parent="",over=False,trucks=trucks)
        need(dict(cargo) == {(at,m):n for at,lots in c["trucks"][side].items()
                             for m,n in lots.items()},"CONSERVATION")
        if len(start["picks"]) == 2:
            start.update(phase="READY",placed=placed)
        need(e["after"] == _digest(start),"PLACEMENT")
    capacity(board,placed)
    return placed


def capacity(board, positions):
    occupied = {}
    total = Counter()
    for p in positions.values():
        k = p["at"]
        total[k] += p["stack"]
        need(occupied.setdefault(k,p["side"]) == p["side"] and
             total[k] <= board["cells"][k]["limit"],"CAPACITY")


def short_window(w):
    start,stop,limit = w["start"],w["stop"],w["through"]
    options,chart,choice = w["ends"],w["calendar"],w["select"]
    need(all(stamp(d) for d in (start,stop,limit)) and start <= limit <= stop
         and type(chart) is list and len(chart) == 2 and all(stamp(d) for d in chart)
         and chart[0] == start <= chart[1] and type(options) is list and options and
         all(stamp(d) and d >= start for d in options) and len({tuple(d) for d in options}) == len(options)
         and not (start == [1,1] and stop == [111,3]),"DATES")
    conflict = options != chart[1:]
    need(w["conflict"] is conflict and type(w["length"]) is int and
         w["length"] == 3*(stop[0]-start[0])+1+stop[1]-start[1] and
         ((conflict and choice == "CALENDAR" and stop == chart[1]) or
          (options == [stop] and choice == ("TEXT" if conflict else ""))),"BRANCH")
    need(w["holder"] in ("AX","CW","AX?","CW?") and type(w["roll"]) is bool and
         (start == limit if "?" in w["holder"] else not w["roll"]) and
         w["later"] in ("NORMAL","ROLL"),"PRIORITY")


def short_holder(w,date,last):
    if date <= w["through"]:
        return "" if w["roll"] else w["holder"].rstrip("?")
    return last if w["later"] == "NORMAL" and date[1] != 1 else ""


def turn(spec, accounts, date, holder):
    names = ("idle_gain","vacate_gain","collapse","static_cpa","bonus_limit")
    return dict(active="",first="",winner=holder,gt=date[0],os=date[1],cycle=1,cycles=spec["cycles"],
                reserve_dp=spec["reserve_dp"],portion=0,phase="FIRST" if holder else "INITIATIVE",
                units=accounts,attacks={},reserve={},offers={},used=[],released=[],scores=[],
                ratings=spec["ratings"][str(date[0])],rules={k:spec["terrain"][k] for k in names})


def terminal(s):
    if s["terminal"]:
        need(s["terminal_event"] is None,"DUPLICATE")
        s["terminal_event"] = dict(version=s["actions"],at=list(s["date"]),node=s["node"],
                                   history=s["history"],result=_digest(s["terminal"]))


def build(domain, origin):
    need(domain in DOMAINS,"DOMAIN")
    short = domain == DOMAINS[2]
    c = origin["config"]
    spec,setup = c["spec"],c["setup"]
    w = setup["config"]["window"]
    pos = _plan(setup,short,c["seed"],c["receipt"])
    date = list(w["start"])
    need(w["strict"] is False and w["ranked"] is False and set(spec["counters"]) == pos.keys(),
         "PROFILE")
    if short:
        short_window(w)
        need(w["profile"] == "DEV-SHORT" and w["mode"] == "COMBINED" and c["assessment"] is None
             and spec["outcome"] is None
             and w["seal"] == _digest({k:v for k,v in w.items() if k != "seal"}),"WINDOW")
        holder = short_holder(w,date,"")
    else:
        need(w["profile"] == "DEV-CAMPAIGN" and w["abstract"] is False
             and stamp(w["start"]) and stamp(w["end"]) and date == [1,1]
             and w["end"] == [111,3] and w["initiative"] in SIDES
             and spec["outcome"] is not None,"CAMPAIGN")
        holder = w["initiative"]
    parked,stats,units = {},{},{}
    for uid,p in pos.items():
        if p["trucks"]:
            parked[uid] = dict(at=p["at"],trucks=p["trucks"])
            p["trucks"] = {}
        line = spec["counters"][uid]
        need(line["transport"] is None and line["training"] is False and line["toe"] > 0
             and line["cpa"] > 0,"FOOT")
        stats[uid] = {k:deepcopy(line[k]) for k in ("toe","close","defense","morale","ready")}
        stats[uid]["maximum"] = line["toe"]
        units[uid] = dict(side=p["side"],parent=None,size=p["stack"],cohesion=line["cohesion"],
                          spent="0",cpa=line["cpa"],training=False,transport=None)
    need(not spec["transport"]["lots"] and sorted(parked) == sorted(spec["transport"]["park"]),"PARK")
    s = dict(date=date,config=c,seal=_digest(c),link=c["receipt"]["tip"],profile=w["profile"],
             turn=turn(spec,units,date,holder),positions=pos,stats=stats,parked=parked,
             sites=deepcopy(spec["weather"]["sites"]),weather={},conditions=None,vehicles={},
             broken={},losses=dict.fromkeys(pos,0),journeys={},engaged=[],pairs=[],moved=[],
             pending=[],fought=[],responsible=[],participated=[],battle=None,held=False,terminal=None,
             node="III.A" if holder else "I",reason="",status="RUNNING",
             via=[] if short else ["PRESET_"+holder,"NEXT","ACK","ACK","NEXT"])
    probe(s,fresh=True)
    if domain != DOMAINS[0]:
        s.update(actions=0,completed=0,turns=0,portions=0,last=None,terminal_event=None,
                 history=_digest([s["profile"],s["seal"],s["link"]]))
        terminal(s)
    if short:
        s["assessment"] = None
    need(_digest(s) == _digest(origin),"ORIGIN")
    return s
