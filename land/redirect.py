"""CF. Owner choice after a simultaneous allocation to an unarmored target.

Only the phasing volley in one prequalified ordinary engagement may be
redirected. The old receipt is kept intact, including its stop reason.
"""
from copy import deepcopy

from . import assault_balance as ce, encounter, gunnery, strength
from .kernel import SIDES, canonical, digest, integer, require

name = "CF/redirect-v1"
_MODES = ("AGREED","ACTUAL","RAW")


def _power(b,side):
    return sum(b["units"][k]["anti"]*n for k,(n,_) in b["assignments"].items()
               if b["units"][k]["side"] == side)


def _armor(b,side):
    return any(u["side"] == side and u["armor"] for u in b["units"].values())


def _offer(b,mode,ratio,*,screened=False):
    require(type(screened) is bool,"CF_SCREEN")
    a = b["active"]
    d = encounter.foe(a)
    raw,reply = _power(b,a),_power(b,d)
    require(raw and not _armor(b,d),"UNRESOLVED_CF_OTHER_TARGET")
    require(not reply or _armor(b,a),"UNRESOLVED_CF_BOTH")
    # DB §16.46 settles the reply without a discretionary conversion.
    # No scale choice or rounding is required for a forbidden transfer.
    if screened:
        return dict(power=0,cap=0,raw=raw,reply=reply,unit=1)
    require(mode != "AGREED","UNRESOLVED_CF_SCALE")
    factor = b["reading"]["factor"]
    power = strength.strength("ANTI",raw,factor,policy=b["policy"]) if mode == "ACTUAL" else raw
    cap = power*ratio[0]//ratio[1]
    require(cap <= 1024,"UNRESOLVED_CF_WINDOW")
    return dict(power=power,cap=cap,raw=raw,reply=reply,unit=factor if mode=="ACTUAL" else 1)


def _derive(front,mode,ratio,proof,*,screened=False):
    require(type(screened) is bool,"CF_SCREEN")
    require(mode in _MODES and type(ratio) is list and len(ratio) == 2
            and all(integer(v,1) for v in ratio) and 2*ratio[0] == ratio[1]
            and proof == digest(ratio),"CF_READING")
    s = dict(front=front,mode=mode,ratio=ratio,proof=proof,phase=front["phase"],
             reason=front["reason"],report=deepcopy(front["report"]),offer={},
             transfer=None,raw_bonus=0,reply_damage=None,reply_power=None,
             losses={},orders=[],extra=[],seal=digest([front["seal"],mode,proof]))
    b = front["battle"]
    a = b["active"]
    d = encounter.foe(a)
    # Scope this fixture before either owner chooses a role. A return
    # volley without a possible target has no ruling here. In particular
    # a preliminary phasing roll must not be consumed and then discarded.
    if not _armor(b,a) and any(u["side"] == d and u["anti"] for u in b["units"].values()):
        require(not any(b[k] for k in ("fire","assignments","claims","rolls")),"CF_PREFLIGHT")
        reason = "UNRESOLVED_CF_OTHER_TARGET" if _armor(b,d) else "UNRESOLVED_CF_BOTH"
        s.update(phase="BLOCKED",reason=reason)
        return s
    if front["reason"] != "UNRESOLVED_AK_REDIRECT":
        return s
    try:
        quote = _offer(b,mode,ratio,screened=screened)
        s.update(phase="REDIRECT",reason="",offer=quote)
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED_"):
            raise
        s.update(phase="BLOCKED",reason=str(exc))
    return s


def opening(v,*,rules,mode,ratio,proof):
    require(type(rules) is dict and digest([rules,ratio]) == proof,"CF_SOURCE")
    front = ce.opening(v,rules=rules,mode="AGREED",proof=digest(rules))
    return _derive(front,mode,deepcopy(ratio),digest(ratio))


def _claims(s):
    b = s["front"]["battle"]
    return gunnery.allocate(s["reply_damage"],encounter._pool(b,b["active"]))


def choices(s,actor):
    if s["phase"] in ("FIRE","ASSIGN","ABSORB"):
        yield from ce.choices(s["front"],actor)
        return
    if actor != s["front"]["battle"]["active"]:
        return
    if s["phase"] == "REDIRECT":
        for n in range(s["offer"]["cap"]+1):
            yield "TRANSFER",[n]
    elif s["phase"] == "RETURN_LOSS":
        for claim in _claims(s):
            yield "ABSORB",[claim]


def _reply(s,amount,roll):
    b = s["front"]["battle"]
    active = b["active"]
    raw = s["offer"]["reply"]
    s.update(transfer=amount,raw_bonus=amount*s["offer"]["unit"],reply_damage=0)
    if raw and encounter._pool(b,active):
        t = b["tables"]["anti"]
        actual = strength.strength("ANTI",raw,t["divisor"],policy=b["policy"])
        dice = [roll(t["faces"]),roll(t["faces"])]
        s["reply_power"] = actual
        s["reply_damage"] = gunnery.anti(t,actual*t["divisor"] or raw,dice,False)
    require(_claims(s),"UNRESOLVED_CF_ALLOCATION")
    s["phase"] = "RETURN_LOSS"


def _balanced(s,claim):
    """Rebuild the post-return scores on a private copy for CRT comparison."""
    b = deepcopy(s["front"]["battle"])
    a = b["active"]
    d = encounter.foe(a)
    b.update(phase="ABSORB",reason="",damage={a:s["reply_damage"],d:0},
             claims={a:deepcopy(claim),d:{}})
    encounter.balance(b)
    if b["points"][a]:
        b["points"][a] += s["raw_bonus"]
    return b


def _settle(s,claim,roll):
    front = s["front"]
    b = _balanced(s,claim)
    s["losses"] = deepcopy(b["losses"])
    # Changing strength never creates a participant. An actual shooting
    # loss leaves the transferred share uncertain, not automatically free.
    if s["raw_bonus"] and b["points"][b["active"]]:
        require(not any(n and k.startswith("0") for k,n in claim.items()),
                "UNRESOLVED_CF_TRANSFER_LOSS")
    if all(b["points"].values()):
        strength._Review.assault(b)
        encounter.close(b,roll)
    else:
        b.update(reason="UNRESOLVED_AK_EMPTY_CLOSE",phase="BLOCKED")
    phase,reason,r = ce._result(b,front["rules"],front["mode"],roll)
    s.update(phase=phase,reason=reason,report=r)


def apply(s,actor,op,args,roll,*,screened=False):
    require(type(screened) is bool,"CF_SCREEN")
    if s["phase"] in ("FIRE","ASSIGN","ABSORB"):
        ce.apply(s["front"],actor,op,args,roll)
        s.update(_derive(s["front"],s["mode"],s["ratio"],s["proof"],screened=screened))
        return
    require(any(canonical([op,args]) == canonical([x,y]) for x,y in choices(s,actor)),
            "CF_ORDER")

    def extra(n):
        face = roll(n)
        s["extra"].append(face)
        return face

    s["orders"].append([actor,op,deepcopy(args)])
    try:
        if op == "TRANSFER":
            _reply(s,args[0],extra)
        else:
            _settle(s,args[0],extra)
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED_"):
            raise
        s.update(phase="BLOCKED",reason=str(exc))


def observe(s,actor):
    out = ce.observe(s["front"],actor)
    out.update(phase=s["phase"],reason=s["reason"],result=s["report"].get("result",{}))
    if s["reason"] in ("UNRESOLVED_CF_BOTH","UNRESOLVED_CF_OTHER_TARGET"):
        out["reason"] = "UNRESOLVED_CF_SCOPE"
    if actor == s["front"]["battle"]["active"] and s["offer"]:
        out.update(available=s["offer"]["cap"],transfer=s["transfer"],damage=s["reply_damage"])
    elif actor != s["front"]["battle"]["active"] and s["report"].get("due"):
        out["due"] = s["report"]["due"]
    return out


def validate(s):
    try:
        ce.validate(s["front"])
        require(type(s["orders"]) is list and len(s["orders"]) <= 2
                and type(s["extra"]) is list,"CF_STATE")
        t = _derive(s["front"],s["mode"],s["ratio"],s["proof"])
        data = iter(s["extra"])

        def draw(n):
            v = next(data,None)
            require(integer(v,1) and v <= n,"CF_DRAW")
            return v

        for actor,op,args in s["orders"]:
            require(t["phase"] in ("REDIRECT","RETURN_LOSS"),"CF_WINDOW")
            apply(t,actor,op,args,draw)
        require(canonical(t) == canonical(s),"CF_LEDGER")
    except (IndexError,TypeError,AttributeError,KeyError) as exc:
        raise ValueError("CF_SHAPE") from exc


def validate_initial(s):
    ce.validate_initial(s["front"])
    validate(s)
