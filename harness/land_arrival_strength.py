"""DM. Reconcile the opening cohort with two private quantitative readings."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import index
from land_mixed import _read
from land_siting import archive,raw
from land import arrival_strength as m
from land.kernel import canonical,digest,require

_BH = "ffc369b3f94236aaf410c596a38e021d74d3300c506ebcc2572c6f748859471f"
_PINS = {
    "row":"abdb1948c8bd44f95e0c4ce600043f466899026f241c0c6144e040a3bb1b1d33",
    "face":"fc0aac4bce2a8176dae57dc5bad4d19da838b2e8396c7c47ff6344a011929de6",
    "reread":"57d2726b635efa299a3bdf7474c7af3f7dba3b6d0baf2f25bbcc21a37095bf0b",
    "notes":"814256f9b4b3a284868f04d7d45637f9939579985da3dff53f7cf0058b38f517",
}


def _inputs():
    values = {}
    for key,pin in _PINS.items():
        r = _read("p2-dm/"+key,pin)
        require(r["reader"]==key,"DM_READER")
        values[key] = r["values"]
    original,sites = archive("BH",_BH)
    data,proof = raw()
    require(canonical(original)==canonical(proof),"DM_BH")
    people = data["roster"]["people"]
    table,faces = index("oa"),index("faces")
    notes = {uid:[loc,why] for uid,loc,why in values["notes"]}
    require(len(notes)==len(values["notes"]) and notes.keys()<=people.keys(),"DM_NOTES")
    units = {}
    for uid,p in sorted(people.items()):
        rid,physical = p["oa"],p["physical"]
        r,f,site = table[rid],faces[physical],sites["units"][uid]
        refs = [table[k] for k in p["aliases"]]
        require(r["role"]=="PRIMARY" and r["subject"]==uid==f["subject"] and f["primary"]
                and site["physical"]==physical and r["side"]==p["side"]==site["side"]
                and all(x["role"]=="ALIAS" and x["subject"]==uid and x["side"]==p["side"]
                        for x in refs),"DM_JOIN")
        holds = list(p.get("hold",[]))
        if uid in notes:
            loc,reason = notes[uid]
            require(r["locator"]==loc,"DM_NOTE_ROW")
            holds.append("NOTE_"+reason)
        if r["at"]!=[1,1]:
            require(r["recheck"] and not r["recheck"]["applied"] and
                    r["recheck"]["at"]!=[1,1] and "DATE_OVERRIDE" in holds,"DM_DATE")
        units[uid] = dict(side=p["side"],oa=rid,physical=physical,locator=r["locator"],at=r["at"],
                          review=r["uncertain"] or f["status"]!="AGREE" or uid in notes,
                          mode=site["mode"],aliases=p["aliases"],prior=sorted(holds),
                          proof=digest([p,r,f,site,refs]))
    v = dict(proof=digest([_BH,_PINS]),units=units,readers=[_PINS["row"],_PINS["face"]],
             by_row=values["row"],by_face=values["face"])
    return v,values["reread"]


def compare():
    source,confirm = _inputs()
    initial = m.review(source,expected=digest(source))
    edits = {source["units"][uid]["oa"] for uid in initial["disputed"]}
    require(edits==confirm.keys() and Counter(k for d in initial["disputed"].values() for k in d)==
            {"code":3,"strength":1},"DM_REREAD")
    revised = deepcopy(source)
    for key,slot in confirm.items():
        unit = source["units"][initial["by_row"][key]]
        require(slot==source["by_face"][unit["physical"]] and slot["locator"]==unit["locator"],
                "DM_CONFIRM")
        revised["by_row"][key] = slot
    revised["readers"][0] = digest([_PINS["row"],_PINS["reread"]])
    result = m.review(revised,expected=digest(revised))
    require(not result["disputed"] and result["by_row"]==initial["by_row"]
            and result["by_face"]==initial["by_face"],"DM_STABLE")
    return initial,result,source


def run():
    initial,result,source = compare()
    units = result["units"]
    groups,issues,modes = set(),Counter(),Counter()
    mismatches,checks,declared,mixed,lots,limited = [],0,0,0,0,0
    for uid,u in units.items():
        r = u["source"]
        p = source["by_face"][r["physical"]]["reading"]
        require(p==u["printing"] and u["morale"]==[p["basic"],p["entry"]
                if p["entry"] is not None else p["basic"]] and not u["activated"],"DM_PRINT")
        groups.add(tuple(r["locator"][:3]))
        issues.update(u["issues"])
        modes[u["kind"]]+=1
        declared += p["entry"] is not None
        if u["lots"]:
            total = 0
            for item,(model,count,part) in zip(p["strength"].split("+"),u["lots"],strict=True):
                n,kind = item.split("x")
                amount,_,limit = n.partition("(")
                require(int(amount)==count and kind==model
                        and (int(limit[:-1]) if limit else None)==part,"DM_AMOUNTS")
                total+=count
                limited+=int(part is not None)
            require(u["toe"]==total,"DM_SUM")
            lots+=len(u["lots"])
            mixed+=len(u["lots"])>1
        elif u["kind"]=="UNDER":
            require(u["toe"]==int(p["strength"][1:]),"DM_SHORT")
        else:
            require(u["toe"] is None,"DM_UNKNOWN")
        if {"CODE","BLANK"} & set(u["issues"]):
            continue
        for size in range(1,20):
            checks+=1
            try:
                row = m.compare(u,size)
            except ValueError as exc:
                require(u["kind"]=="UNDER" and size<=u["toe"] and
                        str(exc)=="UNRESOLVED_DM_LABEL","DM_COMPARISON")
                mismatches.append([uid,size])
                continue
            n = u["toe"] or size
            require(row["toe"]==n and row["room"]-row["excess"]==size-n
                    and not row["room"]*row["excess"],"DM_BALANCE")
    require(len(result["by_face"])==len(units)==285 and len(groups)==32
            and len(result["by_row"])==290 and modes=={"NORMAL":169,"BLANK":1,"EXPLICIT":109,
            "UNDER":6} and mixed==21 and limited==3 and declared==22,"DM_POPULATION")
    rows = [initial,result,mismatches]
    return dict(anchor=digest(rows),groups=len(groups),units=len(units),aliases=len(result["by_row"])
                -len(units),disagreements=len(initial["disputed"]),modes=dict(modes),issues=dict(issues),
                lots=lots,mixed=mixed,limited=limited,entry_morale=declared,bounds=checks,
                incompatible=len(mismatches),activated=0,strict_grants=0),rows
