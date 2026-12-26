"""BV. Re-select an occupied target after voluntary retreats on a clear front.

One attacking foot battalion, up to three independent defending battalions.
The host certifies equal effective morale. Defense without any contributing
counter takes a distinct path before assigning or drawing any dice.
"""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from math import prod

from . import accounts, atlas, battle_link, disengage, encounter, fallback, maneuver
from . import operations as ops, orders, victory
from .kernel import canonical, integer, require
from .loss_pool import allocations

name = "BV/arrival-v1"
_ASSIGN = "III.G.3.d"


def opening(**params):
    s = disengage.opening(**params)
    require(all(len(canonical(k)) <= 96 for k in s["positions"]),"UNRESOLVED_BV_ID")
    table = _table(s)
    require(integer(table.get("no_defense_dp"),1)
            and integer(table.get("no_defense_retreat")) and table["no_defense_retreat"] <= 3,
            "BV_TABLE")
    s.update(contest=None,arrival_log=[])
    return s


def _table(s):
    return s["config"]["spec"]["combat"]["tables"]["close"]


def validate_initial(s):
    require(canonical(s) == canonical(opening(config=s["config"],sinks=s["sinks"],
                                             **s["retreat_rules"])),"BV_REPLAY_ONLY")


def validate(s,*,extra_nodes=()):
    disengage.validate(s,extra_nodes=(_ASSIGN,*extra_nodes))
    q = s["contest"]
    if q:
        transitions = {"ORDER":_ASSIGN,"ASSIGN":_ASSIGN,"ABSORB":"III.G.3.e"}
        require(q["phase"] in (*transitions,"ASSAULT","ROUTES","CASUALTIES") and
                s["node"] == transitions.get(q["phase"],"III.G.3.f")
                and not s["withdrawal"] and not s["retiring"] and not s["pending"],"BV_CLOCK")
        if q["phase"] != "ORDER":
            require(all(s["positions"][k]["at"] == q["site"] for k in q["defenders"]),
                    "BV_POSITION")


def observe(s,actor):
    out = disengage.observe(s,actor)
    q = s["contest"]
    out["decision"] = q["phase"] if q else None
    return out


def _targets(s):
    """Recompute compulsory fronts and all currently occupied adjacent targets."""
    active = s["turn"]["active"]
    links = {tuple(e[:2]) for e in s["config"]["setup"]["config"]["board"]["edges"]}
    positions = s["positions"]
    required = {(a,positions[d]["at"]) for a,d in maneuver.fronts(s)}
    options = sorted({(a,v["at"]) for a,u in positions.items() for v in positions.values()
                      if u["side"] == active and v["side"] != active and u["combat"]
                      and (u["at"],v["at"]) in links})
    return required,options


def _order(s):
    moved = s["retiring"]["moved"]
    s["retiring"] = None
    s["via"] = []
    ops._go(s,_ASSIGN,"RETREAT" if moved else "PASS")
    mandatory,options = _targets(s)
    require(len(mandatory) <= 1,"UNRESOLVED_BV_FRONTS")
    s["contest"] = dict(phase="ORDER",arrivals=moved,mandatory=bool(mandatory),
                        options=[list(pair) for pair in sorted(mandatory or options)])


def _decline(s):
    s["contest"] = None
    ops._go(s,"III.G.3.f","ACK","NONE")
    ops._after(s,False)
    t = s["turn"]
    if t["cycle"] < t["cycles"] and s["repeat_eligible"]:
        orders.apply(t,t["active"],"NEXT",[],None)


def _parties(s,a,site):
    t,q = s["turn"],s["contest"]
    pos = s["positions"]
    source = pos[a]["at"]
    ds = sorted(k for k,u in pos.items() if u["at"] == site)
    live = [k for k in ds if k not in q["arrivals"]]
    spec = s["config"]["spec"]
    grid = s["config"]["setup"]["config"]["board"]
    cells,links = atlas._checked(grid)
    require(1 <= len(ds) <= 3 and len([k for k,u in pos.items() if u["at"] == source]) == 1
            and spec["combat"]["certified"] and links[source,site] == ("","")
            and all(cells[h]["land"] == "clear" and s["weather"][h] == "normal"
                    for h in (source,site)),"UNRESOLVED_BV_PROFILE")
    for k in [a,*ds]:
        u,v = pos[k],s["stats"][k]
        battle_link._line(u,v)
        require(k not in t["reserve"] and not u["on_route"] and maneuver._single(s,k)
                and not any(p["assigned"] == k for p in pos.values())
                and t["units"][k]["cohesion"] > t["rules"]["collapse"] and v["toe"] <= 48
                and (k in q["arrivals"] or v["ready"] and v["ready"][2]),
                "UNRESOLVED_BV_PARTY")
    require(not live or len({s["stats"][k]["morale"] for k in [a,*ds]}) == 1,
            "UNRESOLVED_BV_MORALE")
    return ds,live


def _commit(s,a,site):
    ds,live = _parties(s,a,site)
    s["contest"].update(phase="ASSAULT",attacker=a,site=site,defenders=ds,
                        contributors=live,automatic=not live)
    ops._go(s,"III.G.3.f","ACK","NONE")


def _assault(s,roll):
    q = s["contest"]
    a,ds = q["attacker"],q["defenders"]
    table = _table(s)
    active = s["turn"]["active"]
    if q["automatic"]:
        require(integer(table["no_defense_retreat"],1),"UNRESOLVED_BV_NO_DEFENSE")
        result = dict(loss_a=0,loss_d=0,retreat=table["no_defense_retreat"],
                      engaged=False,capt_a=False,capt_d=False)
        diff = None
    else:
        units = {k:battle_link._line(s["positions"][k],s["stats"][k]) |
                 {"arrived":k in q["arrivals"]} for k in [a,*ds]}
        b = encounter.opening(units,active,s["config"]["spec"]["combat"]["tables"])
        for k in [a,*q["contributors"]]:
            args = [k,0,units[k]["steps"]]
            who = units[k]["side"]
            require(("ASSIGN",args) in encounter.choices(b,who),"BV_ASSIGNMENT")
            encounter.apply(b,who,"ASSIGN",args,roll)
        for who in (active,orders._other(active)):
            require(("ABSORB",[{}]) in encounter.choices(b,who),"BV_NO_ARMOR")
            encounter.apply(b,who,"ABSORB",[{}],roll)
        require(b["phase"] == "DONE",b["reason"] or "UNRESOLVED_BV_RESULT")
        diff,result = b["differential"],b["result"]
        require(not result["capt_a"] and not result["capt_d"],"UNRESOLVED_BC_CAPTIVES")
        require(type(diff["final"]) is int,"UNRESOLVED_BC_DEFENSE_COST")
    _report(s,diff,result)


def _report(s,diff,result):
    q = s["contest"]
    ds = q["defenders"]
    require(not result["capt_a"] and not result["capt_d"],"UNRESOLVED_BC_CAPTIVES")
    require(q["automatic"] or type(diff["final"]) is int,"UNRESOLVED_BC_DEFENSE_COST")
    q.update(differential=diff,result=result,phase="ROUTES")
    if result["retreat"]:
        require(next(_plans(s),None) is not None,"UNRESOLVED_BV_PATH")
    else:
        _select(s,{k:[] for k in ds})

def _walk(plan):
    for i in range(max(map(len,plan.values()))):
        yield {k:path[i] for k,path in plan.items() if i < len(path)}


def _fits(s,plan):
    setup,_ = maneuver._parts(s)
    lim = setup["limits"]
    pos = deepcopy(s["positions"])
    for group in _walk(plan):
        for k,to in group.items():
            pos[k]["at"] = to
        try:
            atlas.placement(setup["board"],pos,lim["route"],lim["companies"])
        except ValueError as exc:
            if str(exc).startswith("ILLEGAL_STACK") or str(exc) == "ILLEGAL_COMPANY_CAPACITY":
                return False
            raise
    return True


def _decisive_step(s,plan):
    """Check each simultaneous step. No clock or real ledger is advanced."""
    if "field_history" not in s:
        return None
    live = ops._picture(s)
    config = s["config"]["spec"]["outcome"]["config"]
    for step,group in enumerate(_walk(plan),1):
        for k,site in group.items():
            live[k]["site"] = site
        if victory.check(config,live,s["date"],held=False,turn_end=False):
            return step
    return None


def _plans(s):
    q = s["contest"]
    ds = q["defenders"]
    routes = [fallback.paths(s,q["attacker"],d,q["result"]["retreat"]) for d in ds]
    require(prod(map(len,routes)) <= 4096,"UNRESOLVED_BV_OPTIONS")
    for paths in product(*routes):
        plan = dict(zip(ds,paths,strict=True))
        if _fits(s,plan) and _decisive_step(s,plan) in (None,max(map(len,paths))):
            yield plan


def _claims(s):
    q = s["contest"]
    table = _table(s)
    up = not q["automatic"] and q["differential"]["column"] >= table["overrun_start"]
    toe = {k:s["stats"][k]["toe"] for k in q["defenders"]}
    due = _decisive_step(s,q["plan"]) or q["result"]["retreat"]
    missed = {k:due-len(path) for k,path in q["plan"].items()}
    yield from allocations(toe,q["result"]["loss_d"],missed,table["refused_percent"],up)


def _select(s,plan):
    q = s["contest"]
    q.update(phase="CASUALTIES",plan=plan)
    require(next(_claims(s),None) is not None,"UNRESOLVED_BV_CLAIMS")


def _bill(s,claims):
    q,t = s["contest"],s["turn"]
    table = _table(s)
    a,ds = q["attacker"],q["defenders"]
    rates = s["config"]["spec"]["combat"]["rates"]
    engaged = q["result"]["engaged"]
    losses = {k:claims.get(k,0) for k in ds}
    def committed_toe(k):
        return q["close_toe"][k] if "close_toe" in q else s["stats"][k]["toe"]
    losses[a] = (committed_toe(a)*q["result"]["loss_a"]+99)//100
    if q["automatic"]:
        defense = rates["defend"]
        dp_a,dp_d = 0,table["no_defense_dp"]
    else:
        quote = battle_link.charges(dict(phase="DONE",active=t["active"],attacker=a,
                    defender=ds[0],differential=q["differential"]),rates)
        defense = quote[ds[0]]
        if defense != rates["defend"]:
            require(all(Fraction(t["units"][k]["spent"])+rates["defend"] <=
                        accounts.summary(t["units"],k,t["rules"])["cpa"] for k in ds),
                    "UNRESOLVED_BC_DEFENSE_LOOP")
        dp_a = encounter.clash["dp"](losses[a],committed_toe(a),table)
        committed = sum(committed_toe(k) for k in q["contributors"])
        dp_d = encounter.clash["dp"](sum(claims.values()),committed,table)
    for k in [a,*ds]:
        charge = rates["attack"] if k == a else defense
        u = s["stats"][k]
        u["toe"] = battle_link.remaining(u["maximum"],u["toe"],losses[k])
        s["losses"][k] += losses[k]
        if k == a or k in q["contributors"]:
            require(u["ready"] is not None and u["ready"][2] > 0,"UNRESOLVED_BC_AMMO")
            u["ready"][2] -= 1
        t["units"] = accounts.charge(t["units"],k,t["rules"],"ATTACK" if k == a else "DEFEND",
                                     str(charge),penalty=dp_a if k == a else dp_d)
        require(t["units"][k]["cohesion"] > t["rules"]["collapse"],"UNRESOLVED_BV_COLLAPSE")
        maneuver.release(s,k)
    q.update(losses=losses,charges={a:rates["attack"]}|dict.fromkeys(ds,defense),
             penalties={a:dp_a}|dict.fromkeys(ds,dp_d))
    setup,spec = maneuver._parts(s)
    pos = s["positions"]
    for group in _walk(q["plan"]):
        for k,dest in group.items():
            p = pos[k]
            cp,bp = atlas.quote(setup["board"],spec["terrain"],p["side"],"line",False,p["at"],dest)
            require(not bp and cp > 0,"UNRESOLVED_BV_PRICE")
            t["units"] = accounts.charge(t["units"],k,t["rules"],"MOVE",str(cp))
            require(t["units"][k]["cohesion"] > t["rules"]["collapse"],"UNRESOLVED_BV_COLLAPSE")
            p["at"] = dest
            if dest in s["vacated"]:
                s["vacated"].remove(dest)
        ops.probe(s)
        require(not s["terminal"] or all(pos[k]["at"] == path[-1] for k,path in q["plan"].items()
                                         if path),"UNRESOLVED_BV_INTERRUPTION")
    remaining = [k for k in ds if pos[k]["at"] == q["site"]]
    interrupted = "field_history" in s and s["terminal"] is not None
    if not remaining and not interrupted:
        fallback._recover(s,a)
        s["vacated"].append(q["site"])
    for k in remaining:
        s["pairs" if engaged else "contact"].append([a,k])
    s["engaged"] = sorted({k for pair in s["pairs"] for k in pair})
    s["fought"] = sorted(set(s["fought"]) | {a,*q["contributors"]})
    s["participated"] = sorted(set(s["participated"]) | {t["active"]})
    s["arrival_log"].append(q)
    s["contest"] = None
    if not interrupted:
        ops._after(s,True)
    if not any(q["plan"].values()):
        ops.probe(s)


def choices(s,actor):
    if s["status"] != "RUNNING":
        return
    q = s["contest"]
    if q is None:
        yield from disengage.choices(s,actor)
        return
    if actor == s["turn"]["active"]:
        if q["phase"] == "ORDER":
            if not q["mandatory"]:
                yield "DECLINE",[]
            for pair in q["options"]:
                yield "COMMIT",pair
        elif q["phase"] == "ASSAULT":
            yield "ASSAULT",[q["attacker"],q["site"]]
    elif q["phase"] == "ROUTES":
        for plan in _plans(s):
            yield "ROUTES",[plan]
    elif q["phase"] == "CASUALTIES":
        for claims in _claims(s):
            yield "CASUALTIES",[claims]


def _needs_order(s):
    if s["retiring"]["moved"]:
        return True
    # A stack can still be in contact in a later cycle. Prior arrivals
    # contribute again, and multiple counters need not imply multiple sites.
    _,options = _targets(s)
    return any(sum(u["at"] == site for u in s["positions"].values()) > 1 for _,site in options)


def apply(s,actor,op,args,roll):
    if not s["contest"] and not (op == "STAY" and _needs_order(s)):
        disengage.apply(s,actor,op,args,roll)
        return
    s["via"] = []
    try:
        if op == "STAY":
            _order(s)
        elif op == "DECLINE":
            _decline(s)
        elif op == "COMMIT":
            _commit(s,*args)
        elif op == "ASSAULT":
            _assault(s,roll)
        elif op == "ROUTES":
            _select(s,*args)
        elif op == "CASUALTIES":
            trial = deepcopy(s)
            _bill(trial,*args)
            s.update(trial)
        else:
            raise ValueError("BV_ORDER")
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED_"):
            raise
        s.update(status="BLOCKED",reason=str(exc))
