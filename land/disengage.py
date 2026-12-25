"""BU. Give the other side an explicit §13 window before each allocation."""
from copy import deepcopy
from fractions import Fraction

from . import accounts, atlas, column, fallback, maneuver, operations as ops, orders
from .kernel import canonical, digest, integer, require

name = "BU/pre-assault-v1"
_WINDOW = "III.G.3.c"


def opening(*,config,sinks,cap,reach,radius):
    require(integer(cap,1) and integer(reach,1) and reach <= 3 and integer(radius,1),"BU_LIMITS")
    s = fallback.opening(config=config,sinks=sinks)
    rules = dict(cap=cap,reach=reach,radius=radius)
    r = config["spec"]["terrain"]
    require(("nonmotor_max" in r) == ("voluntary_factor" in r),"BU_MOVEMENT")
    if "nonmotor_max" in r:
        require(integer(r["nonmotor_max"]) and accounts._cost(r["voluntary_factor"]) >= 1,
                "BU_MOVEMENT")
    s.update(retreat_rules=rules,retreat_pin=digest([s["directions"],rules]),
             own_move=dict.fromkeys(s["positions"],"0"),contact=[],response_vacated=[],
             retiring=None,retirements=[],repeat_eligible=[])
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(config=s["config"],sinks=s["sinks"],
                                            **s["retreat_rules"])),"BU_REPLAY_ONLY")


def validate(s,*,extra_nodes=()):
    fallback.validate(s,extra_nodes=(_WINDOW,*extra_nodes))
    require(s["retreat_pin"] == digest([s["directions"],s["retreat_rules"]]) and
            (s["node"] == _WINDOW) == (s["retiring"] is not None),"BU_WINDOW")
    w = s["retiring"]
    require(s["own_move"].keys() == s["positions"].keys() and
            all(accounts._cost(v) <= accounts._cost(s["turn"]["units"][k]["spent"])
                for k,v in s["own_move"].items()),"BU_SPENT")
    links = {tuple(e[:2]) for e in s["config"]["setup"]["config"]["board"]["edges"]}
    for a,d in s["contact"]:
        u,v = s["positions"][a],s["positions"][d]
        require(u["side"] != v["side"] and (u["at"],v["at"]) in links and
                not {a,d}.intersection(s["engaged"]),"BU_CONTACT")
    if w is not None:
        require(not s["pending"] and not s["withdrawal"] and not s["journeys"] and
                len(set(w["moved"])) == len(w["moved"]) and all(
                s["positions"][k]["side"] != s["turn"]["active"] for k in w["moved"]),
                "BU_PARTIES")


def observe(s,actor):
    return fallback.observe(s,actor)


def _start(s,declared,roll):
    s["via"] = []
    ops._go(s,"III.G.2","DONE")
    s["vacated"],s["response_vacated"] = s["response_vacated"],[]
    maneuver.stop(s,roll)
    edges = {tuple(x[:2]) for x in s["config"]["setup"]["config"]["board"]["edges"]}
    adjacent = []
    units = s["positions"]
    cells = s["config"]["setup"]["config"]["board"]["cells"]
    t = s["turn"]
    eligible = []
    for k,u in sorted(units.items()):
        if u["side"] == t["active"] and (t["cycle"] == 1 or k in s["repeat_eligible"]
                                          or k in t["released"]):
            here = cells[u["at"]]
            if any(v["side"] != u["side"] and v["combat"] and
                   cells[v["at"]]["sheet"] == here["sheet"] and
                   fallback.distance(here,cells[v["at"]]) <= s["retreat_rules"]["radius"]
                   for v in units.values()):
                eligible.append(k)
        if u["side"] != s["turn"]["active"] and any(
                v["side"] != u["side"] and v["combat"] and (u["at"],v["at"]) in edges
                for v in units.values()):
            adjacent.append(k)
    ops._go(s,_WINDOW,"ACK","NEXT","ACK","ACK","NEXT")
    s["repeat_eligible"] = eligible
    s["retiring"] = dict(adjacent=adjacent,moved=[],intent=declared)


def _allowed(s,actor,k):
    u = s["positions"][k]
    t = s["turn"]
    return (u["side"] == actor and u["combat"] and u["kind"] == "line"
            and u["size"] == "battalion" and not u["motor"] and not u["on_route"]
            and not u["assigned"] and maneuver._single(s,k) and k not in t["reserve"]
            and not t["units"][k]["training"] and k not in s["retiring"]["moved"]
            and t["units"][k]["cohesion"] > t["rules"]["collapse"])


def _step(s,k,dest,first):
    """Clear, unloaded, foot movement. Every admitted endpoint may be a stop."""
    setup,spec = maneuver._parts(s)
    t,p = s["turn"],s["positions"][k]
    at,side = p["at"],p["side"]
    board,r = setup["board"],spec["terrain"]
    cells,links = atlas._checked(board)
    require(links.get((at,dest)) == ("","") and cells[at]["land"] == cells[dest]["land"] == "clear"
            and s["weather"][dest] == "normal","UNRESOLVED_BU_ROUTE")
    grid = maneuver._grid(s)
    old = column.zones(grid,side,at,exclude=(k,))
    new = column.zones(grid,side,dest,exclude=(k,))
    require(not (old and new),"ILLEGAL_BU_CONTROL")
    cp,bp = atlas.quote(board,r,side,p["kind"],False,at,dest)
    require(not bp and cp > 0,"UNRESOLVED_BU_TARIFF")
    if first:
        if k in s["engaged"]:
            cp += r["disengage"]
        elif old or any(k in pair for pair in s["contact"]):
            cp += r["break_contact"]
    limits = setup["limits"]
    p["at"] = dest
    atlas.placement(board,s["positions"],limits["route"],limits["companies"])
    for key,other in s["positions"].items():
        if other["side"] != side and (dest,other["at"]) in links:
            require(t["units"][key]["cohesion"] > t["rules"]["collapse"],
                    "UNRESOLVED_BU_SURRENDER")
    t["units"] = accounts.charge(t["units"],k,t["rules"],"MOVE",str(cp))
    require(t["units"][k]["cohesion"] > t["rules"]["collapse"],"UNRESOLVED_BU_COLLAPSE")
    maneuver.release(s,k)
    if dest in s["vacated"]:
        s["vacated"].remove(dest)
    ops.probe(s)
    return cp,bool(new) or s["status"] != "RUNNING"


def _paths(s,k):
    adj = k in s["retiring"]["adjacent"]
    limits = s["retreat_rules"]
    edges = s["config"]["setup"]["config"]["board"]["edges"]
    start = s["positions"][k]["at"]
    work = [(s,[],Fraction())]
    for state,steps,spent in work:
        at = state["positions"][k]["at"]
        for a,b,*_ in edges:
            if a != at or b == start or b in steps:
                continue
            trial = deepcopy(state)
            try:
                cp,halt = _step(trial,k,b,not steps)
            except ValueError as exc:
                if not str(exc).startswith(("ILLEGAL_","UNRESOLVED_")):
                    raise
                continue
            if steps and not adj and spent+cp > limits["cap"]:
                continue
            path = steps+[b]
            yield path
            if not halt and len(path) < limits["reach"]:
                work.append((trial,path,spent+cp))


def choices(s,actor):
    if s["status"] != "RUNNING":
        return
    if s["node"] != _WINDOW:
        for op,args in fallback.choices(s,actor):
            if op != "AGAIN" or s["repeat_eligible"] or s["turn"]["released"]:
                yield op,args
    elif actor != s["turn"]["active"]:
        yield "STAY",[]
        for k in sorted(s["positions"]):
            if _allowed(s,actor,k):
                for path in _paths(s,k):
                    yield "RETIRE",[k,path]


def _retire(s,k,path):
    s["via"] = []
    origin = s["positions"][k]["at"]
    costs = []
    for i,dest in enumerate(path):
        price,halt = _step(s,k,dest,i == 0)
        require(not halt or i+1 == len(path),"BU_STOP")
        costs.append(str(price))
    if not any(u["at"] == origin for u in s["positions"].values()):
        s["vacated"].append(origin)
    s["retiring"]["moved"].append(k)
    t = s["turn"]
    s["retirements"].append(dict(unit=k,origin=origin,path=path,cp=costs,
                                active=t["active"],cycle=t["cycle"]))


def _recheck(s):
    w = s["retiring"]
    s["via"] = []
    ops._go(s,"III.G.3.d","RETREAT" if w["moved"] else "PASS")
    s["retiring"] = None
    mandatory = maneuver.fronts(s)
    if mandatory:
        targets = mandatory
    elif w["intent"] and w["intent"][1] not in w["moved"]:
        targets = [w["intent"]]
    else:
        targets = []
    require(not any(d in w["moved"] for _,d in targets),"UNRESOLVED_BU_ARRIVAL")
    return [list(pair) for pair in targets]


def _finish(s):
    targets = _recheck(s)
    require(len(targets) <= 1,"UNRESOLVED_BC_MULTIPLE_CONTACTS")
    ops._go(s,"III.G.3.f","ACK","NONE")
    if not targets:
        ops._after(s,False)
        t = s["turn"]
        if t["cycle"] < t["cycles"] and s["repeat_eligible"]:
            orders.apply(t,t["active"],"NEXT",[],None)
    else:
        a,d = targets[0]
        ops._duel(s,a,d)
        s["pending"] = [a,d]


def apply(s,actor,op,args,roll):
    if op not in ("ATTACK","FINISH_MOVES","RETIRE","STAY"):
        target = s["positions"][args[0]]["at"] if op == "REACT" else None
        pair = s["pending"]
        fallback.apply(s,actor,op,args,roll)
        if s["status"] == "BLOCKED":
            return
        if op == "HANDOFF" and s["status"] == "OS_COMPLETE":
            s["own_move"] = dict.fromkeys(s["positions"],"0")
        if op in ("MARCH","REACT"):
            visited = {h for h,_ in args[1]}
            s["response_vacated"] = [k for k in s["response_vacated"] if k not in visited]
            if target and not any(u["at"] == target for u in s["positions"].values()):
                s["response_vacated"].append(target)
        if (op in ("ASSAULT","FALL_BACK") and not s["withdrawal"]
                and not s["battle"]["result"]["engaged"]
                and (op != "FALL_BACK" or not args[0])):
            s["contact"].append(pair)
        return
    try:
        if op == "RETIRE":
            _retire(s,*args)
        elif op == "STAY":
            _finish(s)
        else:
            _start(s,args,roll)
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED_"):
            raise
        s.update(status="BLOCKED",reason=str(exc))
