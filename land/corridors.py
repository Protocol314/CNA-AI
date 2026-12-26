"""CI. One-way, same-row cost trials over pre-checked land approaches."""
from fractions import Fraction
import json
import re

from . import junctions, passages, shoreline, terrain
from .kernel import SIDES, canonical, digest, require, token


name = "CI/corridors-v1"
empty_at_start = ("ways",)
_KINDS = ("line","recon","motor_recon","light_truck","motorcycle","engineer")
_MAP = {"origin","destination","obstacle","link"}


def compile_row(x, previous=None, a=None, b=None):
    """The host pins all readings. Results are abstract test strips with no coordinates."""
    require(type(x) is junctions.Junction and type(x.evidence) is bytes,"CI_PROOF")
    proof = json.loads(x.evidence)
    require(type(proof) is list and len(proof)==3 and x==junctions.inspect(*proof),"CI_READER")
    stamp = digest([proof,previous,a,b])
    if x.source == "OUTSIDE":
        require(previous is a is b is None,"CI_OUTSIDE")
        return dict(scope="OUTSIDE",legs=[],stamp=stamp)
    if not x.reason:
        require(previous is a is b is None,"CI_UNUSED")
        return dict(scope="BI",stamp=stamp,legs=[
            dict(origin=u,destination=v,obstacle="",link="")
            for u,v in zip(x.ground,x.ground[1:])])
    require(type(previous) is list and len(previous) == 2,"CI_BJ")
    sides = passages.segments(x,*previous)
    scan = any(s["reason"] for s in sides)
    require((scan and type(a) is type(b) is str) or (not scan and a is b is None),"CI_CH")
    legs,levels = [],[]
    for i,s in enumerate(sides):
        if s["reason"]:
            r = shoreline.inspect(x,previous,a,b,i)
            levels.append(r["basis"])
            if r["reason"] or r["basis"] in ("WATER","ABSENT"):
                continue
            obstacle,link = passages._KINDS[r["obstacle"]],r["link"]
        else:
            r = s
            levels.append("BJ")
            if scan:
                # Both strips cover the whole row. A newer contradiction can
                # block a through quote without rewriting the older BJ record.
                sites = ((0,1,2),(1,2,3))[i]
                if any(v[8+i] != r["symbol"] or any(v[j] not in "YP"
                        or v[4+j] != previous[0][j] for j in sites) for v in (a,b)):
                    levels.append("HOLD")
                    continue
                if any(v[j]=="P" for v in (a,b) for j in sites):
                    levels.append("SLOT")
            link = passages._SLOTS.get(r["symbol"],"")
            obstacle = "" if link else passages._KINDS[r["symbol"]]
        legs.append(dict(origin=r["origin"],destination=r["destination"],
                         obstacle=obstacle,link=link))
    level = next(k for k in ("HOLD","ABSENT","WATER","SLOT","PRINT","BJ") if k in levels)
    return dict(scope=level,legs=legs if len(legs)==len(sides) else [],stamp=stamp)


def _inputs(s):
    route = s["route"]
    require(type(route) is dict and route.keys() == {"scope","legs","stamp"}
            and token(route["stamp"]) and re.fullmatch("[a-f0-9]{64}",route["stamp"])
            and digest(route) == s["expected"],"CI_BINDING")
    require(s["side"] in SIDES and type(s["motor"]) is type(s["reverse"]) is type(s["slots"]) is bool
            and s["kind"] in _KINDS and s["mode"] in ("AGREE","NOTE","TEXT")
            and type(s["rules"]) is dict and type(s["ways"]) is list,"CI_INPUT")
    require(route["scope"] in ("BI","BJ","PRINT") or route["scope"] == "SLOT" and s["slots"],
            "UNRESOLVED_CI_CROSSING")
    segments = route["legs"]
    require(type(segments) is type(s["built"]) is list and 1<=len(segments)<=2
            and len(segments)==len(s["built"]),"CI_COUNT")
    for i,(row,built) in enumerate(zip(segments,s["built"],strict=True)):
        require(type(row) is dict and row.keys()==_MAP
                and row["origin"] in terrain.LAND and row["destination"] in terrain.LAND
                and (not i or segments[i-1]["destination"] == row["origin"])
                and row["link"] in ("","track","road")
                and row["obstacle"] in ("","ridge","up","down","cliff_up","cliff_down","wadi")
                and (type(built) is bool if row["link"]=="road" else built is None),
                "CI_ROUTE")
    require(len(s["ways"]) <= len(segments),"CI_LENGTH")


def _segment(s,i):
    path = s["route"]["legs"]
    j = len(path)-1-i if s["reverse"] else i
    edge = path[j]
    left,right,mark = edge["origin"],edge["destination"],edge["obstacle"]
    if s["reverse"]:
        left,right = right,left
        mark = {"up":"down","down":"up","cliff_up":"cliff_down",
                "cliff_down":"cliff_up"}.get(mark,mark)
    return left,right,mark,"track" if s["built"][j] is False else edge["link"]


def _quote(s,section,way):
    args = (s["side"],s["kind"],s["motor"],*section,way,"normal")
    rules = s["rules"]
    try:
        return terrain.quote(rules,*args)
    except ValueError as exc:
        if str(exc) != "UNRESOLVED_SALT_ROAD" or s["mode"] == "AGREE":
            raise
        require(s["mode"] == "TEXT","ILLEGAL_SALT")
        # Limit the alternate reading to this connected road. Re-run every
        # unrelated check, including destination and cliff restrictions.
        temporary = rules | dict(salt_allowed=[*rules["salt_allowed"],s["kind"]])
        return terrain.quote(temporary,*args)


def _compute(s):
    _inputs(s)
    spent = wear = Fraction()
    limit = terrain.number(s["limit"])
    for i in range(len(s["route"]["legs"])):
        section = _segment(s,i)
        valid,denied = {},{}
        for way in (["",section[-1]] if section[-1] else [""]):
            try:
                cp,bp = _quote(s,section,way)
            except ValueError as exc:
                if not str(exc).startswith("ILLEGAL_") and str(exc) != "UNRESOLVED_SALT_ROAD":
                    raise
                denied[way] = str(exc)
                continue
            if spent + cp > limit:
                denied[way] = "CP_LIMIT"
            else:
                valid[way] = [str(cp),str(bp)]
        if i == len(s["ways"]):
            return dict(phase="NEXT" if valid else "BLOCKED",available=valid,denied=denied,
                        spent=str(spent),wear=str(wear))
        w = s["ways"][i]
        require(type(w) is str and w in valid,"CI_CHOICE")
        cp,bp = valid[w]
        spent += Fraction(cp)
        wear += Fraction(bp)
    return dict(phase="DONE",available={},denied={},spent=str(spent),wear=str(wear))


def opening(route,*,expected,rules,side,mode,built,reverse,motor,limit,kind="line",slots=False):
    s = dict(route=route,expected=expected,rules=rules,side=side,mode=mode,built=built,
             reverse=reverse,motor=motor,limit=limit,kind=kind,slots=slots,ways=[])
    state = s | _compute(s)
    validate_initial(state)
    return state


def validate_initial(s):
    # Check the far side too, before offering any step to the actor.
    require(not s["ways"],"CI_ROOT")
    for i in range(len(s["route"]["legs"])):
        section = _segment(s,i)
        for way in (["",section[-1]] if section[-1] else [""]):
            try:
                _quote(s,section,way)
            except ValueError as exc:
                if not str(exc).startswith("ILLEGAL_") and str(exc) != "UNRESOLVED_SALT_ROAD":
                    raise


def validate(s):
    require(type(s) is dict and s.keys() == {
        "route","expected","rules","side","mode","built","reverse","motor",
        "limit","kind","slots","ways","phase","available","denied","spent","wear"
    },"CI_STATE")
    expected = _compute(s)
    require(all(canonical(s[k]) == canonical(v) for k,v in expected.items()),"CI_STATE")


def choices(s,actor):
    if actor == s["side"]:
        for way in sorted(s["available"]):
            yield "CROSS",[way]


def observe(s,actor):
    if actor != s["side"]:
        return {}
    return dict(phase=s["phase"],spent=s["spent"],wear=s["wear"],
                steps=len(s["ways"]),available=s["available"])


def apply(s,actor,op,args,roll):
    s["ways"].append(args[0])
    s.update(_compute(s))
