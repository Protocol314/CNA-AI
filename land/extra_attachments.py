"""DT. Test a dated attachment forest independently of the assignment chart."""
from collections import defaultdict

from . import hierarchy,initial
from .kernel import SIDES,digest,integer,require,token

_ROLES=("gun","artillery","infantry","tank","recce","heavy","other")
_BIG=("division","brigade")


def _table(r):
    require(type(r) is dict and r.keys()=={"side","level","periods"} and r["side"] in SIDES
            and r["level"] in (*_BIG,"battalion") and type(r["periods"]) is list and r["periods"],
            "DT_RULE")
    end=0
    for p in r["periods"]:
        require(type(p) is dict and p.keys()=={"start","stop","options"}
                and integer(p["start"],1) and integer(p["stop"],1)
                and end<p["start"]<=p["stop"]<=111 and type(p["options"]) is list and p["options"],
                "DT_PERIOD")
        end=p["stop"]
        for q in p["options"]:
            require(type(q) is dict and q.keys()=={"total","brigades","only","limits"}
                    and integer(q["total"]) and integer(q["brigades"])
                    and (r["level"]=="division" or q["brigades"]==0)
                    and q["only"] in (*_ROLES,None) and type(q["limits"]) is dict
                    and all(k in _ROLES and integer(n) for k,n in q["limits"].items()),"DT_LIMIT")


def _check(v):
    require(type(v) is dict and v.keys()=={"at","proof","rules","free","ratio","units","replacements","historical"}
            and initial._hash(v["proof"]) and type(v["at"]) is list and len(v["at"])==2
            and all(integer(i,1) for i in v["at"]) and v["at"][0]<=111 and v["at"][1]<=3
            and type(v["rules"]) is dict and v["units"] and integer(v["free"])
            and integer(v["ratio"],1) and type(v["replacements"]) is list and type(v["historical"]) is list,"DT_INPUT")
    units,rules=v["units"],v["rules"]
    hierarchy.validate(units)
    for code,r in rules.items():
        require(token(code),"DT_CODE")
        _table(r)
    faces=set()
    for u in units.values():
        require(u.keys()=={"physical","side","at","level","role","shell","assigned","attached","code"}
                and token(u["physical"]) and u["physical"] not in faces
                and (type(u["shell"]) is bool or u["shell"] is None)
                and ((u["role"]=="head" if u["level"] in _BIG else u["role"] in (*_ROLES,None))
                     or u["level"]=="brigade" and u["role"]=="single" and u["code"] is None),
                "DT_UNIT")
        faces.add(u["physical"])
        code=u["code"]
        if code is not None:
            require(token(code) and code in rules and all(rules[code][k]==u[k] for k in ("side","level")),
                    "DT_PROFILE")
    require(all(p is None or units[p]["role"]!="single" for u in units.values()
                for p in (u["attached"],u["assigned"])),"DT_SINGLE")
    # The caller authenticates each referenced chart line or vacancy record.
    # Bind it once to the date and the actual child, parent and physical pair.
    receipts={v["proof"]}
    def read(row):
        require(type(row) is list and len(row)==4 and all(token(i) and i in units for i in row[:2])
                and initial._hash(row[2]) and row[2] not in receipts,"DT_RECEIPT")
        k,p,receipt,seal=row
        require(seal==digest([v["proof"],v["at"],k,p,receipt,units[k],units[p]]),"DT_SUBJECT")
        receipts.add(receipt)
        return k,p

    exceptions={(k,u["assigned"]) for k,u in units.items() if u["assigned"] is not None
                and units[u["assigned"]]["level"]=="battalion"}
    require(len(v["historical"])==len(exceptions)
            and {read(row) for row in v["historical"]}==exceptions,"UNRESOLVED_DT_ASSIGNMENT")
    substitutes=set()
    for row in v["replacements"]:
        k,p=read(row)
        require(k not in substitutes and units[k]["attached"]==p and units[k]["assigned"]!=p
                and units[p]["role"]=="head","DT_REPLACEMENT")
        substitutes.add(k)
    return substitutes


def _extras(units,subs):
    """A substitute is still responsible for its own attached units."""
    children=defaultdict(list)
    parents={u["attached"] for u in units.values()}
    for k,u in units.items():
        if u["attached"] is not None and k not in subs:
            children[u["attached"]].append(k)
    def collect(p):
        for k in children[p]:
            if units[k]["assigned"]!=p:
                yield k
            yield from collect(k)
    return {p:sorted(collect(p)) for p,u in sorted(units.items())
            if u["code"] is not None or p in parents or u["role"]=="head"}


def _is(role,kind):
    return role==kind or kind=="gun" and role=="artillery"


def _fits(choices,extras,ratio,free,scale):
    brigades=sum(x["level"]=="brigade" for x in extras)
    small=[x for x in extras if x["level"]!="brigade"]
    companies=sum(x["level"]=="company" for x in small)
    total=(len(small)-companies)*ratio+max(0,companies-free)
    for q in choices:
        if brigades>q["brigades"] or total>q["total"]*ratio:
            continue
        if q["only"] and any(not _is(x["role"],q["only"]) for x in small):
            continue
        if all(sum(1 if x["level"]=="company" else scale for x in small if _is(x["role"],k))
               <=limit*scale for k,limit in q["limits"].items()):
            return True
    return False


def _inspect(v,host,keys):
    u=v["units"][host]
    result=dict(extras=keys,pieces=None,equivalents=None)
    if u["code"] is None:
        return dict(result,status="NO_TABLE")
    p=next((r for r in v["rules"][u["code"]]["periods"]
            if r["start"]<=v["at"][0]<=r["stop"]),None)
    if p is None:
        return dict(result,status="NO_PERIOD")
    extras=[v["units"][k] for k in keys]
    if any(x["shell"] is not False or x["role"] is None for x in extras):
        return dict(result,status="UNRATED")
    ratio,free=(v["ratio"],v["free"]) if u["level"] in _BIG else (1,0)
    a,b=(_fits(p["options"],extras,ratio,free,s) for s in (1,ratio))
    return dict(extras=keys,pieces=a,equivalents=b,
                status="DISPUTED" if a!=b else "FIT" if a else "OVER")


def audit(v,*,expected):
    """Report structural limits only. Readiness and cost are separate checks."""
    require(digest(v)==expected,"DT_PIN")
    subs=_check(v)
    groups=_extras(v["units"],subs)
    reports={k:_inspect(v,k,keys) for k,keys in groups.items()}
    return dict(reports=reports,proof=expected,seal=digest(reports),
                strict="UNRESOLVED",activated=False)
