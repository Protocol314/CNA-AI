"""DP. Host-side audit of printed equipment, before transport or combat."""
from collections import Counter
from copy import deepcopy

from . import characteristics as dn,initial,weapon_profiles as weapons
from .kernel import canonical,digest,integer,require


_FIRE = ("air","barrage","anti","attack","defense")


def _validate(v):
    require(type(v) is dict and v.keys()=={"roster","weapons","notes","heavy","us","combat","add",
            "national","systems"}
            and all(integer(v[k],1) for k in ("us","combat","add")),"DP_INPUT")
    r,t,notes=v["roster"],v["weapons"],v["notes"]
    prior=dn.assess(r,expected=digest(r))
    require(type(t) is dict and t.keys()=={"index","proof","seal","strict"} and
            t["strict"]=="UNRESOLVED" and t["seal"]==digest(t["index"])
            and initial._hash(t["proof"]) and type(t["index"]) is dict and t["index"]
            and type(notes) is dict and notes.keys()<=prior["units"].keys(),"DP_CHART")
    base=r["catalog"]
    require(canonical(dn.catalog(v["national"],expected=base["proof"]))==canonical(base) and
            canonical(weapons.catalog(v["systems"],expected=t["proof"]))==canonical(t),"DP_REREAD")
    indexed={}
    for n,rows in t["index"].items():
        require(type(rows) is dict and rows,"DP_ROWS")
        for k,x in rows.items():
            y=weapons.at(x,1,1)
            require(x["printed"]["model"]==k and x["printed"]["nation"]==n,"DP_KEY")
            indexed[n,k]=y
    heavy=v["heavy"]
    require(type(heavy) is list and all(type(k) is str and indexed.get(("IT",k)) and
            indexed["IT",k]["role"]=="HA" for k in heavy) and len(set(heavy))==len(heavy),"DP_MODELS")
    for k,note in notes.items():
        u=r["report"]["units"][k]
        require(type(note) is list and len(note)==2 and note[1] in ("COAST","LINKED","LIGHT")
                and canonical(u["source"]["locator"])==canonical(note[0])
                and r["nations"][k]=="IT" and u["kind"]=="EXPLICIT","DP_NOTE")
    return prior,indexed


def _slot(p,role):
    if p is None:
        return None
    if role=="AR" and p["emplaced"]:
        return "FX"
    valid=[k for k in p["slots"] if k==role or
           (k in ("AA","EX") and role in ("LA","HA"))]
    require(len(valid)<=1,"DP_SLOT")
    return valid[0] if valid else None


def _lot(p,lot,w,note):
    key,n,fire=lot
    payload=dict(model=key,qty=n,restriction=fire,slot=None,fields=None,
                 transport=None,land=None,sea=None,assault=None)
    if w is None:
        require(fire is None,"DP_UNKNOWN_LIMIT")
        return payload
    role=w["role"]
    slot=_slot(p,role)
    if p and "PA" in p["slots"] and role=="AR" and "LIFT" in w["flags"]:
        slot="PA"
    if p and p["reserve_weapons"]:
        w["conditional"]=[k for k in w["ratings"] if k in w["conditional"]
                          or k in _FIRE and w["ratings"][k] is not None]
    require(fire is None or note=="LINKED" and slot=="FX","DP_FIRE")
    fixed=slot=="FX"
    if fixed:
        require("SP" not in w["flags"] and w["ratings"]["armor"] is None,"DP_FIXED_GUN")
        transport="NEVER"
    elif not w["carrier"]:
        require(note!="LINKED","DP_INITIAL_TRANSPORT")
        transport="ORGANIC"
    elif note=="LINKED":
        transport="AFTER_GUNS"
    else:
        transport="TRUCK"
    coast=note in ("COAST","LINKED")
    if fixed:
        w["ratings"]["vulnerability"]=None
        w["conditional"]=[k for k in w["conditional"] if k!="vulnerability"]
        w["unknown"]=[k for k in w["unknown"] if k!="vulnerability"]
    land=(n if not fixed or note=="COAST" else None) if fire is None else fire
    return payload|dict(fields=w,slot=slot,transport=transport,land=land,
                        sea=n if fixed and coast else None,assault=not fixed)


def _quota(p,lots,us,issues):
    slots=p["slots"].copy()
    if p["foreign_cap"] and lots and all(l["slot"]=="TK" for l in lots):
        if all("US" in l["fields"]["flags"] for l in lots):
            require(us<=p["maximum"],"DP_US_LIMIT")
            slots["TK"]=us
        issues.discard("COMPOSITION")
    used=Counter()
    for item in lots:
        used[item["slot"]]+=item["qty"]
    if len({l["fields"]["role"] for l in lots if l["slot"]=="EX"})>1:
        issues.add("EXCLUSIVE")
    if any(l["fields"] and not l["slot"] for l in lots):
        issues.add("OFF_TYPE")
    return {k:dict(maximum=n,used=used[k],room=max(0,n-used[k]),excess=max(0,used[k]-n))
            for k,n in slots.items()}


def _assess(v,uid,unit,link,weapons_by_key):
    nation,key=link["nation"],link["candidate"]
    p=v["roster"]["catalog"]["index"][nation].get(key)
    issues=set(link["issues"])
    note=v["notes"].get(uid,[None,None])[1]
    lots=[]
    for raw in unit["lots"]:
        wk=nation,raw[0]
        w=deepcopy(weapons_by_key.get(wk))
        if w is None:
            issues.add("UNKNOWN_MODEL" if wk not in weapons_by_key else "UNREADABLE")
        elif w["unknown"]:
            issues.add("PARTIAL_RATING")
        if w and nation=="IT" and w["role"]=="HA" and raw[0] not in v["heavy"]:
            issues.add("HEAVY_MODEL")
        lots.append(_lot(p,raw,w,note))
    limits={}
    move=combat=inc=None
    audit="HELD"
    if p:
        limits=_quota(p,lots,v["us"],issues)
        if note:
            if note=="LIGHT":
                require(p["role"] in ("AAB","LAB") and all(l["fields"] and
                        l["fields"]["role"]=="LA" and l["fields"]["carrier"] for l in lots),
                        "DP_LIGHT")
            else:
                require(p["emplaced"] and any(l["slot"]=="FX" for l in lots)
                        and all(l["slot"] in ("FX","AA") for l in lots),"DP_COAST")
                issues.discard("EMPLACED")
                if any(l["land"] is None for l in lots):
                    issues.add("LAND_LIMIT")
            inc=v["add"]
        elif p["emplaced"]:
            issues.add("COAST_NOTE")
        if "PA" in p["slots"]:
            issues.add("PARA_STRENGTH")
        if not link["matched"]:
            issues.add("CODE_REVIEW")
        blocked=issues & {"OFF_TYPE","UNKNOWN_MODEL","UNREADABLE","MISSING_WEAPON","HEAVY_MODEL",
                "CODE_REVIEW","LABEL","COAST_NOTE","EXCLUSIVE","COMPOSITION","MARK","PARA_STRENGTH"}
        if not blocked:
            speeds=[l["fields"]["cpa"] for l in lots]
            move=dn.pace(p,p,speeds)["common"]
            combat=v["combat"] if note else (move or None)
            if move is None:
                issues.add("CPA")
            elif not lots:
                audit="NONE"
            else:
                audit="ENTRY_ONLY" if any(x["excess"] for x in limits.values()) else "CHECKED"
    else:
        require(not note,"DP_NOTE_LINK")
    mismatch=sum(l["qty"] for l in lots if l["fields"] and not l["slot"] and p)
    targets=set()
    for l in lots:
        fields=l["fields"]
        if fields:
            targets.add("ARMOR" if fields["ratings"]["armor"] is not None else "GUN")
    hq_tanks=bool(p and p["role"]=="HQ" and any(l["slot"]=="TK" for l in lots))
    return dict(audit=audit,issues=sorted(issues),toe=link["toe"],limits=limits,lots=lots,
                pace=move,combat=combat,add=inc if audit=="CHECKED" else None,
                note=note,off_type=mismatch,targets=sorted(targets),
                hq_tanks=hq_tanks,source=unit["receipt"],nation=nation,code=key)


def review(v,*,expected):
    require(digest(v)==expected,"DP_PIN")
    try:
        prior,profiles=_validate(v)
        units={}
        for k,r in prior["units"].items():
            units[k]=_assess(v,k,v["roster"]["report"]["units"][k],r,profiles)
        return dict(units=units,proof=expected,seal=digest(units),strict="UNRESOLVED",activated=False)
    except (KeyError,TypeError,IndexError,AttributeError) as exc:
        raise ValueError("DP_SCHEMA") from exc
