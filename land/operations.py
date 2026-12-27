"""BC. One authority over an authenticated DEV land operations stage.

Every graph choice is retained in via for comparison with P2-A. Automatic
paths with no participating pieces require a predeclared empty scope.
"""
from copy import deepcopy
from fractions import Fraction

from . import accounts, atlas, battle_link, initial, maneuver, orders, victory, weather
from .kernel import SIDES, canonical, digest, integer, require, token

name = "BC/linked-os-v1"
EMPTY = frozenset(("SEA_PLAN","REORGANIZE","WORKS","TRAINING","CONVOY","FLEET",
                   "TRUCK_TRANSPORT","RAIL","TOW","REPAIR","PATROL","AIR","SCHEDULE"))
_LEDGER = ("bonus_limit","collapse","idle_gain","vacate_gain","static_cpa")
_UNIT = {"toe","defense","close","ready","cpa","cohesion","transport","training","morale"}


def _spec(c, positions, enabled=()):
    require(type(c) is dict and c.keys() == {"counters","terrain","cycles","reserve_dp","reach",
            "weather","combat","transport","outcome","idle","ratings"}
            and enabled in ((),("PATROL",),("RAIL",)) and c["idle"] == sorted(EMPTY.difference(enabled))
            and integer(c["reach"],1) and c["reach"] <= 12 and integer(c["cycles"],1)
            and c["cycles"] <= 16 and integer(c["reserve_dp"],1), "UNRESOLVED_BC_SCOPE")
    require(type(c["counters"]) is dict and c["counters"].keys() == positions.keys()
            and type(c["combat"]) is dict and c["combat"].keys() == {"certified","tables","rates"}
            and type(c["combat"]["certified"]) is bool, "BC_COUNTERS")
    require(type(c["ratings"]) is dict and c["ratings"] and all(
        k in {str(i) for i in range(1,112)} and type(v) is dict and set(v) == set(SIDES)
        and all(type(n) is int for n in v.values()) for k,v in c["ratings"].items()), "BC_RATING")
    units,stats = {},{}
    for k,p in positions.items():
        u = c["counters"][k]
        require(type(u) is dict and u.keys() == _UNIT and integer(u["toe"],1)
                and integer(u["defense"]) and integer(u["close"],1)
                and type(u["morale"]) is int and u["training"] is False
                and (u["transport"] is not None) == p["motor"], "BC_UNIT")
        if u["ready"] is not None:
            victory._line(u["ready"],4)
        stats[k] = {v:u[v] for v in ("toe","defense","close","ready","morale")} | {"maximum":u["toe"]}
        units[k] = dict(side=p["side"],parent=p["parent"] or None,spent="0",size=p["stack"],
                        cpa=u["cpa"],transport=u["transport"],training=u["training"],cohesion=u["cohesion"])
    return units,stats


def _turn(c, units, gt, os, holder):
    rules = {k:c["terrain"][k] for k in _LEDGER}
    require(str(gt) in c["ratings"], "UNRESOLVED_BC_RATING")
    t = orders.opening(units,rules,{},cycles=c["cycles"],preset="",
                       ratings=c["ratings"][str(gt)],reserve_dp=c["reserve_dp"],gt=gt)
    t.update(os=os)
    if holder:
        t.update(winner=holder,phase="FIRST")
    orders.validate(t)
    return t


def _picture(s):
    return {k:dict(site=p["at"],side=p["side"],kind="combat" if p["combat"] else "support",
                   toe=s["stats"][k]["toe"],ready=s["stats"][k]["ready"])
            for k,p in s["positions"].items()}


def probe(s, *, end=False, reset=False):
    outcome = s["config"]["spec"]["outcome"]
    if outcome is None:
        return
    c = outcome["config"]
    live = _picture(s)
    seen = victory.occupies(c,live)
    s["held"] = seen and (reset or s["held"])
    result = victory.check(c,live,s["date"],held=s["held"],turn_end=end,ledger=outcome["ledger"])
    if result:
        require(s["terminal"] is None, "BC_DUPLICATE_RESULT")
        s.update(status="TERMINAL",terminal=result)


def _weather(s):
    c = s["config"]["spec"]["weather"]
    gt = s["date"][0]
    choice = c.get("dev_rows",{}).get(str(gt))
    if choice is not None:
        require(choice in c["rules"]["weather"] and any(
            lo <= gt <= hi for src in (c["rules"]["seasons"],c["calendar"])
            for lo,hi in src.get(choice,[])), "UNRESOLVED_BC_SEASON")
    return weather.opening(date=s["date"],initiative=s["turn"]["winner"],
                           rules=c["rules"],calendar=c["calendar"] if choice is None else None,
                           dev_season=choice,sites=deepcopy(s["sites"]))


def _calendar(atmosphere):
    rules = atmosphere["rules"]
    for source in (rules["seasons"],atmosphere["calendar"]):
        require(type(source) is dict and source, "UNRESOLVED_BC_CALENDAR")
        for label,spans in source.items():
            require(token(label) and type(spans) is list and all(
                type(span) is list and len(span) == 2 and all(integer(n,1) for n in span)
                and span[0] <= span[1] <= 111 for span in spans), "UNRESOLVED_BC_SPAN")
    for gt,label in atmosphere.get("dev_rows",{}).items():
        require(label in rules["weather"] and any(start <= int(gt) <= end
                for src in (rules["seasons"],atmosphere["calendar"])
                for start,end in src.get(label,[])), "UNRESOLVED_BC_SEASON")


def _create(c, hand, *, profile, date, holder, via, enabled=()):
    spec = c["spec"]
    board,limits = hand["board"],hand["limits"]
    require(profile in ("DEV-CAMPAIGN","DEV-SHORT") and
            canonical(board) == canonical(c["setup"]["config"]["board"]), "BC_SETUP")
    units,stats = _spec(spec,hand["units"],enabled)
    battle_link.validate_tables(spec["combat"])
    r,atmosphere = spec["terrain"],spec["weather"]
    require(type(r) is dict and all(integer(r.get(k)) for k in
            ("zoc_stack","zoc_strength","route_stack","company_max","break_contact","disengage"))
            and limits == {"route":r["route_stack"],"companies":r["company_max"]}
            and all(r["terrain"][v["land"]][3] == v["limit"] for v in board["cells"].values()),
            "BC_STACK_LIMIT")
    require(type(atmosphere) is dict and atmosphere.keys() - {"dev_rows"} == {"rules","calendar","sites"}
            and type(atmosphere.get("dev_rows",{})) is dict and all(
                k in spec["ratings"] and type(v) is str
                for k,v in atmosphere.get("dev_rows",{}).items())
            and type(atmosphere["sites"]) is dict and atmosphere["sites"].keys() == board["cells"].keys(),
            "BC_CLIMATE")
    _calendar(atmosphere)
    for key,cell in board["cells"].items():
        site = atmosphere["sites"][key]
        require((cell["sheet"] not in tuple("ABCDE") or cell["sheet"] == site["section"])
                and (cell["land"] == "delta") == (site["kind"] == "delta")
                and site["kind"] in ("land","delta","coast"), "BC_CLIMATE_SITE")
    positions = deepcopy(hand["units"])
    parked,vehicles = maneuver.vehicles(positions,spec["transport"])
    for k,v in vehicles.items():
        v["range"] = str(stats[k]["ready"][3]) if stats[k]["ready"] is not None else "0"
    t = _turn(spec,units,*date,holder)
    s = dict(config=c,seal=digest(c),link=hand["link"],profile=profile,positions=positions,
             stats=deepcopy(stats),turn=t,parked=parked,vehicles=vehicles,broken={k:{} for k in vehicles},
             date=date.copy(),node="III.A" if holder else "I",via=via,weather={},sites=deepcopy(atmosphere["sites"]),
             conditions=None,moved=[],fought=[],engaged=[],pairs=[],participated=[],responsible=[],journeys={},
             battle=None,losses=dict.fromkeys(units,0),pending=[],status="RUNNING",reason="",terminal=None,held=False)
    if holder:
        _weather(s)
    outcome = spec["outcome"]
    if outcome is not None:
        require(profile == "DEV-CAMPAIGN" and type(outcome) is dict and
                set(outcome) == {"config","ledger"} and set(board["cells"]) <=
                set(outcome["config"]["network"]["sites"]), "BC_VICTORY")
        probe(s,reset=True)
    validate(s)
    return s


def opening(*, setup, seed, receipt, spec, enabled=()):
    c = deepcopy(dict(setup=setup,seed=seed,receipt=receipt,spec=spec))
    try:
        hand = initial.handoff(setup,seed,receipt)
        return _create(c,hand,profile=hand["profile"],date=hand["clock"],holder=hand["initiative"],
                       via=["PRESET_"+hand["initiative"],"NEXT","ACK","ACK","NEXT"],enabled=enabled)
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError("BC_INPUT") from exc


def validate_initial(s):
    require(canonical(s) == canonical(opening(**s["config"])), "BC_REPLAY_ONLY")


def validate(s,*,extra_nodes=()):
    c,t = s["config"],s["turn"]
    spec,setup = c["spec"],c["setup"]["config"]
    require(digest(c) == s["seal"] and s["link"] == c["receipt"]["tip"] and
            s["status"] in ("RUNNING","BLOCKED","TERMINAL","OS_COMPLETE","SHORT_COMPLETE","LIMIT")
            and (s["status"] == "TERMINAL") == (s["terminal"] is not None)
            and (s["status"] == "BLOCKED") == bool(s["reason"]), "BC_AUTHORITY")
    orders.validate(t)
    units = s["positions"]
    require(t["offers"] == {} and t["rules"] == {k:spec["terrain"][k] for k in _LEDGER}
            and t["ratings"] == spec["ratings"][str(t["gt"])] and t["cycles"] == spec["cycles"]
            and t["reserve_dp"] == spec["reserve_dp"] and
            units.keys() == s["stats"].keys() == s["losses"].keys() ==
            t["units"].keys() == setup["pieces"].keys(), "BC_INVENTORY")
    l = setup["limits"]
    atlas.placement(setup["board"],units,l["route"],l["companies"])
    if "watch" in s:
        require("detention" in s and "post_pin" in s and "field_history" in s
                and type(s["watch"]) is dict and s["watch"].keys() <= units.keys(),
                "BC_WATCH_CONTEXT")
    for k,p in units.items():
        stats,posted = s["stats"][k],t["units"][k]
        source = setup["pieces"][k]
        require(p["physical"] == source["physical"] and p["side"] == posted["side"]
                and p["side"] == setup["catalog"][k]["side"] and posted["parent"] == (p["parent"] or None)
                and posted["size"] == source["stack"] == p["stack"]
                and integer(stats["toe"],1) and integer(s["losses"][k])
                and stats["toe"] + s["losses"][k] + int(k in s.get("watch",{}))
                == stats["maximum"] == spec["counters"][k]["toe"],
                "BC_BALANCE")
    require(s["vehicles"].keys() == spec["transport"]["lots"].keys() == s["broken"].keys()
            and set(s["parked"]) == set(spec["transport"]["park"]), "BC_MATERIAL")
    for k,lot in s["vehicles"].items():
        original = spec["transport"]["lots"][k]
        require(integer(lot["stock"]["ready"]) and all(integer(n,1) for n in s["broken"][k].values())
                and lot["stock"]["ready"] + sum(s["broken"][k].values()) == original["stock"]["ready"]
                and units[k]["trucks"] == {lot["stock"]["model"]:lot["stock"]["ready"]}
                and 0 <= Fraction(lot["allowance"]) <= Fraction(original["allowance"]), "BC_VEHICLES")
    for group in ("moved","fought","engaged","responsible","pending"):
        keys = s[group]
        require(type(keys) is list and len(keys) == len(set(keys)) and set(keys) <= units.keys(), "BC_FLAGS")
    require(sorted({k for pair in s["pairs"] for k in pair}) == s["engaged"] and
            len({frozenset(pair) for pair in s["pairs"]}) == len(s["pairs"]), "BC_PAIR")
    for a,d in s["pairs"]:
        require(units[a]["side"] != units[d]["side"] and any(
            edge[:2] == [units[a]["at"],units[d]["at"]] for edge in setup["board"]["edges"]),
            "BC_ENGAGED")
    if s["status"] == "RUNNING":
        require(s["date"] == [t["gt"],t["os"]] and s["node"] in
                {"I","III.A","III.B","III.F","III.G.1","REACT","III.G.3.f","III.G.4","REPEAT","HANDOFF",
                 *extra_nodes},
                "BC_CLOCK")


def observe(s, actor):
    result = s["terminal"]
    public = None if not result else {k:result[k] for k in ("reason","winner","level","at")}
    positions = {k:p for k,p in s["positions"].items() if p["side"] == actor}
    return orders.observe(s["turn"],actor) | dict(date=s["date"],node=s["node"],status=s["status"],
            positions=positions,strength={k:s["stats"][k]["toe"] for k in positions},
            vehicles={k:s["vehicles"][k] for k in positions if k in s["vehicles"]},
            weather=s["weather"],terminal=public,profile=s["profile"])

def choices(s, actor):
    if s["status"] != "RUNNING":
        return
    t,node = s["turn"],s["node"]
    if node in ("I","III.A","III.F"):
        yield from orders.choices(t,actor)
    elif node == "III.B" and actor == t["winner"]:
        yield "DETERMINE",[]
    elif node == "REACT" and actor != t["active"]:
        yield "PASS",[]
        yield from maneuver.choices(s,actor,reaction=True)
    elif actor == t["active"]:
        if node == "III.G.1":
            yield from maneuver.choices(s,actor,reaction=False)
            if not maneuver.fronts(s):
                yield from _attacks(s,actor)
            yield "FINISH_MOVES",[]
        elif node == "III.G.3.f":
            yield "ASSAULT",s["pending"]
        elif node == "III.G.4":
            for op,args in orders.choices(t,actor):
                if op == "RELEASE":
                    yield op,args
            yield "LOCK",[]
        elif node == "REPEAT":
            if t["phase"] == "G4":
                yield "AGAIN",[]
            yield "END",[]
        elif node == "HANDOFF":
            yield "HANDOFF",[]


def _go(s,node,*actions):
    s["node"] = node
    s["via"].extend(actions)


def _after(s,assault):
    t = s["turn"]
    _go(s,"III.G.4","ASSAULT" if assault else "NONE")
    if t["cycle"] < t["cycles"] and assault:
        orders.apply(t,t["active"],"NEXT",[],None)
    else:
        _go(s,"REPEAT","ACK")


def _duel(s,a,d):
    t = s["turn"]
    setup,spec = s["config"]["setup"]["config"],s["config"]["spec"]
    pos = s["positions"]
    x,y = pos[a]["at"],pos[d]["at"]
    cells,paths = atlas._checked(setup["board"])
    require(spec["combat"]["certified"] and (x,y) in paths and paths[x,y][0] == ""
            and all(cells[k]["land"] == "clear" for k in (x,y))
            and not set((a,d)).intersection(t["reserve"].keys())
            and all(t["units"][k]["cohesion"] > t["rules"]["collapse"] for k in (a,d)),
            "UNRESOLVED_BC_DUEL")
    require(all(s["stats"][k]["ready"] and s["stats"][k]["ready"][2] for k in (a,d)),
            "UNRESOLVED_BC_AMMO")
    battle_link.duel(a,d,pos,s["stats"],spec["combat"]["tables"])


def _attacks(s,actor):
    positions = s["positions"]
    links = {tuple(r[:2]) for r in s["config"]["setup"]["config"]["board"]["edges"]}
    for a,u in sorted(positions.items()):
        if u["side"] != actor:
            continue
        for d,v in sorted(positions.items()):
            if v["side"] == actor or (u["at"],v["at"]) not in links:
                continue
            try:
                _duel(s,a,d)
            except ValueError as exc:
                if not str(exc).startswith("UNRESOLVED_"):
                    raise
                continue
            yield "ATTACK",[a,d]


def _opponents(s,declared):
    edges = maneuver.fronts(s)
    if declared:
        require(not edges,"BC_PRIORITY")
        edges.append(declared)
    if not edges:
        _after(s,False)
        return
    require(len(edges) == 1,"UNRESOLVED_BC_MULTIPLE_CONTACTS")
    a,d = edges[0]
    _duel(s,a,d)
    s["pending"] = [a,d]


def _fight(s, a, d, roll):
    cfg = s["config"]["spec"]["combat"]
    b = battle_link.duel(a,d,s["positions"],s["stats"],cfg["tables"])
    result = battle_link.resolve(b,roll)
    _post_duel(s,a,d,result)
    _after(s,True)
    probe(s)


def _post_duel(s,a,d,result):
    cfg = s["config"]["spec"]["combat"]
    t = s["turn"]
    report = result["report"]
    s["battle"] = report
    require(not result["reason"],result["reason"])
    charges = battle_link.charges(report,cfg["rates"])
    # This link cannot feed back a defensive overrun penalty into the differential.
    if charges[d] != cfg["rates"]["defend"]:
        require(Fraction(t["units"][d]["spent"]) + cfg["rates"]["defend"] <=
                accounts.summary(t["units"],d,t["rules"])["cpa"],"UNRESOLVED_BC_DEFENSE_LOOP")
    posted = t["units"]
    for key in (a,d):
        posted = accounts.charge(posted,key,t["rules"],"ATTACK" if key == a else "DEFEND",
                                 str(charges[key]),penalty=report["penalty"][key])
        require(posted[key]["cohesion"] > t["rules"]["collapse"],"UNRESOLVED_BC_COLLAPSE")
    t["units"] = posted
    for k,n in result["losses"].items():
        s["stats"][k]["toe"] -= n
        s["stats"][k]["ready"][2] -= 1
        s["losses"][k] += n
    maneuver.release(s,a)
    maneuver.release(s,d)
    if result["engaged"]:
        s["pairs"].append([a,d])
        s["engaged"] = sorted(s["engaged"]+[a,d])
    s["fought"] = sorted(set(s["fought"]) | {a,d})
    s["participated"] = sorted(set(s["participated"]) | {t["active"]})
    s["pending"] = []


def _handoff(s,actor):
    t = s["turn"]
    trailing = t["portion"] == 1
    os = t["os"]
    orders.apply(t,actor,"END",[],None)
    s.update(moved=[],fought=[],responsible=[])
    if trailing:
        _go(s,["IV","V","VI"][os-1],["OS2","OS3","END_OS"][os-1])
        s["status"] = "OS_COMPLETE"
    else:
        _go(s,"III.F","SWAP")


def _apply(s,actor,op,args,roll):
    t = s["turn"]
    s["via"] = []
    if op == "INITIATIVE":
        orders.apply(t,actor,op,args,roll)
        _go(s,"III.A",*(["TIE"]*(len(t["scores"])-1)),t["winner"],"NEXT","ACK","ACK","NEXT")
    elif op == "FIRST":
        orders.apply(t,actor,op,args,roll)
        _go(s,"III.B","FIRST" if actor == args[0] else "SECOND")
    elif op == "DETERMINE":
        w = _weather(s)
        weather.apply(w,actor,op,args,roll)
        weather.validate(w)
        s["conditions"] = weather.observe(w,actor)
        for k,site in w["sites"].items():
            s["weather"][k] = site["weather"]
            s["sites"][k] = {v:n for v,n in site.items() if v not in
                             ("flight","construction","demand","weather")}
        _go(s,"III.F","ACK","ONE","ACK","TWO","NEXT","NEXT","ACK","THREE",
            "NEXT","NEXT","ACK","ADVANCE","NEXT","NEXT","ACK","ACK")
    elif op in ("START","HOLD","RELEASE"):
        orders.apply(t,actor,op,args,roll)
        if op == "START":
            _go(s,"III.G.1","ACK","NEXT")
    elif op == "MARCH":
        if maneuver.march(s,*args,reaction=False):
            _go(s,"REACT","CONTACT")
        probe(s)
    elif op in ("PASS","REACT"):
        if op == "REACT":
            maneuver.march(s,*args,reaction=True)
        s["responsible"] = []
        _go(s,"III.G.1",op)
        probe(s)
    elif op in ("FINISH_MOVES","ATTACK"):
        _go(s,"III.G.2","DONE")
        maneuver.stop(s,roll)
        _go(s,"III.G.3.f","ACK","NEXT","ACK","ACK","NEXT","PASS","ACK","NONE")
        _opponents(s,args)
    elif op == "ASSAULT":
        _fight(s,*args,roll)
    elif op == "LOCK":
        _go(s,"REPEAT","ACK")
    elif op == "AGAIN":
        orders.apply(t,actor,"CONTINUE",[],roll)
        s["moved"] = []
        _go(s,"III.G.1","AGAIN","NEXT")
    elif op == "END":
        patrol_entry(s,actor)
        _go(s,"HANDOFF","SKIP" if actor in s["participated"] else "PASS")
    elif op == "HANDOFF":
        _handoff(s,actor)
    else:
        raise ValueError("BC_UNKNOWN")


def patrol_entry(s,actor):
    _go(s,"III.L","END","ACK",*(["ACK"] if actor == "CW" else []),"NEXT","ACK","ACK")


def apply(s,actor,op,args,roll):
    try:
        _apply(s,actor,op,args,roll)
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED_"):
            raise
        s.update(status="BLOCKED",reason=str(exc))
