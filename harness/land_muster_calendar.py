"""EF. Crosswalk of all initial and arriving records against their physical uses."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_calendar import ledger
from land_siting import archive,index,sources
from land import muster_calendar as m
from land.kernel import canonical,digest,require


_UPSTREAM={
    "AX":"15448a99eb653d150122951e9418c5e96ad431bb6a9d0e58e9a45204d681dcf9",
    "BL":"8474d5f84326476ad8a432416cea462d82333fd8b903c3a0e24d584f7420a247",
    "DX":"2df19c89aca0af10eba3043a59eedf9af98750770885eb40b419b8c17e50401f",
    "DZ":"68e92eb482787ad147f616acbbceabf167046885919c4daf6081724e4b8e4d92",
    "EA":"5acef761a7a8ae0683764717581bae76863741b4fee815656869baa0f805c5b4",
    "EB":"cb335cf6e14cb450d764634fcf507bd91294ee3c4165244487e2df5777d1dd4c",
    "EC":"a3157bcaf371be9f5dff6bf3ef0e3b844e62d4a13c7d6ef2c62dff8b3e75f97b",
    "ED":"bdd622a6ff437275eb57deacea6b2885c001e444b06f46e268b76651e3da9127",
    "EE":"3482f00ced3006662dd2aebeb4f00b8c5c05ea5e516894019bac3e1275145299",
}


def _sources():
    return {label:archive(label,pin) for label,pin in _UPSTREAM.items()}


def _opening(packets,rows,layout):
    for side in ("AX","CW"):
        chosen=[]
        for k,p in layout.items():
            u=rows[k]
            require(p["side"]==u["side"] and u["stamp"]==[1,1]
                    and u["faces"]==[p["physical"]],"EF_INITIAL")
            if u["side"]==side:
                chosen.append(k)
        packets["start/"+side]=dict(kind="START",actor=None,at=[1,1],side=side,members=sorted(chosen))


def _cross(first,raw,subjects,faces):
    ax=first["AX"][0]
    snapshots=first["DX"][0]
    opening=snapshots["0A"]["plan"]
    roots=set(opening["units"])
    require(all(x["plan"]["units"].keys()==roots and not x["plan"]["activated"]
                and x["plan"]["excluded"]==opening["excluded"] and
                all(p["physical"]==opening["units"][k]["physical"]
                    for k,p in x["plan"]["units"].items()) for x in snapshots.values()),
            "EF_LAYOUTS")
    rows={k:dict(faces=[p["physical"]],side=p["side"],stamp=p["at"]) for k,p in ax.items()}
    for k,p in ax.items():
        f=faces[p["physical"]]
        require(f["primary"] and f["subject"]==k and not p["activated"]
                and subjects[k]["scope"]=="ROW_REFERENCE","EF_PRIMARY")
    require(ax.keys()=={k for k,p in subjects.items() if p["scope"]=="ROW_REFERENCE"},"EF_ROSTER")
    extra,outside=[],[]
    for i,e in raw.items():
        k=e["subject"]
        if subjects[k]["scope"]!="SPECIAL" or e["kind"] not in ("initial","arrive"):
            continue
        marks=sorted(subjects[k]["face_ids"])
        if not marks:
            outside.append(i)
            continue
        require(k not in rows and all(faces[t]["subject"]==k and faces[t]["status"]==
                ("SPECIAL_SINGLE" if len(marks)==1 else "SPECIAL_ALTERNATE") for t in marks),
                "EF_ALTERNATE")
        rows[k]=dict(faces=marks,side=e["side"],stamp=e["at"])
        if e["kind"]=="arrive":
            extra.append(i)
    require({t for x in rows.values() for t in x["faces"]}==faces.keys(),"EF_ALL_FACES")
    matched={i for i,e in raw.items() if e["kind"]=="initial"
             and subjects[e["subject"]]["scope"]=="SPECIAL"}
    for k,p in ax.items():
        if p["at"]==[1,1]:
            for i in p["groups"]+([p["direct"]] if p["direct"] else []):
                e=raw[i]
                require(e["kind"]=="initial" and e["at"]==p["at"] and e["side"]==p["side"]
                        and (e["subject"]==k if i==p["direct"] else
                             subjects[e["subject"]]["scope"]=="TABLE"),"EF_START_MATCH")
                matched.add(i)
    require(matched=={i for i,e in raw.items() if e["kind"]=="initial"},"EF_ALL_INITIAL")
    require(len(rows)==1013 and len(roots)==285 and len(extra)==1 and len(outside)==5
            and roots|set(opening["excluded"])=={k for k,p in rows.items() if p["stamp"]==[1,1]}
            and set(first["DZ"][0]["opening"])<=roots,"EF_BOUNDARY")
    return rows,opening,extra[0],sorted(outside)


def _verify_adjustments(first,rows,raw):
    earlier=first["DZ"][0]
    dates=first["EA"][0]
    groups=first["EB"][0]
    require(len(dates["named"])==7 and len(groups["changed"])==4,"EF_CLOCK_GROUPS")
    for k,p in dates["entries"].items():
        if not p["reason"]:
            require(p["event"] in raw and raw[p["event"]]["subject"]==k
                    and raw[p["event"]]["at"]==rows[k]["stamp"]==p["at"]
                    and rows[k]["faces"]==[p["face"]],"EF_RETIMED")
        elif p["reason"]=="PARENT":
            require(k in groups["changed"],"EF_EARLY")
        else:
            require(p["reason"]=="EXCHANGE" and k in first["ED"][0]["cards"],"EF_MARKER")
    for k in earlier["pending"]:
        require(k in dates["entries"] and dates["entries"][k]["event"],"EF_LEGACY")
    for k in groups["changed"]:
        p=groups["entries"][k]
        require(p["basis"]=="GROUP" and p["at"]==raw[p["event"]]["at"]
                and p["printed"]<p["at"] and rows[k]["stamp"] in (None,p["printed"]),"EF_CORRECTION")
        rows[k]["stamp"]=p["at"]


def inputs():
    first=_sources()
    events,subjects,faces,_=ledger()
    raw={p["id"]:p for p in events}
    rows,opening,special,others=_cross(first,raw,subjects,faces)
    _verify_adjustments(first,rows,raw)
    ax=first["AX"][0]
    aliases=first["BL"][1]["aliases"]
    eb,ec=first["EB"][0],first["EC"][0]
    ed=first["ED"][0]
    _,limits,marker,unlinked=first["EE"][:4]
    require(limits["face"]==rows[marker]["faces"][0] and not eb["activated"]
            and not ec["activated"] and not eb["entries"].keys()&ec["entries"].keys(),"EF_PROVENANCE")
    held={k:("NO_ORDER" if why=="NONE" else why) for k,(face,at,why) in unlinked.items()}
    require(all(rows[k]["stamp"]==at and rows[k]["faces"]==[face] for k,(face,at,_) in
                unlinked.items()),"EF_HOLDS")
    for k,p in aliases.items():
        require(not p["approved"] and rows[k]["faces"]==[p["face"]],"EF_BL")
        if p["scope"]=="PARENT_ONLY":
            require(k in ec["pending"] and ec["entries"][k]["reason"]=="IDENTITY","EF_PENDING")
            held[k]="IDENTITY"
        else:
            require(rows[k]["stamp"]==p["at"],"EF_DATE")
    changes={}
    for k,c in ed["cards"].items():
        uid=c["unit"]
        require(ed["units"][uid]["face"]==rows[uid]["faces"][0] and rows[k]["faces"]==[c["face"]]
                and rows[k]["stamp"]==c["at"] and ed["units"][uid]["first"]==rows[uid]["stamp"],
                "EF_LINK")
        changes[k]=uid
    order={}
    _opening(order,rows,opening["units"])
    keys={raw[special]["subject"]:special}
    for k,p in ax.items():
        if p["direct"] and p["at"]!=[1,1]:
            keys[k]=p["direct"]
    secondary={}
    for i,(later,k,follows) in first["EB"][2]["secondary"].items():
        require(raw[i]["flags"]==["OA_ONLY"] and raw[i]["subject"]==k and keys[k]==i
                and raw[i]["at"]==raw[later]["at"] and follows and
                all(i in raw[q]["predecessors"] for q in follows),"EF_CONTINUITY")
        secondary[i]=[later,k,raw[i]["at"]]
    for source in (eb,ec):
        for k,x in source["entries"].items():
            e=x["event"]
            require(rows[k]["faces"]==[x["face"]],"EF_LOOKUP")
            if not e:
                require(k in held or k in changes,"EF_SKIP")
                continue
            require(rows[k]["stamp"]==x["at"] and
                    (k not in keys or keys[k]==e or secondary[keys[k]][:2]==[e,k]),"EF_BIND")
            keys[k]=e
    for k,i in sorted(keys.items()):
        if i in ec["sets"]:
            packet=dict(kind="SET",actor=None,at=rows[k]["stamp"],side=rows[k]["side"],members=[])
        else:
            e=raw[i]
            actor=e["subject"]
            require(e["kind"]=="arrive" and not e["applied"],"EF_ORDER")
            mode="PARENT" if subjects[actor]["scope"]=="TABLE" else "NAMED"
            packet=dict(kind=mode,actor=actor,at=e["at"],side=e["side"],members=[])
        order.setdefault(i,packet)["members"].append(k)
    mentions=index("mentions")
    for k,c in aliases.items():
        if c["scope"]=="LOCAL":
            i,=[q for q,p in mentions.items() if p.get("candidate")==k and p["status"]=="AMBIGUOUS"
                and p["at"]==c["at"] and not p["subject"] and p["kind"]=="ARRIVE"]
            require(i not in order and k not in keys,"EF_LOCAL")
            order[i]=dict(kind="LOCAL",actor=k,at=c["at"],side=c["side"],members=[k])
    unresolved={i for i,p in raw.items() if p["kind"]=="arrive"}-set(order)-set(secondary)
    require(unresolved=={i for i in others if raw[i]["kind"]=="arrive"}
            and len(held)==6 and len(changes)==4,"EF_UNUSED")
    tables={p["actor"]:subjects[p["actor"]]["side"] for p in order.values() if p["kind"]=="PARENT"}
    v=dict(proof=digest([sources(),_UPSTREAM]),rows=rows,orders=order,change=changes,tables=tables,
           refit=[marker],outside=opening["excluded"],held=held,secondary=secondary)
    census=dict(initial=sum(e["kind"]=="initial" for e in events),
                scheduled=sum(e["kind"]=="arrive" for e in events))
    return v,others,keys,census


def run():
    v,others,keys,census=inputs()
    results={}
    counts={}
    scans={}
    for policy in ("AGREE","LOCAL"):
        r=m.resolve(v,expected=digest(v),policy=policy)
        units=r["units"]
        checked={}
        for k,p in v["rows"].items():
            if k in v["outside"] or k in v["refit"] or k in v["change"]:
                require(k not in units,"EF_ABSENT")
                continue
            stamp=p["stamp"] if k not in v["held"] else None
            if stamp!=[1,1] and k not in keys and policy=="AGREE":
                stamp=None
            require(units[k]["at"]==stamp and units[k]["faces"]==p["faces"]
                    and (k not in keys or units[k]["event"]==keys[k]),"EF_TIMES")
            if stamp:
                checked[k]=stamp
        planned=set()
        audit=[]
        for t,day in enumerate(r["daily"]):
            when=[t//3+1,t%3+1]
            require(not planned.intersection(day) and len(day)==len(set(day)),"EF_UNIQUE")
            planned.update(day)
            require(planned=={k for k,d in checked.items() if d<=when},"EF_DATED")
            audit.append([when,len(day),len(planned)])
        require(len(planned)==len(checked) and len(units)==1007 and len(r["faces"])==1014
                and len(r["daily"][0])==285 and set(checked)==units.keys()-set(r["pending"]),
                "EF_TOTAL")
        results[policy]=r
        counts[policy]=dict(ready=len(checked),after=len(checked)-285,pending=len(r["pending"]),
                            nonempty=sum(bool(d) for d in r["daily"]))
        scans[policy]=audit
    a,b=results.values()
    require(set(a["pending"])-set(b["pending"])=={
            e["actor"] for e in v["orders"].values() if e["kind"]=="LOCAL"}
            and set(b["pending"])==v["held"].keys(),"EF_COMPARE")
    groups=Counter(p["basis"] or p["reason"] for p in b["units"].values())
    batch=[v,results,others,scans,census]
    return dict(anchor=digest(batch),policies=counts,rows=len(v["rows"]),pieces=len(b["faces"]),
                identities=len(b["units"]),markers=len(b["refit"]),outside=len(b["outside"]),
                swaps=len(b["successors"]),unmarked=len(others),orders=len(v["orders"]),events=census,
                previous=len(v["secondary"]),basis=dict(groups),windows=sum(map(len,scans.values())),
                activated=0,strict_grants=0),batch
