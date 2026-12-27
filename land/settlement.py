"""DI. Host-only comparison of independent DEV ledgers at the final GT.

The caller must pin the entire experiment before audit. No common outcome is
evidence of reachable positions, real supply, a single campaign or eligibility.
"""
from copy import deepcopy
import json

from . import absence, axis_pool, cw_pool, end_roster, engine, victory
from .kernel import canonical, digest, require, token

_FIELDS = end_roster._FIELDS-{"production"}
_POLICIES = ("SENT","LANDED")


def _groups(x):
    return type(x) is dict and x and all(token(k) for k in x)


def _check_dates(cp,calendar):
    dates = cp["start"]["plan"]["dates"]
    require([[12*y+month,w] for y,month,w in dates]==calendar,"DI_CALENDAR")


def _account(cp,side,calendar):
    if cp is None:
        return {},"UNRESOLVED_DI_"+side+"_MISSING"
    domain = axis_pool if side=="AX" else cw_pool
    require(type(cp) is dict and cp.get("domain")==domain.name,"DI_PACKAGE")
    pin = digest(cp)
    try:
        if side=="AX":
            pairs = {p:axis_pool.release(cp,expected=pin,loss=p) for p in _POLICIES}
        else:
            r = cw_pool.release(cp,expected=pin)
            pairs = dict.fromkeys(_POLICIES,r)
    except ValueError as exc:
        if str(exc) not in ("DG_INCOMPLETE","DH_INCOMPLETE"):
            raise
        state = engine.restore(cp,expected=pin).state
        _check_dates(cp,calendar)
        return {},state["reason"] or "UNRESOLVED_DI_"+side+"_INCOMPLETE"
    _check_dates(cp,calendar)
    if side=="CW":
        plan = cp["start"]["plan"]
        if set(map(int,plan["plans"]))!=set(range(1,112-plan["lag"])):
            return {},"UNRESOLVED_DI_CW_COVERAGE"
    for r in pairs.values():
        require(r["proof"]==pin and not r["strict"] and not r["ranked"]
                and all(v[0]==side for v in r["pools"].values())
                and victory._production(r["pools"])[side]==r["points"],"DI_RECONCILE")
    return pairs,""


def _merge(a,b):
    pools = {}
    for side,r in (("AX",a),("CW",b)):
        for key,row in r["pools"].items():
            uid = digest([side,key])
            require(uid not in pools,"DI_CLASH")
            pools[uid]=row
    require(victory._production(pools)=={"AX":a["points"],"CW":b["points"]},"DI_POINTS")
    return pools


def _issues(report,*,complete=True):
    reasons = set()
    if report["excluded"]:
        reasons.add("UNRESOLVED_DI_ROSTER")
    for name in ("SCHEDULE","NOTE"):
        r = report[name]
        if "blocked" in r:
            reasons.add(r["blocked"])
        elif "elapsed" in r:
            if r["elapsed"]!=r["whole"]:
                reasons.add("UNRESOLVED_DI_WEEKS")
            if any(r[p]["basis"]!="D16" for p in ("elapsed","whole")):
                reasons.add("UNRESOLVED_DI_RATIO")
    if complete and not reasons and report["common"] is None:
        reasons.add("UNRESOLVED_DI_SCHEDULE")
    return reasons


def _compare(v,pools):
    data = v|dict(production=pools)
    return end_roster.compare(data,expected=digest(data))


def _one(v,ax,cw,issues):
    try:
        automatic = victory.automatic(v["config"],v["units"],[111,3],held=v["held"],turn_end=True)
    except ValueError as exc:
        if str(exc)!="UNRESOLVED_BB_SIMULTANEOUS":
            raise
        automatic = None
        issues = {str(exc)}
    if not automatic and "UNRESOLVED_BB_SIMULTANEOUS" not in issues:
        try:
            victory._location(v["config"],v["units"])
        except ValueError as exc:
            if str(exc) not in ("UNRESOLVED_BB_LOCATION","UNRESOLVED_BB_SUPPLIES"):
                raise
            issues.add(str(exc))
    common = None
    if automatic:
        report = _compare(v,{})
        reports = {"AUTO":report}
        issues = _issues(report)
        if not issues:
            require(automatic==report["common"],"DI_PRIORITY")
            common = automatic
    elif issues:
        census = end_roster.census(v,expected=digest(v))
        issues.update(_issues(census,complete=False))
        if "UNRESOLVED_BB_SIMULTANEOUS" not in issues:
            if ax and ax["SENT"]["points"]!=ax["LANDED"]["points"]:
                issues.add("UNRESOLVED_DG_USAGE")
            if any(census[k].get("checked") for k in ("SCHEDULE","NOTE")):
                _,_,values = absence._credits(v["config"],v["calendar"],v["orders"])
                if values[0]!=values[1]:
                    issues.add("UNRESOLVED_DI_WEEKS")
        reports = {}
    else:
        reports = {p:_compare(v,_merge(ax[p],cw[p])) for p in _POLICIES}
        for report in reports.values():
            issues.update(_issues(report))
        if ax["SENT"]["points"]!=ax["LANDED"]["points"]:
            issues.add("UNRESOLVED_DG_USAGE")
        if not issues:
            a,b = [reports[p]["common"] for p in _POLICIES]
            require(a is not None and a==b,"DI_COMMON")
            common = deepcopy(a)
    status = "UNRESOLVED" if issues else "AUTOMATIC" if automatic else "CONDITIONAL"
    return dict(reasons=sorted(issues),reports=reports,common=common,status=status)


def audit(v,*,expected):
    require(digest(v)==expected,"DI_PIN")
    v = json.loads(canonical(v))
    require(type(v) is dict and v.keys()=={"axis","cw","cases"}
            and _groups(v["axis"]) and _groups(v["cases"])
            and all(type(c) is dict and c.keys()==_FIELDS for c in v["cases"].values()),"DI_SPEC")
    try:
        calendar = next(iter(v["cases"].values()))["calendar"]
        victory._calendar(calendar)
        require(calendar and all(w<=4 for _,w in calendar) and all(canonical(c["calendar"])
                ==canonical(calendar) for c in v["cases"].values()),"DI_CALENDAR")
        cw,missing = _account(v["cw"],"CW",calendar)
        results = {}
        for k,cp in v["axis"].items():
            ax,unavailable = _account(cp,"AX",calendar)
            results[k]={name:_one(c,ax,cw,{missing,unavailable}-{""})
                        for name,c in v["cases"].items()}
        return dict(proof=expected,results=results,strict=False,ranked=False)
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError("DI_INPUT") from exc
