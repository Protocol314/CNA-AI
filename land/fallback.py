"""BT. Linked clear-corridor withdrawal after a rolled assault.

The host, never a player, supplies eligible direction anchors at opening.
A retreat choice changes neither the nominal battle nor its dice. Unsupported
loss outcomes are retained as stopped trials without posting half a ledger.
"""
from copy import deepcopy

from . import accounts, atlas, battle_link, campaign, column, maneuver, operations, victory
from .kernel import SIDES, canonical, digest, integer, require, token

name = "BT/linked-retreat-v1"


def opening(*,config,sinks):
    s = operations.opening(**config)
    sites = config["setup"]["config"]["board"]["cells"]
    require(type(sinks) is dict and all(side in SIDES and type(v) is list and v
            and all(token(k) and k in sites for k in v) and len(set(v)) == len(v)
            for side,v in sinks.items()),"BT_SINKS")
    s.update(sinks=deepcopy(sinks),directions=digest([s["seal"],sinks]),
             vacated=[],withdrawal=None,exits=[],failed_duel=None)
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(config=s["config"],sinks=s["sinks"])),
            "BT_REPLAY_ONLY")


def validate(s,*,extra_nodes=()):
    operations.validate(s,extra_nodes=extra_nodes)
    require(s["failed_duel"] is None or s["status"] == "BLOCKED","BT_STOP")
    sites = s["config"]["setup"]["config"]["board"]["cells"]
    require(digest([s["seal"],s["sinks"]]) == s["directions"] and
            type(s["vacated"]) is list and len(s["vacated"]) == len(set(s["vacated"]))
            and set(s["vacated"]) <= sites.keys() - {p["at"] for p in s["positions"].values()},
            "BT_VACANCY")
    w = s["withdrawal"]
    if w is not None:
        require(s["node"] == "III.G.3.f" and w["actors"] == s["pending"]
                and w["battle"]["phase"] == "DONE" and w["battle"]["result"]["retreat"]
                and not w["battle"]["result"]["engaged"],"BT_PENDING")
    for x in s["exits"]:
        require(integer(x["required"],1) and len(x["path"]) <= x["required"]
                and len(x["cp"]) == len(x["path"]) and x["defender"] in s["positions"],
                "BT_AUDIT")


def _owner(s):
    return s["positions"][s["pending"][1]]["side"]


def observe(s,actor):
    w = s["withdrawal"]
    n = w["battle"]["result"]["retreat"] if w and actor == _owner(s) else None
    return operations.observe(s,actor) | dict(required=n)


def distance(a,b):
    q,r = a["q"]-b["q"],a["r"]-b["r"]
    return max(abs(q),abs(r),abs(q+r))


def _plans(s):
    a,d = s["pending"]
    return paths(s,a,d,s["withdrawal"]["battle"]["result"]["retreat"])


def paths(s,a,d,required):
    """One surviving battalion's prefixes, before simultaneous arrivals."""
    side = s["positions"][d]["side"]
    origin,target = (s["positions"][k]["at"] for k in (a,d))
    anchors = s["sinks"].get(side)
    require(anchors and not {origin,target}.intersection(anchors),"UNRESOLVED_BT_SUPPLY")
    setup,spec = maneuver._parts(s)
    board,limits = setup["board"],setup["limits"]
    cells,links = atlas._checked(board)
    require(integer(required,1) and required <= 3 and
            all(c["land"] == "clear" and not c["west"] for c in cells.values()) and
            not any(any(pair) for pair in links.values()) and
            all(x == "normal" for x in s["weather"].values()),"UNRESOLVED_BT_ROUTE")
    require(all(cells[k]["sheet"] == cells[target]["sheet"] for k in anchors),
            "UNRESOLVED_BT_SUPPLY")
    nearest = min(distance(cells[target],cells[k]) for k in anchors)
    # Follow actual links back from nearest anchors. A gap later on the
    # corridor must not let an otherwise plausible first step through.
    behind = {k:[] for k in cells}
    for u,v in links:
        behind[v].append(u)
    pending = [k for k in anchors if distance(cells[target],cells[k]) == nearest]
    remaining = dict.fromkeys(pending,0)
    for v in pending:
        for u in behind[v]:
            if u not in remaining:
                remaining[u] = remaining[v]+1
                pending.append(u)
    require(remaining.get(target) == nearest,"UNRESOLVED_BT_SUPPLY")
    grid = maneuver._grid(s)
    plans = [[]]
    # All prefixes remain choices. Shortfall is priced only after selection.
    for path in plans:
        step = len(path)+1
        if step > min(nearest,required):
            continue
        at = path[-1] if path else target
        for u,v in sorted(links):
            if u != at or distance(cells[origin],cells[v]) != step+1:
                continue
            if remaining.get(v) != nearest-step:
                continue
            if column.zones(grid,side,v,exclude=(d,)):
                continue
            try:
                units = s["positions"] | {d:s["positions"][d] | {"at":v}}
                atlas.placement(board,units,limits["route"],limits["companies"])
            except ValueError as exc:
                if str(exc) in ("ILLEGAL_STACK_ENEMY","ILLEGAL_STACK_CAPACITY",
                                "ILLEGAL_COMPANY_CAPACITY"):
                    continue
                raise
            plans.append(path+[v])
    return plans


def choices(s,actor):
    if s["status"] != "RUNNING":
        return
    if s["withdrawal"] is not None:
        if actor == _owner(s):
            for path in _plans(s):
                yield "FALL_BACK",[path]
    else:
        if s["config"]["spec"]["outcome"] is None:
            yield from operations.choices(s,actor)
        else:
            yield from campaign.choices(s,actor)


def _fight(s,a,d,roll):
    tables = s["config"]["spec"]["combat"]["tables"]
    battle = battle_link.duel(a,d,s["positions"],s["stats"],tables)
    actors = battle_link._actors(battle)
    commands = []
    battle_link._fight(battle,actors,roll,commands)
    s["withdrawal"] = dict(battle=battle,actors=actors,commands=commands)
    if not battle["result"]["retreat"]:
        result = battle_link.projection(battle,actors,commands)
        operations._post_duel(s,a,d,result)
        s["withdrawal"] = None
        operations._after(s,True)
        operations.probe(s)
        return
    require(not battle["result"]["capt_a"] and not battle["result"]["capt_d"],
            "UNRESOLVED_BC_CAPTIVES")
    _plans(s)


def _recover(s,key):
    t = s["turn"]
    u = t["units"][key]
    r = t["rules"]
    u["cohesion"] = min(u["cohesion"]+r["vacate_gain"],r["bonus_limit"])


def _exit(s,path):
    w = s["withdrawal"]
    a,d = w["actors"]
    result = battle_link.projection(w["battle"],w["actors"],w["commands"],steps=len(path))
    operations._post_duel(s,a,d,result)
    setup,spec = maneuver._parts(s)
    t,p = s["turn"],s["positions"][d]
    target = p["at"]
    prices = []
    for v in path:
        cp,bp = atlas.quote(setup["board"],spec["terrain"],p["side"],p["kind"],p["motor"],
                            p["at"],v,weather=s["weather"][v])
        require(not bp and cp > 0,"UNRESOLVED_BT_TARIFF")
        t["units"] = accounts.charge(t["units"],d,t["rules"],"MOVE",str(cp))
        require(t["units"][d]["cohesion"] > t["rules"]["collapse"],
                "UNRESOLVED_BT_COLLAPSE")
        p["at"] = v
        prices.append(str(cp))
        if v in s["vacated"]:
            s["vacated"].remove(v)
        operations.probe(s)
        require(s["terminal"] is None or v == path[-1],"UNRESOLVED_BT_INTERRUPTION")
    if path:
        require(all(x["at"] != target for x in s["positions"].values()),"BT_OCCUPIED")
        s["vacated"].append(target)
        _recover(s,a)
    s["exits"].append(dict(attacker=a,defender=d,target=target,path=path,cp=prices,
                           required=w["battle"]["result"]["retreat"],losses=result["losses"]))
    s["withdrawal"] = None
    operations._after(s,True)
    if not path:
        operations.probe(s)


def _advance(s,actor,op,args,roll):
    s["via"] = []
    if op == "ASSAULT":
        _fight(s,*args,roll)
    elif op == "FALL_BACK":
        _exit(s,*args)
    else:
        if op in ("ATTACK","FINISH_MOVES","END"):
            s["vacated"] = []
        if op in ("MARCH","REACT") and s["held"]:
            live = operations._picture(s)
            c = s["config"]["spec"]["outcome"]["config"]
            for dest,_ in args[1][:-1]:
                live[args[0]]["site"] = dest
                s["held"] = s["held"] and victory.occupies(c,live)
        operations._apply(s,actor,op,args,roll)
        if op in ("MARCH","REACT"):
            visited = {k for k,_ in args[1]}
            s["vacated"] = [k for k in s["vacated"] if k not in visited]


def apply(s,actor,op,args,roll):
    proposed = deepcopy(s)
    try:
        _advance(proposed,actor,op,args,roll)
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED_"):
            raise
        s.update(status="BLOCKED",reason=str(exc),via=[])
        if op == "ASSAULT" and proposed["withdrawal"] is not None:
            w = proposed["withdrawal"]
            s["failed_duel"] = dict(commands=w["commands"],result=w["battle"]["result"],
                                    differential=w["battle"]["differential"])
    else:
        s.update(proposed)
