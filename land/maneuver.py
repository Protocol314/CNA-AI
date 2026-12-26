"""BC. Attach directed AI movement to the single AJ account and AF stop ledger."""
from copy import deepcopy
from fractions import Fraction

from . import accounts, atlas, column, orders, terrain, wear
from .kernel import integer, require, token


def _parts(s):
    return s["config"]["setup"]["config"],s["config"]["spec"]


def _grid(s):
    setup,spec = _parts(s)
    board = setup["board"]
    edges = [[a,b,o,link,s["weather"][b]] for a,b,o,link in board["edges"]]
    data = s["turn"]["units"]
    units = {}
    for k,p in s["positions"].items():
        row = accounts.summary(data,k,spec["terrain"])
        units[k] = p | dict(cp=str(max(Fraction(row["spent"]),row["cpa"])),
            spent=row["spent"],defense=s["stats"][k]["defense"],bp="0",
            cohesion=row["cohesion"],engaged=k in s["engaged"],zero_cpa=data[k]["cpa"]==0)
        if "contact" in s:
            units[k]["contact"] = any(k in pair for pair in s["contact"])
    return dict(units=units,edges=edges,rules=spec["terrain"],
                cells={k:v["land"] for k,v in board["cells"].items()})


def fronts(s):
    """A crossing into projected control is checked before the friendly piece covers itself."""
    grid = _grid(s)
    units = grid["units"]
    pairs = set()
    side = s["turn"]["active"]
    for key,p in units.items():
        if p["side"] != side:
            continue
        targets = column.zones(grid,side,p["at"],covered=False)
        for k,u in units.items():
            if u["at"] in targets and u["side"] != side:
                pairs.add((key,k))
    return sorted(pairs)


def _single(s, uid):
    return not s["positions"][uid]["parent"] and not any(
        p["parent"] == uid for p in s["positions"].values())


def _draft(s, uid, *, reaction):
    p = s["positions"][uid]
    require(_single(s,uid) and p["kind"] == "line", "UNRESOLVED_BC_PARTY")
    require(not reaction or p["motor"] and uid in s["responsible"], "ILLEGAL_BC_REACTION")
    _,spec = _parts(s)
    grid = _grid(s)
    if "own_move" in s and not reaction and not p["motor"]:
        # The movement cap and the OS debit have separate clocks (§8.17).
        u = grid["units"][uid]
        r = spec["terrain"]
        limit = s["turn"]["units"][uid]["cpa"]
        if limit <= r.get("nonmotor_max",0):
            limit *= terrain.number(r["voluntary_factor"])
        available = max(0,limit-Fraction(s["own_move"][uid]))
        u["cp"] = str(Fraction(u["spent"])+available)
    return column.opening(**grid,side=p["side"],movers=[uid],
                          reach=spec["reach"],reaction=reaction,
                          vacated=[] if reaction else s.get("vacated",[]))


def _travel(s, draft, uid, steps, reaction):
    setup,spec = _parts(s)
    piece = s["positions"][uid]
    board,side = setup["board"],piece["side"]
    sample = deepcopy(draft)
    at,legs = piece["at"],[]
    for i,(dest,way) in enumerate(steps):
        sky = s["weather"][dest]
        cp,bp = atlas.quote(board,spec["terrain"],side,piece["kind"],piece["motor"],at,dest,way,sky)
        legs.append(dict(cp=str(cp),bp=str(bp),road=way=="road",track=str(bp),weather=sky))
        edge = next(e for e in sample["edges"] if e[:2] == [at,dest])
        adjacent = {b for a,b,*_ in board["edges"] if a == dest}
        # A motorized defender can respond without projecting a ZOC. Use the
        # board before entry to rule out pre-existing control (§8).
        responders = []
        if not reaction and piece["combat"]:
            for k,p in sorted(sample["units"].items()):
                if p["side"] == side or p["at"] not in adjacent or not p["combat"]:
                    continue
                if (p["motor"] and not p["zero_cpa"] and not p["engaged"] and
                        k not in s["moved"] and not column.zones(sample,p["side"],p["at"],covered=False)):
                    responders.append(k)
        require(len(responders) <= 1,"UNRESOLVED_BC_RESPONSES")
        stop = column._enter(sample,[uid],edge,way,i==0)
        require(not any(p["side"] != side and p["at"] in adjacent and
                        p["cohesion"] <= spec["terrain"]["collapse"]
                        for p in sample["units"].values()), "UNRESOLVED_BC_SURRENDER")
        require(not (stop or responders) or i == len(steps)-1, "ILLEGAL_BC_STOP")
        at = dest
    u = sample["units"][uid]
    require(bool(legs) and Fraction(u["bp"]) == sum(Fraction(l["bp"]) for l in legs), "BC_WEAR")
    # AJ owns the CP balance. The independent AI quote must agree with its posting.
    t = s["turn"]
    cost = Fraction(u["spent"])-Fraction(t["units"][uid]["spent"])
    require(cost > 0, "BC_CHARGE")
    if reaction:
        require(uid not in t["reserve"], "UNRESOLVED_BC_RESERVE_REACTION")
        accounts_after = accounts.charge(t["units"],uid,t["rules"],"MOVE",str(cost))
    else:
        require(t["reserve"].get(uid) != "I" or len(steps) == 1, "ILLEGAL_BC_HELD")
        require(t["cycle"] == 1 or uid in t["released"] or uid in s.get("repeat_eligible",s["fought"]),
                "UNRESOLVED_BC_DISTANCE")
        offer = {uid:{"route":["MOVE",str(cost),stop,False]}}
        accounts_after = orders._post(t | {"offers":offer},uid,"route")
    if "own_move" in s:
        require(accounts_after[uid]["cohesion"] > t["rules"]["collapse"],
                "UNRESOLVED_BU_COLLAPSE")
    require(accounts_after[uid]["spent"] == u["spent"], "BC_DOUBLE_CHARGE")
    if piece["motor"]:
        vehicle = s["vehicles"][uid]
        require(s["stats"][uid]["ready"] is not None and
                cost <= terrain.number(vehicle["range"]), "ILLEGAL_BC_FUEL")
        require(terrain.number(vehicle["allowance"]) >= cost and
                vehicle["stock"]["ready"] >= vehicle["required"], "ILLEGAL_BC_LIFT")
        require(len({l["weather"] == "hot" for l in legs}) == 1, "UNRESOLVED_WEAR_MIXED_HEAT")
    new = piece | dict(at=at,on_route=u["on_route"])
    limits = setup["limits"]
    atlas.placement(board,s["positions"] | {uid:new},limits["route"],limits["companies"])
    return new,accounts_after,legs,cost,stop,responders


def choices(s, actor, *, reaction):
    for k,p in sorted(s["positions"].items()):
        if p["side"] != actor or k in s["moved"]:
            continue
        try:
            draft = _draft(s,k,reaction=reaction)
        except ValueError as exc:
            if not str(exc).startswith(("ILLEGAL_", "UNRESOLVED_")):
                raise
            continue
        for op,args in column.choices(draft,actor):
            if op != "MARCH":
                continue
            try:
                _travel(s,draft,k,args[0],reaction)
            except ValueError as exc:
                if not str(exc).startswith(("ILLEGAL_","UNRESOLVED_","AJ_")):
                    raise
                continue
            yield ("REACT" if reaction else "MARCH"),[k,args[0]]


def release(s, uid):
    if "contact" in s:
        s["contact"] = [pair for pair in s["contact"] if uid not in pair]
    s["pairs"] = [pair for pair in s["pairs"] if uid not in pair]
    s["engaged"] = sorted({k for pair in s["pairs"] for k in pair})


def march(s, uid, steps, *, reaction):
    draft = _draft(s,uid,reaction=reaction)
    new,posted,legs,cost,stop,responders = _travel(s,draft,uid,steps,reaction)
    s["positions"][uid] = new
    if "own_move" in s and not reaction:
        s["own_move"][uid] = str(Fraction(s["own_move"][uid])+cost)
    s["turn"]["units"] = posted
    s["moved"].append(uid)
    release(s,uid)
    if new["motor"]:
        vehicle = s["vehicles"][uid]
        vehicle["allowance"] = str(terrain.number(vehicle["allowance"])-cost)
        vehicle["range"] = str(terrain.number(vehicle["range"])-cost)
        s["stats"][uid]["ready"][3] = int(terrain.number(vehicle["range"]))
        s["journeys"][uid] = legs
    s["responsible"] = responders
    return stop or bool(responders)


def vehicles(placed, config):
    require(type(config) is dict and config.keys() == {"chart","park","lots"}
            and type(config["lots"]) is dict and type(config["park"]) is list
            and all(token(k) for k in config["park"]) and len(set(config["park"])) == len(config["park"]),
            "BC_TRANSPORT")
    require({k for k,p in placed.items() if p["motor"]} == config["lots"].keys() and
            {k for k,p in placed.items() if p["trucks"] and not p["motor"]} == set(config["park"]),
            "UNRESOLVED_BC_TRANSPORT")
    parked = {}
    for k in config["park"]:
        parked[k] = dict(at=placed[k]["at"],trucks=placed[k]["trucks"])
        placed[k]["trucks"] = {}
    if config["lots"]:
        wear._chart(config["chart"])
    for k,v in config["lots"].items():
        require(type(v) is dict and v.keys() == {"stock","required","allowance"}
                and integer(v["required"],1) and type(v["stock"]) is dict
                and token(v["allowance"]) and str(terrain.number(v["allowance"])) == v["allowance"],
                "BC_LOT")
        x = v["stock"]
        require(x.keys() == {"unit","nation","model","kind","ready","bar","bp","checked"}
                and x["unit"] == k and x["kind"] == "truck" and token(x["model"])
                and token(x["nation"]) and integer(x["ready"],v["required"])
                and placed[k]["trucks"] == {x["model"]:x["ready"]}
                and type(x["bar"]) is int and x["bar"] == config["chart"]["bar"]["truck"]
                and x["bp"] == "0" and type(x["checked"]) is int and x["checked"] == -1, "BC_STOCK")
    return parked,deepcopy(config["lots"])


def stop(s, roll):
    for k,legs in sorted(s["journeys"].items()):
        vehicle = s["vehicles"][k]
        table = s["config"]["spec"]["transport"]["chart"]
        stocks,checks = wear.stop({k:vehicle["stock"]},legs,table,roll)
        lot = stocks[k]
        for check in checks:
            require(check["choices"] == [{k:check["broken"]}], "UNRESOLVED_BC_BREAKDOWN")
            lost = check["broken"]
            if lost:
                site = s["positions"][k]["at"]
                s["broken"][k][site] = s["broken"][k].get(site,0)+lost
                lot["ready"] -= lost
                s["positions"][k]["trucks"][lot["model"]] -= lost
        vehicle["stock"] = lot
    s["journeys"] = {}
    require(all(v["stock"]["ready"] >= v["required"] for v in s["vehicles"].values()),
            "UNRESOLVED_BC_CAPACITY_LOSS")
