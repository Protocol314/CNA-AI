"""BX. Live patrols after the movement and attack cycles of each side."""
from copy import deepcopy

from . import battle_link, column, exchange, maneuver, operations as ops, orders, patrol
from .kernel import SIDES, canonical, digest, integer, require, token

name = "BX/patrol-handoff-v1"
_MODES = ("recon","light","motor")
_POLICY = {"range","source_limit","target_limit","cutoff","ammo","fuel","tolerance","recon_adjust"}


def opening(*,scouts,**params):
    require("enabled" not in params["config"],"BX_PROFILE")
    base = params["config"] | dict(enabled=("PATROL",))
    s = exchange.opening(**(params | {"config":base}))
    positions = s["positions"]
    grid = params["config"]["setup"]["config"]["board"]
    require(type(scouts) is dict and scouts.keys() ==
            {"roles","rules","excluded","stores","bombed","tables"} and
            type(scouts["roles"]) is dict and scouts["roles"].keys() == positions.keys()
            and type(scouts["rules"]) is dict and scouts["rules"].keys() == _POLICY,"BX_ORDER")
    for k,row in scouts["roles"].items():
        u = positions[k]
        require(type(row) is list and len(row) == 2 and token(row[1])
                and row[0] in (*_MODES,"line","armor")
                and (row[0] not in ("light","motor") or u["motor"]) and u["combat"]
                and u["size"] == "battalion" and maneuver._single(s,k),"UNRESOLVED_BX_ROLE")
    sites = grid["cells"].keys()
    require(type(scouts["stores"]) is dict and scouts["stores"].keys() == sites and
            all(type(row) is list and len(row) == 2 and all(integer(n) for n in row)
                for row in scouts["stores"].values()) and type(scouts["bombed"]) is list and
            all(token(k) and k in sites for k in scouts["bombed"]) and
            len(scouts["bombed"]) == len(set(scouts["bombed"])) and
            type(scouts["excluded"]) is list and all(token(k) for k in scouts["excluded"])
            and len(scouts["excluded"]) == len(set(scouts["excluded"])),"BX_STORES")
    require(all(x["land"] == "clear" for x in grid["cells"].values()) and
            all(not (o or way) for _,_,o,way in grid["edges"]),"UNRESOLVED_BX_PASSAGE")
    s.update(scouts=deepcopy(scouts),patrol_pin=digest([s["weapon_pin"],scouts]),
             stores=deepcopy(scouts["stores"]),patrolling=None,patrol_log=[],custody=[],
             intel={side:[] for side in SIDES})
    try:
        for side in SIDES:
            _build(s,side,initial=True)
    except (TypeError,KeyError,IndexError) as exc:
        raise ValueError("BX_TABLE") from exc
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(config=s["config"],sinks=s["sinks"],
                    weapons=s["weapons"],scouts=s["scouts"],**s["retreat_rules"])),
            "BX_REPLAY_ONLY")


def _build(s,active,*,initial=False):
    config,t = s["scouts"],s["turn"]
    units = {}
    for k,p in s["positions"].items():
        role,label = config["roles"][k]
        u = t["units"][k]
        units[k] = dict(at=p["at"],side=p["side"],steps=s["stats"][k]["toe"],kind=role,
                        battalion=True,designation=label,motor=p["motor"],
                        **{key:u[key] for key in ("cpa","cohesion","spent","training")})
    board = s["config"]["setup"]["config"]["board"]
    edges = [[a,b,list(_MODES)] for a,b,_,_ in board["edges"] if a < b]
    cells = {k:dict(ammo=a,fuel=f,storm=s["weather"].get(k) in ("rain","sand"),
                    bombed=k in config["bombed"],zoc=[]) for k,(a,f) in s["stores"].items()}
    rules = t["rules"] | config["rules"] | dict(anti=False,close=False)
    m = patrol.opening(units,cells,edges,rules,config["tables"],active=active,
                       first=active if initial else t["first"],os=s["date"][1],
                       excluded=config["excluded"])
    # The OS ceiling is fixed before any losses. Each assigned point is
    # counted once even when later selected as a casualty.
    m["available"] = {k:u["steps"] for k,u in units.items()
                      if u["side"] == active and k not in t["reserve"]
                      and u["cohesion"] > t["rules"]["collapse"]}
    m["detached"] = {}
    return m


def _plans(s,mission,actor):
    grid = maneuver._grid(s)
    foe = orders._other(actor)
    targets = sorted({u["at"] for u in mission["units"].values() if u["side"] == foe})
    zones = {k:set(column.zones(grid,actor,k,covered=False)) for k in mission["cells"]}
    for target in targets:
        cells = {k:v | dict(zoc=[foe] if zones[k]-{target} else [])
                 for k,v in mission["cells"].items()}
        for op,args in patrol.choices(mission | dict(cells=cells),actor):
            if op == "PATROL" and args[0] == target and all(
                    mission["detached"].get(k,0)+n <= mission["available"].get(k,0)
                    for k,n in args[1].items()):
                yield op,args


def choices(s,actor):
    if s["status"] != "RUNNING":
        return
    mission = s["patrolling"]
    if mission is None:
        yield from exchange.choices(s,actor)
    elif mission["phase"] != "L":
        yield from patrol.choices(mission,actor)
    elif actor == mission["active"]:
        yield from _plans(s,mission,actor)
        yield "CLOSE_PATROL",[]


def observe(s,actor):
    out = exchange.observe(s,actor)
    m = s["patrolling"]
    return out | dict(reports=s["intel"][actor],
                      patrol=None if not m else dict(phase=m["phase"],target=m["pending"].get("target")))


def validate(s):
    exchange.validate(s,extra_nodes=("III.L",))
    c,m = s["scouts"],s["patrolling"]
    require(s["patrol_pin"] == digest([s["weapon_pin"],c])
            and (s["node"] == "III.L") == (m is not None),"BX_AUTHORITY")
    logs = list(s["patrol_log"])
    if m:
        patrol.validate(m)
        require(m["active"] == s["turn"]["active"] and m["active"] not in s["participated"]
                and all(u["steps"] == s["stats"][k]["toe"] and u["at"] == s["positions"][k]["at"]
                        for k,u in m["units"].items())
                and s["stats"].keys() == m["units"].keys(),"BX_UNITS")
        logs.append(m)
    require(len({row["active"] for row in logs}) == len(logs),"BX_DUPLICATE")
    for site,stock in s.get("depot_start",c["stores"]).items():
        points = sum(row["dispatched"].get(site,0) for row in logs)
        expected = [n-points*c["rules"][key] for key,n in zip(("ammo","fuel"),stock,strict=True)]
        require(s["stores"][site] == expected and all(integer(n) for n in expected),"BX_PRICE")
    for row in logs:
        require(sum(row["visited"].values()) == sum(row["dispatched"].values()) ==
                sum(row["detached"].values()) and all(integer(n,1) and n <= row["available"].get(k,0)
                for k,n in row["detached"].items()) and
                all(integer(n,1) and n <= c["rules"]["source_limit"] for n in row["dispatched"].values())
                and all(integer(n,1) and n <= c["rules"]["target_limit"] for n in row["visited"].values()),
                "BX_LIMIT")
    require(s["custody"] == [p for row in logs for p in row["prisoners"]] and
            all(s["intel"][side] == [r for row in logs if row["active"] == side
                                     for r in row["reports"]] for side in SIDES),"BX_RECEIPT")


def _post(s,actor,op,args,roll):
    m = s["patrolling"]
    if op == "CLOSE_PATROL":
        s["patrol_log"].append({k:m[k] for k in
                                ("active","dispatched","visited","prisoners","reports",
                                 "available","detached")})
        s["patrolling"] = None
        ops._go(s,"HANDOFF","PATROL" if m["dispatched"] else "PASS")
        return
    if op == "LOSE":
        k, = args
        u = s["stats"][k]
        require(not s["positions"][k]["motor"],"UNRESOLVED_BX_TRUCK_LOSS")
        after = battle_link.remaining(u["maximum"],u["toe"],1)
    if op == "PATROL":
        for unit,n in args[1].items():
            m["detached"][unit] = m["detached"].get(unit,0)+n
    captured = len(m["prisoners"])
    patrol.apply(m,actor,op,args,roll)
    if op == "LOSE":
        u["toe"] = after
        s["losses"][k] += 1
    s["custody"].extend(m["prisoners"][captured:])
    s["intel"][m["active"]] = m["reports"].copy()
    s["stores"] = {k:[x["ammo"],x["fuel"]] for k,x in m["cells"].items()}
    if m["phase"] == "BLOCKED":
        s.update(status="BLOCKED",reason=m["reason"])
    elif op == "LOSE":
        ops.probe(s)


def apply(s,actor,op,args,roll):
    if op != "END" and s["patrolling"] is None:
        exchange.apply(s,actor,op,args,roll)
        return
    s["via"] = []
    try:
        if op == "END":
            m = None if actor in s["participated"] else _build(s,actor)
            s["vacated"] = []
            ops.patrol_entry(s,actor)
            if m is None:
                ops._go(s,"HANDOFF","SKIP")
            else:
                s["patrolling"] = m
        else:
            _post(s,actor,op,args,roll)
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED_"):
            raise
        s.update(status="BLOCKED",reason=str(exc))
