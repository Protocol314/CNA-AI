"""BN. Time-specific reviews of one special HQ and a fixed battalion roster."""
from collections import Counter
from copy import deepcopy
import re

from .kernel import digest, integer, require, token
from .schedule import _date, _ids


_CLASSES = ("tank","gun","recce","infantry")
_FIELDS = {"physical","kind","side","level","site","assigned","attached"}


def _verify(v):
    require(type(v) is dict and set(v) == {"base","physical","site","chart","assigned","units",
            "shift","dissolve","proof"} and all(token(v[k]) for k in ("base","physical","site","proof"))
            and re.fullmatch("[0-9a-f]{64}",v["proof"]) and type(v["units"]) is dict
            and v["base"] not in v["units"],"BN_SOURCE")
    _date(v["shift"])
    _date(v["dissolve"])
    require(type(v["chart"]) is list and len(v["chart"]) == 2,"BN_CHART")
    for i,c in enumerate(v["chart"]):
        require(type(c) is list and len(c) == len(_CLASSES)+2 and integer(c[0],1)
                and c[0] == v["shift"][0]+i and integer(c[1])
                and all(n is None or integer(n) for n in c[2:]), "BN_LIMIT")
    require(v["dissolve"][0] >= v["chart"][1][0],"BN_DATES")
    base = v["base"]
    faces,assigned = {v["physical"]},set()
    for k,u in v["units"].items():
        require(token(k) and type(u) is dict and set(u) == _FIELDS and token(u["physical"])
                and u["physical"] not in faces and token(u["site"]) and u["side"] == "CW"
                and u["level"] == "battalion" and u["kind"] in _CLASSES+("other",)
                and all(u[r] is None or token(u[r]) and u[r] not in v["units"]
                        for r in ("assigned","attached"))
                and (u["attached"] != base or u["site"] == v["site"]), "BN_UNIT")
        faces.add(u["physical"])
        if u["assigned"] == base:
            require(u["kind"] == "infantry", "BN_CLASS")
            assigned.add(k)
    require(_ids(v["assigned"]) == assigned and len(assigned) == 2,"BN_PAIR")


def _excess(c,counts):
    faults = [k for k,cap in zip(_CLASSES,c[2:],strict=True) if cap is not None and counts[k] > cap]
    if counts.total() > c[1]:
        faults.append("total")
    return faults


def project(v, at, *, assault, expected):
    """Window 0 precedes the organization boundary and 1 includes it.

    assault is the host's confirmation of a close assault against this HQ
    in this OS. A true voluntary flag only lifts this HQ-specific restriction.
    """
    require(digest(v) == expected,"BN_MANIFEST")
    _verify(v)
    require(type(at) is list and len(at) == 3 and integer(at[2]) and at[2] <= 1
            and type(assault) is bool, "BN_WINDOW")
    now = at[:2]
    _date(now)
    units,base = deepcopy(v["units"]),v["base"]
    attached = sorted(k for k,u in units.items() if u["attached"] == base)
    assigned = sorted(v["assigned"])
    detached,held,findings = [],[],[]
    cap = "INACTIVE"
    mobile = now >= v["shift"]
    retired = at >= v["dissolve"]+[1]
    if retired:
        if at == v["dissolve"]+[1]:
            detached = attached
        for uid in attached:
            units[uid]["attached"] = None
        for uid in assigned:
            units[uid]["assigned"] = None
        held,attached,assigned = assigned,[],[]
    extras = sorted(set(attached)-set(assigned))
    if not retired:
        counts = Counter(units[uid]["kind"] for uid in extras)
        if now[0] <= v["chart"][0][0]:
            findings.append(_excess(v["chart"][0],counts))
        if mobile:
            findings.append(_excess(v["chart"][1],counts))
        cap = "EXCESS" if all(findings) else "UNRESOLVED" if any(findings) else "WITHIN"
    return dict(mode="RETIRED" if retired else "MOBILE" if mobile else "GARRISON",
                voluntary=not retired and (mobile or assault),capacity=cap,findings=findings,
                assigned=assigned,attached=attached,detached=detached,extras=extras,held=held,
                survivors=units,independent=[],approved=False)
