"""CE. Distinguish loss of a committed close share from never committing.

A mandatory check or retreat is a handoff, never a free move. Any charges
quoted here are prerequisites for the next accounting window, not postings.
"""
from copy import deepcopy
from dataclasses import asdict

from . import encounter, strength
from .kernel import SIDES, canonical, digest, integer, require

name = "CE/assault-balance-v1"
_MODES = ("AGREED","SURVIVORS")
_FIELDS = ("units","active","tables","reading","expected","policy")


def _contract(b,rules,mode,proof):
    require(not any(u["arrived"] for u in b["units"].values()),"CE_ARRIVAL")
    left,right = ({u["origin"] for u in b["units"].values() if u["side"] == side}
                  for side in SIDES)
    require(left.isdisjoint(right),"CE_ORIGIN")
    require(mode in _MODES and type(rules) is dict and rules.keys() ==
            {"retreat","penalty","pin","attack","defend"} and digest(rules) == proof
            and all(integer(x,1) for x in rules.values()) and rules["retreat"] <= 3
            and rules["defend"] <= rules["attack"],"CE_TERMS")
    t = b["tables"]["close"]
    require(t["shift"] == rules["pin"],"CE_SHIFT")
    for key,field in (("no_defense_dp","penalty"),("no_defense_retreat","retreat")):
        if key in t:
            require(integer(t[key],1) and t[key] == rules[field],"CE_RATE")
    return digest([b["receipt"],mode,proof])


def opening(v,*,rules,mode,proof):
    require(type(v) is dict and v.keys() == set(_FIELDS),"CE_CONFIG")
    b = strength.opening(**v)
    return dict(battle=b,phase=b["phase"],reason="",report={},extra=[],mode=mode,proof=proof,
                rules=deepcopy(rules),seal=_contract(b,rules,mode,proof))


def _census(b):
    """Count TOE before and after anti-armour damage, without inferring an attack."""
    original,remaining = (dict.fromkeys(SIDES,0) for _ in range(2))
    survivors = {side:{} for side in SIDES}
    wrecks = {}
    shots = {side:set() for side in SIDES}
    for key,u in sorted(b["units"].items()):
        side = u["side"]
        if u["role"] == "rear":
            continue
        anti,close = b["assignments"].get(key,[0,0])
        ca,cc = (b["claims"][side].get(str(i)+key,0) for i in (0,1))
        if ca or cc:
            wrecks[key] = dict(at=u["origin"],anti=ca,close=cc)
        if anti:
            shots[side].add(u["origin"])
        original[side] += close
        remaining[side] += close-cc
        left = u["steps"]-ca-cc
        if left:
            survivors[side][key] = left
    a,d = b["active"],encounter.foe(b["active"])
    target, = {u["origin"] for u in b["units"].values()
               if u["role"] != "rear" and u["side"] == d}
    rear = sorted(k for k,u in b["units"].items() if u["side"] == d
                  and u["origin"] == target and u["role"] == "rear")
    return dict(original=original,remaining=remaining,survivors=survivors,wrecks=wrecks,
                rear=rear,target=target,shots={k:sorted(v) for k,v in shots.items()},
                charges={},unpriced=[],due={},result={},diff={},case="")


def _quote(b,rules,r):
    # Only the ordinary attack/defense cap in cells where combat is
    # established. The host must resolve reduced defense after actual CRT.
    a = b["active"]
    d = encounter.foe(a)
    firing = {u["origin"] for k,u in b["units"].items() if u["side"] == a and b["fire"].get(k)}
    firing.update(r["shots"][a])
    if r["remaining"][a]:
        firing.update(u["origin"] for k,u in b["units"].items() if u["side"] == a
                      and b["assignments"].get(k,[0,0])[1] > b["claims"][a].get("1"+k,0))
    defense = {b["units"][k]["origin"] for k,dst in b["fire"].items()
               if dst and b["units"][k]["side"] == d}
    if r["remaining"][a] or r["shots"][a]:
        defense.add(r["target"])
    # A non-phasing reply can eliminate the only assault share. Without
    # an actual attack or another charge we have no applicable CP quote.
    uncertain = {b["units"][k]["origin"] for k,n in b["assignments"].items()
                 if b["units"][k]["side"] == a and sum(n)} if r["shots"][d] else set()
    if uncertain:
        uncertain.add(r["target"])
    for k,u in sorted(b["units"].items()):
        if u["side"] == a and u["origin"] in firing:
            r["charges"][k] = rules["attack"]
        elif u["side"] == d and u["origin"] in defense:
            r["charges"][k] = rules["defend"]
        elif u["origin"] in uncertain:
            r["unpriced"].append(k)


def _pinned(b,r,rules,roll):
    """§15.56 DEV comparison at equal sizes and morale, without a ratio bonus."""
    t = b["tables"]["close"]
    raw = b["points"][b["active"]]
    d = t["divisor"]
    require(b["policy"] == "CONTEXT" or raw < d,"UNRESOLVED_CC_OPERATOR")
    actual = raw if raw < d else strength.strength("ANTI",raw,d,policy=b["policy"])
    cols = t["columns"]
    base = next((i for i,c in enumerate(cols) if c["hi"] is None or actual <= c["hi"]),None)
    require(base is not None,"UNRESOLVED_OVERRUN")
    i = base+rules["pin"]
    if cols[-1]["hi"] is None:
        i = min(i,len(cols)-1)
    require(i < len(cols),"UNRESOLVED_OVERRUN")
    col = cols[i]
    end = col["hi"] if col["hi"] is not None and col["hi"] < 0 else col["lo"]
    diff = encounter.clash["Differential"](raw,0,actual,0,actual,rules["pin"],0,0,i,end)
    r["diff"] = asdict(diff)
    pairs = [tuple(roll(len(t["prisoners"])) for _ in range(2)) for _ in range(2)]
    # The ordinary resolver requires two positive raw scores. The pin
    # exception chooses its own column and uses the same table reader.
    r["result"] = asdict(encounter.clash["read"](diff.column,*pairs,t))


def _empty(b,r,rules,mode,roll):
    a,d = b["active"],encounter.foe(b["active"])
    before,left = r["original"],r["remaining"]
    defenders = r["survivors"][d]
    if not left[a]:
        r["case"] = ("BOTH_LOST" if before[a] and before[d] and not left[d] else
                     "ATTACK_LOST" if before[a] else "NO_ATTACK")
        return "RECHECK"
    require(left[d] == 0,"CE_EMPTY")
    if not defenders:
        r["case"] = "REAR_ONLY" if r["rear"] else "VACANT"
        require(not r["rear"],"UNRESOLVED_CE_REAR")
        return "RECHECK"
    if not any(b["units"][k]["close"] for k in defenders):
        r["case"] = "ZERO_RATING"
        raise ValueError("UNRESOLVED_CE_ZERO_RATING")
    if all(k in b["pinned"] for k in defenders):
        r["case"] = "ALL_PINNED"
        require(not r["rear"] or mode == "SURVIVORS","UNRESOLVED_CE_REAR")
        _pinned(b,r,rules,roll)
        return "DONE"
    r["case"] = "DEFENSE_LOST" if before[d] else "NO_DEFENSE"
    require(not before[d] or mode == "SURVIVORS","UNRESOLVED_CE_DEFENSE_LOST")
    r["due"] = dict(units=sorted([*defenders,*r["rear"]]),distance=rules["retreat"],
                    dp=rules["penalty"])
    return "RETREAT_DUE"


def _result(b,rules,mode,roll):
    if b["phase"] != "DONE" and b["reason"] != "UNRESOLVED_AK_EMPTY_CLOSE":
        return b["phase"],b["reason"],{}
    r = _census(b)
    _quote(b,rules,r)
    if b["phase"] == "DONE":
        r.update(case="ASSAULT",result=deepcopy(b["result"]),diff=deepcopy(b["differential"]))
        return "DONE","",r
    try:
        return _empty(b,r,rules,mode,roll),"",r
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED_"):
            raise
        return "BLOCKED",str(exc),r


def choices(s,actor):
    if s["phase"] in ("FIRE","ASSIGN","ABSORB"):
        yield from strength.choices(s["battle"],actor)


def apply(s,actor,op,args,roll):
    def additional(faces):
        n = roll(faces)
        s["extra"].append(n)
        return n
    b = s["battle"]
    strength.apply(b,actor,op,args,roll)
    s["phase"],s["reason"],s["report"] = _result(b,s["rules"],s["mode"],additional)


def observe(s,actor):
    out = strength.observe(s["battle"],actor)
    r = s["report"]
    out.update(phase=s["phase"],reason=s["reason"],result=r.get("result",{}))
    if r.get("due") and actor != s["battle"]["active"]:
        out["due"] = r["due"]
    return out


def validate(s):
    try:
        require(type(s) is dict and s.keys() == {"battle","rules","mode","proof","seal","phase",
                "reason","extra","report"} and type(s["extra"]) is list,"CE_STATE")
        b = s["battle"]
        strength.validate(b)
        require(_contract(b,s["rules"],s["mode"],s["proof"]) == s["seal"],"CE_SEAL")
        remaining = iter(s["extra"])
        def draw(faces):
            n = next(remaining,None)
            require(integer(n,1) and n <= faces,"CE_ROLL")
            return n
        result = list(_result(b,s["rules"],s["mode"],draw))
        require(not list(remaining) and canonical(result) ==
                canonical([s["phase"],s["reason"],s["report"]]),"CE_SETTLEMENT")
    except (TypeError,KeyError,AttributeError,IndexError) as exc:
        raise ValueError("CE_SCHEMA") from exc


def validate_initial(s):
    strength.validate_initial(s["battle"])
    validate(s)
