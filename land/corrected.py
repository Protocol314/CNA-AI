"""CG. A single privately approved correction with no replacement draws."""
from copy import deepcopy
from dataclasses import asdict

from . import assault_balance as ce, editions, encounter, redirect
from .kernel import canonical, digest, require

name = "CG/interval-v1"
_ID = "SEP-034-1"
_OVERLAP = "UNRESOLVED_CRT_OVERLAP"


def verify(t,cert,*,expected):
    """The host pins the entire certificate from an independent registry."""
    try:
        require(type(cert) is dict and cert.keys() == {"edition","table","status","strict"}
                and digest(cert) == expected and cert["table"] == digest(t)
                and cert["status"] == "APPLIED_PRIVATE" and cert["strict"] is False,
                "CG_CERTIFICATE")
        data = cert["edition"]
        checked = editions.compare(data,expected=digest(data))
        f = data["fix"]
        a,b = f["before"],f["after"]
        change = t["correction"]
        n = change["column"]
        key = "defend/"+str(n)
        require(f["id"] == change["id"] == _ID and f["row"] == key
                and set(data["rows"]) == {key} and data["faces"] == len(t["prisoners"])
                and all(type(change[k]) is int for k in ("column","printed","corrected","loss"))
                and [change["printed"],change["corrected"],change["loss"]] == [a[0],b[0],b[2]]
                and checked["changed"] == checked["printed"]["overlap"]
                and not checked["local"]["overlap"] and not checked["local"]["missing"],
                "CG_INTERVAL")
        col, = [x for x in t["columns"] if x["lo"] == n]
        require(col["hi"] == n and t["loss"].count(b[2]) == 1 and
                col["defend"][t["loss"].index(b[2])] == b[1],"CG_COLUMN")
        for code in editions._rolls(data["faces"]):
            dice = divmod(code,10)
            want = editions.lookup(checked["local"],key,list(dice))
            actual = encounter.clash["_loss"](col,"defend",dice,t,True)
            require(actual == want,"CG_VALUES")
            try:
                prior = encounter.clash["_loss"](col,"defend",dice,t,False)
            except ValueError as exc:
                require(str(exc) == _OVERLAP and [key,code] in checked["changed"],"CG_CONFLICT")
            else:
                require(prior == want and [key,code] not in checked["changed"],"CG_CHANGED")
        return checked
    except (TypeError,IndexError,AttributeError,KeyError) as exc:
        raise ValueError("CG_SOURCE") from exc


def _original(s):
    """Recover the relevant pre-CRT strength and ordered rolls, never a new die."""
    front = s["front"]
    if s["offer"]:
        actor,op,args = s["orders"][-1]
        require(actor == front["battle"]["active"] and op == "ABSORB","CG_CLAIM")
        b = redirect._balanced(s,args[0])
        stream = s["extra"]
    else:
        b = front["battle"]
        stream = front["extra"] or b["rolls"]
    a = b["active"]
    d = encounter.foe(a)
    t = b["tables"]["close"]
    if all(b["points"].values()):
        diff = asdict(encounter.clash["calculate"](b["points"][a],b["points"][d],
                                                 "battalion","battalion",t))
        r = ce._census(b)
        ce._quote(b,front["rules"],r)
        r.update(case="ASSAULT",diff=diff)
    else:
        # A zero-defense column can only come from the pinned comparison.
        require(s["report"].get("case") == "ALL_PINNED","CG_ZERO")
        r = deepcopy(s["report"])
    require(len(stream) >= 4,"CG_DICE")
    return r,stream[-4:]


def _derive(s,cert,expected,profile):
    require(profile in ("PRINTED","LOCAL"),"CG_PROFILE")
    b = s["front"]["battle"]
    t = b["tables"]["close"]
    check = verify(t,cert,expected=expected)
    out = dict(prior=s,cert=cert,expected=expected,profile=profile,
               seal=digest([s["seal"],profile,expected]),phase=s["phase"],reason=s["reason"],
               report=deepcopy(s["report"]),application={})
    if s["reason"] != _OVERLAP or profile != "LOCAL":
        return out
    r,dice = _original(s)
    i = r["diff"]["column"]
    label = "defend/"+str(t["columns"][i]["lo"])
    x,y = tuple(dice[:2]),tuple(dice[2:])
    require([label,10*y[0]+y[1]] in check["changed"],"CG_CELL")
    result = asdict(encounter.clash["read"](i,x,y,t,corrected=True))
    require(result["loss_d"] == editions.lookup(check["local"],label,list(y)),"CG_LOSS")
    r["result"] = result
    out.update(phase="DONE",reason="",report=r,
               application=dict(id=_ID,prior=_OVERLAP,dice=dice,column=i))
    return out


def opening(initial,*,cert,expected,profile):
    redirect.validate_initial(initial)
    return _derive(deepcopy(initial),deepcopy(cert),expected,profile)


def validate(s):
    try:
        redirect.validate(s["prior"])
        wanted = _derive(s["prior"],s["cert"],s["expected"],s["profile"])
        require(canonical(wanted) == canonical(s),"CG_STATE")
    except (AttributeError,KeyError,IndexError,TypeError) as exc:
        raise ValueError("CG_RECORD") from exc


def validate_initial(s):
    redirect.validate_initial(s["prior"])
    validate(s)


def choices(s,actor):
    if s["phase"] not in ("DONE","BLOCKED"):
        yield from redirect.choices(s["prior"],actor)


def observe(s,actor):
    out = redirect.observe(s["prior"],actor)
    if s["application"]:
        out.update(phase=s["phase"],reason="",result=deepcopy(s["report"]["result"]))
    return out


def apply(s,actor,op,args,roll):
    redirect.apply(s["prior"],actor,op,args,roll)
    s.update(_derive(s["prior"],s["cert"],s["expected"],s["profile"]))
