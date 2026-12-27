"""DM. Host-only reconciliation of initial strengths before selecting characteristics."""
from copy import deepcopy
import re

from . import initial,schedule
from .kernel import SIDES,digest,integer,require,token


_MODES = {"SINGLE","MIXED","CHOICE","NAME","RADIUS","REGION","SPLIT"}
_LOT = re.compile(r"([1-9][0-9]*)(?:\(([1-9][0-9]*)\))?x([A-Z0-9]+(?:[./][A-Z0-9]+)*)")


def _location(x):
    return (type(x) is list and len(x)==4 and token(x[0])
            and all(integer(i,1) for i in x[1:]))


def _index(v):
    require(type(v) is dict and v.keys()=={"proof","readers","units","by_row","by_face"}
            and type(v["readers"]) is list and len(v["readers"])==2
            and all(initial._hash(p) for p in v["readers"]) and v["readers"][0]!=v["readers"][1]
            and initial._hash(v["proof"]) and type(v["units"]) is dict and v["units"]
            and type(v["by_row"]) is dict and type(v["by_face"]) is dict,"DM_SOURCE")
    locators,primary,by_row,by_face = set(),set(),{},{}
    for k,u in sorted(v["units"].items()):
        require(token(k) and type(u) is dict and u.keys()=={"side","oa","physical","locator",
                "aliases","mode","proof","at","review","prior"} and u["side"] in SIDES
                and token(u["mode"]) and u["mode"] in _MODES and type(u["review"]) is bool
                and initial._hash(u["proof"]) and _location(u["locator"]),"DM_UNIT")
        schedule._date(u["at"])
        schedule._ids(u["prior"])
        aliases = schedule._ids(u["aliases"])
        face,key,location = u["physical"],u["oa"],tuple(u["locator"])
        require(token(face) and token(key) and face not in by_face and key not in aliases
                and location not in locators and not (aliases|{key}) & by_row.keys(),"DM_UNIQUE")
        locators.add(location)
        primary.add(key)
        by_face[face] = k
        for name in sorted(aliases|{key}):
            by_row[name] = k
    require(primary==v["by_row"].keys() and by_face.keys()==v["by_face"].keys(),"DM_ROSTER")
    return by_row,by_face


def _strength(label):
    require(token(label),"DM_STRENGTH")
    if label in ("-","N","?"):
        return {"-":"BLANK","N":"NORMAL","?":"UNKNOWN"}[label],None,[]
    if re.fullmatch("[UO][1-9][0-9]*",label):
        return ("UNDER" if label[0]=="U" else "OVER"),int(label[1:]),[]
    lots,types = [],set()
    for lot in label.split("+"):
        match = _LOT.fullmatch(lot)
        require(match,"DM_LOAD")
        amount,limited,model = match.groups()
        n = int(amount)
        require(model not in types and (limited is None or int(limited)<=n),"DM_WEAPON")
        types.add(model)
        lots.append([model,n,None if limited is None else int(limited)])
    return "EXPLICIT",sum(lot[1] for lot in lots),lots


def _read(slot,location):
    require(type(slot) is dict and slot.keys()=={"locator","reading"}
            and _location(slot["locator"]) and slot["locator"]==location,"DM_LOCATOR")
    r = slot["reading"]
    require(type(r) is dict and r.keys()=={"strength","code","entry","basic"} and token(r["code"])
            and re.fullmatch("[a-zA-Z]+|[0-9]+|[-?]",r["code"]) and type(r["basic"]) is int
            and (r["entry"] is None or type(r["entry"]) is int),"DM_READING")
    kind,toe,lots = _strength(r["strength"])
    issues = []
    if kind in ("BLANK","UNKNOWN"):
        issues.append(kind)
    if not (r["code"].islower() or r["code"]=="-" and kind=="BLANK"):
        issues.append("CODE")
    morale = [r["basic"],r["basic"] if r["entry"] is None else r["entry"]]
    return dict(kind=kind,toe=toe,lots=lots,morale=morale,code=r["code"],issues=issues)


def review(v,*,expected):
    """Map evidence both ways. No roster entry is activated by this review."""
    require(digest(v)==expected,"DM_MANIFEST")
    by_row,by_face = _index(v)
    units,disputed = {},{}
    for k,u in sorted(v["units"].items()):
        a,b = v["by_row"][u["oa"]],v["by_face"][u["physical"]]
        require(a is not b,"DM_SAME_SLOT")
        body = _read(a,u["locator"])
        _read(b,u["locator"])
        require(a["reading"] is not b["reading"],"DM_SAME_READING")
        diff = sorted(n for n,x in a["reading"].items() if x!=b["reading"][n])
        if diff:
            disputed[k] = diff
            body = dict(kind="CONFLICT",toe=None,lots=[],morale=None,code=None,issues=["CONFLICT"])
        issues = body["issues"]
        if u["at"]!=[1,1]:
            issues.append("DATE")
        if u["review"]:
            issues.append("REVIEW")
        if u["mode"]=="SPLIT":
            issues.append("SPLIT")
        item = body|dict(source=deepcopy(u),activated=False,subject=k,evidence=expected,
                         printing=None if diff else deepcopy(a["reading"]))
        units[k] = item|dict(receipt=digest(item))
    return dict(evidence=expected,units=units,by_row=by_row,by_face=by_face,
                disputed=disputed,strict="UNRESOLVED",activated=False)


def compare(u,limit):
    """Compare a reviewed quantity to a separately verified characteristic.

    Excess is retained. This measures headroom and never issues replacements.
    """
    require(integer(limit,1) and type(u) is dict and initial._hash(u.get("evidence"))
            and u.get("receipt")==digest({k:v for k,v in u.items() if k!="receipt"})
            and type(u.get("source")) is dict and u.get("kind") in
            ("NORMAL","UNDER","OVER","EXPLICIT") and not {"CODE","CONFLICT"}.intersection(
                schedule._ids(u.get("issues"))),"UNRESOLVED_DM_CHARACTERISTIC")
    loc = u["source"].get("locator")
    origin = _read(dict(locator=loc,reading=u.get("printing")),loc)
    require(not origin["issues"] and all(digest(u.get(k))==digest(v) for k,v in origin.items()
            if k!="issues"),"DM_CHANGED")
    kind = u["kind"]
    n = limit if kind=="NORMAL" else u.get("toe")
    require(integer(n,1) and (kind!="UNDER" or n<limit)
            and (kind!="OVER" or n>limit),"UNRESOLVED_DM_LABEL")
    return dict(toe=n,room=max(0,limit-n),excess=max(0,n-limit))
