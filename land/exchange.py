"""BW. A single two-sided allocation and simultaneous anti-armour exchange."""
from copy import deepcopy

from . import accounts, battle_link, encounter, maneuver, operations as ops, orders
from . import gunnery, rearguard, theater
from .kernel import SIDES, canonical, digest, integer, require

name = "BW/linked-fire-v1"
_ANTI = "III.G.3.e"


def _chart(table):
    require(type(table) is dict and integer(table.get("faces"),2) and table["faces"] < 10
            and integer(table.get("divisor"),1) and integer(table.get("zero_raw_max"))
            and type(table.get("phasing_shift")) is int and table["phasing_shift"] <= 0
            and type(table.get("rows")) is list and table["rows"],"BW_CHART")
    for row in table["rows"]:
        require(type(row) is list and len(row) == 3 and type(row[2]) is list and row[2]
                and all(integer(value) for value in row[2]),"BW_COLUMN")
    for a in range(1,table["faces"]+1):
        for b in range(1,table["faces"]+1):
            gunnery.anti(table,table["divisor"],[a,b],False)


def opening(*,weapons,**params):
    s = rearguard.opening(**params)
    _chart(s["config"]["spec"]["combat"]["tables"]["anti"])
    require(type(weapons) is dict and weapons.keys() == s["positions"].keys() and all(
        type(row) is dict and row.keys() == {"anti","armor"} and
        integer(row["armor"]) and integer(row["anti"]) for row in weapons.values()),"BW_WEAPONS")
    s.update(weapons=deepcopy(weapons),weapon_pin=digest([s["retreat_pin"],weapons]),
             allocation=None,exchanges=[])
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(config=s["config"],sinks=s["sinks"],
                    weapons=s["weapons"],**s["retreat_rules"])),"BW_REPLAY_ONLY")


def validate(s,*,extra_nodes=()):
    rearguard.validate(s,extra_nodes=(_ANTI,*extra_nodes))
    require(s["weapon_pin"] == digest([s["retreat_pin"],s["weapons"]]),"BW_PIN")
    b = s["allocation"]
    if b is not None:
        encounter.validate(b,arrivals=True)
        require(s["contest"] and b["active"] == s["turn"]["active"] and
                set(b["units"]) == {s["contest"]["attacker"],*s["contest"]["defenders"]},
                "BW_PARTIES")
        if s["status"] == "RUNNING":
            require(b["phase"] == s["contest"]["phase"] or
                    b["phase"] == "ABSORB" and s["contest"]["phase"] == "ASSAULT",
                    "BW_PHASE")


def observe(s,actor):
    out = rearguard.observe(s,actor)
    b = s["allocation"]
    out["allocation"] = encounter.observe(b,actor) if b else None
    return out


def choices(s,actor):
    if s["status"] != "RUNNING":
        return
    b = s["allocation"]
    if b is None or s["contest"]["phase"] == "ASSAULT":
        yield from rearguard.choices(s,actor)
    else:
        for op,args in encounter.choices(b,actor):
            if op == "ASSIGN":
                k,anti,close = args
                if actor == b["active"] and not close:
                    continue
                if int(bool(anti))+int(bool(close)) > s["stats"][k]["ready"][2]:
                    continue
            yield op,args


def _commit(s,a,site):
    q = s["contest"]
    ds,live = rearguard._parties(s,a,site)
    units = {}
    for k in [a,*ds]:
        u = battle_link._line(s["positions"][k],s["stats"][k])
        u.update(s["weapons"][k])
        u.update(role="armor" if u["armor"] else "line",arrived=k in q["arrivals"])
        units[k] = u
    t = s["config"]["spec"]["combat"]["tables"]
    s["allocation"] = encounter.formation(units,s["turn"]["active"],t,arrivals=True)
    q.update(phase="ASSIGN",attacker=a,site=site,defenders=ds,
             contributors=live,automatic=not live)


def _assign(s,actor,args,roll):
    b = s["allocation"]
    encounter.apply(b,actor,"ASSIGN",args,roll)
    if b["phase"] == "ASSIGN":
        return
    ops._go(s,_ANTI,"ACK")
    s["contest"]["phase"] = "ABSORB"
    require(b["phase"] == "ABSORB",b["reason"] or "BW_EXCHANGE")


def _anti_only(s,active):
    """Surviving non-close participants. No second charge or close draw."""
    q,t = s["contest"],s["turn"]
    a = q["attacker"]
    rates = s["config"]["spec"]["combat"]["rates"]
    for k in [a,*q["defenders"]]:
        attack = k == a
        cost = str(rates["attack" if attack else "defend"])
        t["units"] = accounts.charge(t["units"],k,t["rules"],
                                    "ATTACK" if attack else "DEFEND",cost)
        require(t["units"][k]["cohesion"] > t["rules"]["collapse"],"UNRESOLVED_BW_COLLAPSE")
        maneuver.release(s,k)
    s["contact"].extend([a,d] for d in q["defenders"])
    s.update(contest=None,allocation=None)
    ops._after(s,False)
    ops.probe(s)
    if s["status"] == "RUNNING":
        require(not maneuver.fronts(s),"UNRESOLVED_BW_COMPULSORY")
        if t["cycle"] < t["cycles"] and s["repeat_eligible"]:
            orders.apply(t,active,"NEXT",[],None)


def _settle(s):
    b,q = s["allocation"],s["contest"]
    active = b["active"]
    foe = orders._other(active)
    encounter.balance(b)
    shooters,fired = set(),set()
    close,removed = {},{}
    for k,u in b["units"].items():
        side = u["side"]
        anti,n = b["assignments"].get(k,[0,0])
        if anti:
            shooters.add(side)
            fired.add(k)
        close[k] = n-b["claims"][side].get("1"+k,0)
        removed[k] = b["losses"][side].get(k,0)
    # A reply by itself does not establish both charges in the D calculator.
    require(b["points"][active] or active in shooters,"UNRESOLVED_BW_REPLY_COST")
    if b["points"][active] and not b["points"][foe] and not q["automatic"]:
        outcome = theater.classify(b)
        require(outcome["case"] == "NO_DEFENSE","UNRESOLVED_BW_DEFENSE")
        q["automatic"] = True
    for k,u in b["units"].items():
        stats = s["stats"][k]
        stats["toe"] = battle_link.remaining(stats["maximum"],stats["toe"],removed[k])
        s["losses"][k] += removed[k]
        if b["assignments"].get(k,[0,0])[0]:
            stats["ready"][2] -= 1
    q.update(close_toe=close,contributors=[d for d in q["defenders"] if close[d]])
    choice = ("BOTH" if len(shooters) == 2 else "ACTIVE" if active in shooters else
              "OTHER" if foe in shooters else "NONE")
    s["participated"] = sorted(set(s["participated"]) | shooters)
    s["fought"] = sorted(set(s["fought"]) | fired)
    s["exchanges"].append(dict(active=active,fire=choice,losses=removed,close=close,
                               damage=b["damage"],claims=b["claims"],assignments=b["assignments"],
                               unexposed=b["no_exposure"],
                               markers={k:[b["units"][k]["origin"],n]
                                        for k,n in removed.items() if n}))
    ops._go(s,"III.G.3.f",choice)
    q["phase"] = "ASSAULT"
    if not b["points"][active]:
        _anti_only(s,active)


def _absorb(s,actor,args):
    b = s["allocation"]
    b["claims"][actor] = args[0]
    if len(b["claims"]) == 2:
        trial = deepcopy(s)
        try:
            _settle(trial)
        except ValueError as exc:
            if str(exc) == "UNRESOLVED_BW_COMPULSORY":
                s.update(trial)
            raise
        s.update(trial)


def _assault(s,roll):
    b,q = s["allocation"],s["contest"]
    if q["automatic"]:
        rearguard._assault(s,roll)
    else:
        for side in SIDES:
            eligible = [k for k,u in b["units"].items() if u["side"] == side and q["close_toe"][k]]
            require(any(2*(sum(b["assignments"][k])-b["losses"][side].get(k,0)) >=
                        s["stats"][k]["maximum"] for k in eligible),"UNRESOLVED_BW_SHELL")
        encounter.close(b,roll)
        rearguard._report(s,b["differential"],b["result"])
    s["allocation"] = None


def apply(s,actor,op,args,roll):
    if op not in ("STAY","COMMIT","ASSIGN","ABSORB") and not (op == "ASSAULT" and s["allocation"]):
        rearguard.apply(s,actor,op,args,roll)
        return
    s["via"] = []
    try:
        if op == "STAY":
            rearguard._order(s)
        elif op == "COMMIT":
            _commit(s,*args)
        elif op == "ASSIGN":
            _assign(s,actor,args,roll)
        elif op == "ABSORB":
            _absorb(s,actor,args)
        elif op == "ASSAULT":
            _assault(s,roll)
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED_"):
            raise
        s.update(status="BLOCKED",reason=str(exc))
