"""DN. National characteristics before applying any assigned weapon systems."""
import re

from . import arrival_strength as dm,initial
from .kernel import canonical,digest,integer,require,token

_ROLES = ("HQ","TKB","IND","INB","INC","ARB","ARC","ATB","ATC","AAB","AAC",
          "LAB","HAB","REB","REC","ENB","CO")
_RATINGS = ("air","barrage","anti","vulnerability","armor","attack","defense")
_MARKS = {"IT":("","*","+"),"CW":("","*","+"),"DE":("","†","**","+","+‡")}


def _ratings(fields):
    close = fields[-1]
    pair = [close,close] if close in ("-","*","?") else close.split("/")
    require(len(pair)==2,"DN_CLOSE")
    ratings,conditional,unknown = {},[],[]
    for key,x in zip(_RATINGS,fields[:-1]+pair,strict=True):
        if x in ("-","?","*"):
            ratings[key]=None
            if x!="-":
                unknown.append(key)
            continue
        require(re.fullmatch(r"\(?[0-9]+\)?",x) and x.startswith("(")==x.endswith(")"),"DN_RATING")
        if x.startswith("("):
            conditional.append(key)
        ratings[key]=int(x.strip("()"))
    return ratings,conditional,unknown


def _ceiling(nation,role,raw,legend):
    slots = {}
    if legend!="-":
        for item in legend.split("+"):
            match = re.fullmatch("(TK|RE|AR|AA|LA|HA|EX|AT|PA|FX)(0|[1-9][0-9]*)",item)
            require(match and match[1] not in slots and (match[1]=="FX")==(match[2]=="0"),"DN_SLOT")
            slots[match[1]]=int(match[2])
    placed = "FX" in slots
    if placed:
        slots.pop("FX")
    limited,foreign = raw.startswith("("),raw.endswith("†")
    if placed:
        require(nation=="IT" and role=="ARC" and slots.keys()=={"AA"}
                and raw==str(slots["AA"])+"AA","DN_PLACED")
        maximum=None
    elif raw=="-":
        require(role=="HQ" and not slots,"DN_NO_LIMIT")
        maximum=None
    elif "+" in raw:
        require(nation=="IT" and role=="ARB" and slots.keys()=={"AR","EX"}
                and raw==str(slots["AR"])+"+"+str(slots["EX"]),"DN_AA_MIX")
        maximum=sum(slots.values())
    else:
        require(re.fullmatch(r"[1-9][0-9]*†?|\([1-9][0-9]*\)",raw)
                and (not foreign or nation=="CW" and role=="TKB" and slots.keys()=={"TK"}),
                "DN_CEILING")
        maximum=int(raw.strip("()†"))
        if "PA" in slots:
            require(nation=="DE" and role=="INB" and slots.keys()=={"PA"}
                    and slots["PA"]<=maximum,"DN_PARA")
        elif slots:
            require(sum(slots.values())==maximum and "EX" not in slots,"DN_TOTAL")
    return dict(maximum=maximum,slots=slots,emplaced=placed,foreign_cap=foreign,
                reserve_weapons=limited and bool(slots),parenthesized=limited)


def _profile(nation,r):
    require(type(r) is list and len(r)==11 and all(token(x) for x in r),"DN_ENTRY")
    role,key,speed,*fields,cap,pools = r
    require(role in _ROLES and re.fullmatch(r"(?:[a-z]{1,3}|[0-9]+)\*?",key)
            and (not key.endswith("*") or nation=="DE" and role=="HQ"),"DN_CODE")
    speed_match = re.fullmatch(r"(0|[1-9][0-9]*)([^0-9]*)",speed)
    require(speed_match and speed_match[2] in _MARKS[nation],"DN_SPEED")
    value,mark = speed_match.groups()
    ratings,conditional,unknown = _ratings(fields)
    caps = _ceiling(nation,role,cap,pools)
    require((value=="0")==caps["emplaced"] and (mark!="+‡" or ratings["armor"] is not None),
            "DN_MOVEMENT")
    return caps|dict(nation=nation,role=role,code=key.rstrip("*"),cpa=int(value),mark=mark,
        motor="+" in mark,halftrack="‡" in mark,fixed=mark in ("*","**"),
        augmentation=key.endswith("*"),ratings=ratings,conditional=conditional,
        ambiguous=bool(unknown or mark=="†"),unknown=unknown,printed=r.copy())


def catalog(v,*,expected):
    require(digest(v)==expected and type(v) is dict and v.keys()=={"readers","first","second"}
            and type(v["readers"]) is list and len(v["readers"])==2
            and all(initial._hash(x) for x in v["readers"]) and v["readers"][0]!=v["readers"][1]
            and type(v["first"]) is dict and v["first"] and v["first"].keys()<=_MARKS.keys()
            and v["first"] is not v["second"] and canonical(v["first"])==canonical(v["second"]),
            "DN_MANIFEST")
    index = {}
    for nation,rows in v["first"].items():
        other = v["second"][nation]
        require(type(rows) is list and rows and rows is not other
                and all(a is not b for a,b in zip(rows,other,strict=True)),"DN_TABLE")
        dst = index[nation] = {}
        for raw in rows:
            r = _profile(nation,raw)
            require(r["code"] not in dst,"DN_DUPLICATE")
            dst[r["code"]] = r
    return dict(index=index,proof=expected,seal=digest(index),strict="UNRESOLVED")


def pace(a,b,speeds):
    """Compare base and assigned CPA in the two printings, before transport.

    The undefined dagger retains both readings even if it occurs twice.
    A shared operational value does not settle the textual disagreement.
    """
    require(type(speeds) is list and all(integer(n) for n in speeds),"DN_SPEEDS")
    for p in (a,b):
        require(type(p) is dict and token(p.get("nation")) and p["nation"] in _MARKS
                and canonical(_profile(p["nation"],p.get("printed")))==canonical(p),"DN_PROFILE")
    require(all(a[k]==b[k] for k in a if k not in ("mark","printed","fixed","ambiguous"))
            and (a["mark"]==b["mark"] or {a["mark"],b["mark"]}=={"†","**"}),"DN_VARIANT")
    base = a["cpa"]
    normal = min([base,*speeds])
    values = set()
    for profile in (a,b):
        values.add(base if profile["fixed"] else normal)
        if profile["mark"]=="†":
            values.add(base)
    return dict(outcomes=sorted(values),common=min(values) if len(values)==1 else None,
                edition=a["mark"]!=b["mark"])


def _validate(v):
    require(type(v) is dict and v.keys()=={"source","report","catalog","nations","alternatives"},
            "DN_SETUP")
    c,d,n,a = (v[k] for k in ("catalog","report","nations","alternatives"))
    require(all(type(r) is dict for r in (c,d,n,a)) and initial._hash(c["proof"])
            and c["strict"]==d["strict"]=="UNRESOLVED" and d["activated"] is False
            and initial._hash(d["evidence"]) and c["seal"]==digest(c["index"])
            and c["index"].keys()<=_MARKS.keys() and a.keys()<=c["index"].keys()
            and n and n.keys()==d["units"].keys(),"DN_EVIDENCE")
    require(canonical(d)==canonical(dm.review(v["source"],expected=d["evidence"])),"DN_REREAD")
    for nation,table in c["index"].items():
        for code,r in table.items():
            require(code==r["code"] and canonical(r)==canonical(_profile(nation,r["printed"])),
                    "DN_TABLE_CHANGED")
        require(type(a.get(nation,{})) is dict and all(token(k) and token(code)
                and k not in table and code in table for k,code in a.get(nation,{}).items()),
                "DN_ALTERNATIVES")
    for uid,r in d["units"].items():
        s=r["source"]
        require(token(n[uid]) and n[uid] in c["index"]
                and s["side"]==("CW" if n[uid]=="CW" else "AX"),"DN_BIND")


def _assign(unit,nation,table,alternatives):
    code = unit["code"]
    candidate = code if code in table else alternatives.get(code)
    issues = unit["issues"].copy()
    comparison = None
    toe = unit["toe"]
    matched = False
    if candidate is None:
        issues.append("NO_CODE")
    elif candidate!=code:
        issues.append("ALTERNATIVE")
    elif "CODE" not in issues and unit["kind"] not in ("BLANK","UNKNOWN","CONFLICT"):
        r = table[code]
        matched = True
        if r["ambiguous"]:
            issues.append("MARK")
        if r["foreign_cap"]:
            issues.append("COMPOSITION")
        elif r["emplaced"]:
            issues.append("EMPLACED")
        elif r["maximum"] is None:
            issues.append("NO_CEILING")
        else:
            try:
                comparison = dm.compare(unit,r["maximum"])
            except ValueError as exc:
                if str(exc)!="UNRESOLVED_DM_LABEL":
                    raise
                issues.append("LABEL")
            else:
                toe = comparison["toe"]
        if r["slots"] and not unit["lots"]:
            issues.append("MISSING_WEAPON")
    pending = not matched or unit["lots"] or table[code]["slots"]
    return dict(candidate=candidate,matched=matched,nation=nation,issues=sorted(issues),toe=toe,
                slot_audit="PENDING" if pending else "NONE",comparison=comparison,source=unit["receipt"])


def assess(v,*,expected):
    require(digest(v)==expected,"DN_PIN")
    try:
        _validate(v)
        units = {}
        for k,item in sorted(v["report"]["units"].items()):
            nation = v["nations"][k]
            units[k] = _assign(item,nation,v["catalog"]["index"][nation],
                               v["alternatives"].get(nation,{}))
        return dict(units=units,proof=expected,strict="UNRESOLVED",activated=False)
    except (KeyError,TypeError,IndexError,AttributeError) as exc:
        raise ValueError("DN_SCHEMA") from exc
