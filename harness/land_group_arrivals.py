"""EB. Match both books' parent entries including held, attached and excluded rows."""
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_siting import archive,index,sources
from land_opening_links import _where
from land_entry_dates import _AX
from land import entry_dates,group_arrivals as m
from land.kernel import canonical,digest,require

_EA="5acef761a7a8ae0683764717581bae76863741b4fee815656869baa0f805c5b4"
_PINS={
    "first":"099de44a7100151bf70a5431927c7e43957d67b4fe111fb0af58c57968be4b64",
    "second":"0577fe61e1ccc1fa5577bbec021a08ddd264b4e3381a55fe2d576345bc522595",
}
_CONTEXT="3d86bb983fd254dd4d05f5c1abc26f61390804fd1ba1d60891c48b14718cf284"


def _readings():
    a,b=[_read("p2-eb/"+k,p) for k,p in _PINS.items()]
    first={loc:[table,entry_dates.read(t,sheet=False),less,group]
           for loc,t,table,less,group in a["values"]}
    second={loc:[table,stamp,less,group] for table,(loc,stamp,less,group) in b["values"].items()}
    require([a["reader"],b["reader"]]==list(_PINS) and len(a["values"])==len(b["values"])==
            len(first)==len(second)==26 and canonical(first)==canonical(second),"EB_INDEPENDENT")
    context=_read("p2-eb/context",_CONTEXT)
    require(context["reader"]=="context","EB_CONTEXT")
    return first,second,context["values"]


_SIZE={"size-a":"195f3429958bcdabfb9e3c62c40d4e4173a74ae59a9756512c504f1b7d5ad4e7",
       "size-b":"08a884697a6b4266507837a1972491dc5bda9624b3f889f81c4a68f794065d0f"}


def _size(v,r):
    from land_characteristics import chart
    from land_counter_sizes import _PINS as weights
    from land import counter_sizes
    a,b=[_read("p2-eb/"+k,p) for k,p in _SIZE.items()]
    require([a["reader"],b["reader"]]==list(_SIZE) and canonical(a["values"])==canonical(b["values"]),
            "EB_SIZE_READ")
    loc,less,named,pos,code,sheet,track,mark=a["values"]
    faces=index("faces")
    oa=index("oa")
    events,rows=index("events"),index("contexts")
    item,=[x for x in oa.values() if _where(x["locator"])==loc]
    k=item["subject"]
    x=r["entries"][k]
    require(item["side"]=="AX" and faces[x["face"]]["position"]==pos and
            x["basis"]=="NAMED" and len(x["excluded"])==1 and sheet!=track,"EB_SIZE_SUBJECT")
    for key,where in ((x["excluded"][0],less),(x["event"],named)):
        require(_where(rows[events[key]["row"]]["locator"])==where,"EB_SIZE_LINK")
    ratings=chart()[0]["index"]["IT"][code]
    a,b=[_read("p2-dq/"+t,weights[t])["values"]["rules"] for t in ("first","second")]
    require(a==b and not ratings["ambiguous"] and ratings["role"]=="INB","EB_SIZE_TABLE")
    counter_sizes._table(a)
    icons=counter_sizes._read([[pos,mark]],{tuple(pos):k})
    hold=set()
    detail=counter_sizes._grade(a,icons[tuple(pos)],ratings["role"],hold)
    require(not hold and detail["level"]==track and x["at"]==v["cards"][k]["printed"],"EB_SIZE")
    return dict(subject=k,face=x["face"],mark=mark,code=code,printed=sheet,grade=detail,
                reference=digest([ratings,_SIZE]),applied=False)


def inputs():
    a,b,attested=_readings()
    subjects,faces,oa=index("subjects"),index("faces"),index("oa")
    raw,contexts,mentions=index("events"),index("contexts"),index("mentions")
    view=archive("AX",_AX)[0]
    ea=archive("EA",_EA)[0]
    root={e["subject"]:e for e in raw.values() if e["kind"]=="arrive"
          and subjects[e["subject"]]["scope"]=="TABLE"}
    require(len(root)==len(a)==sum(e["kind"]=="arrive" and e["subject"] in root
            for e in raw.values()),"EB_ALL")
    branches,events={},{}
    by_loc={}
    alias={}
    for x in oa.values():
        p=x["table"]
        if p not in root or x["role"]=="NO_SUBJECT":
            continue
        loc=_where(x["locator"])
        k=x["subject"]
        require(loc not in by_loc and k not in branches and x["at"] and not x["uncertain"]
                and view[k]["side"]==x["side"]==root[p]["side"],"EB_KEY")
        if x["role"]=="ALIAS":
            require(x["alias"]==subjects[k]["key"] and x["at"]==oa[view[k]["row"]]["at"]
                    and not view[k]["direct"] and not view[k]["groups"],"EB_MATCH")
            alias[k]=x["id"]
        else:
            require(view[k]["row"]==x["id"],"EB_ROW")
        by_loc[loc]=k
        branches[k]=p
    require({x["subject"] for x in oa.values() if x["role"]=="ALIAS" and x["at"]!=[1,1]}
            ==alias.keys(),"EB_ALIASES")
    corrected,when=attested["correction"]
    replaced,swap,change=attested["swap"]
    require(view[by_loc[replaced]]["at"]<change==view[by_loc[swap]]["at"] and
            not view[by_loc[swap]]["direct"] and not view[by_loc[swap]]["groups"] and
            by_loc[corrected] in branches and view[by_loc[corrected]]["direct"],"EB_SWAP")
    cards,tables,overrides={},{},{}
    excluded={}
    parents={}
    supplement=set()
    for p,e in root.items():
        r=contexts[e["row"]]
        mention=mentions[e["mention"]]
        oid=e["id"]
        table=_where(subjects[p]["locator"]).rsplit(".",1)[0]
        loc=_where(r["locator"])
        observed=a[loc]
        require(observed[0]==table and observed[1]==e["at"]==r["at"]==mention["at"]
                and e["side"]==r["side"]==mention["side"]==subjects[p]["side"]
                and mention["subject"]==p and mention["row"]==r["id"]
                and mention["id"] in r["mentions"] and not e["inherit_members"]
                and not e["applied"] and oid in r["events"],"EB_LINE")
        tables[p]=e["side"]
        direct={by_loc[l] for l in observed[2]}
        require(direct==set(e["row_exclusions"]),"EB_LESS")
        less=set(direct)
        for group in e["row_scopes"]:
            x=index("scopes")[group]
            require(x["kind"]=="EXCLUDE_SET" and x["row"]==r["id"] and
                    not x["applied"] and set(x["reference_members"])==set(x["members"])
                    and all(branches[k]==p and view[k]["direct"] and view[k]["at"]>e["at"]
                            for k in x["members"]),"EB_EXCLUDED_SET")
            less.update(x["members"])
        require(less-direct=={by_loc[l] for l in observed[3]},"EB_COUNT")
        excluded[oid]=sorted(less)
        events[oid]=dict(actor=p,side=e["side"],mode="ALL",at=e["at"],less=sorted(less))
        for l,items in attested["nested"].items():
            if l.startswith(table+"."):
                leader=by_loc[l]
                parents.update({by_loc[child]:leader for child in items})
        attached={by_loc[l] for l in attested["attached"].get(table,[])}
        require(attached=={k for k in alias if branches[k]==p},"EB_ADD")
        members=sorted(k for k in branches if branches[k]==p)
        focal=[k for k in members if k in ea["pending"]]
        if focal:
            k,=focal
            require(ea["entries"][k]["reason"]=="PARENT","EB_FOCAL")
            ref=subjects[k]["identity"]
            before=oa[view[k]["row"]]["at"]
            unlike=raw[ref["distinct_event"]]
            require(ref["history"]==[oid] and ref["project_parent_at"]==e["at"]
                    and unlike["at"]==before and unlike["subject"] not in branches
                    and ref["independent_arrival"] is None and not ref["create_event"]
                    and unlike["side"]==e["side"] and len(members)==4
                    and not set(subjects[unlike["subject"]]["face_ids"]).intersection(
                        view[t]["physical"] for t in members),"EB_OTHER")
            require(all(not view[t]["direct"] and not view[t]["groups"] for t in members)
                    and before==attested["prior"],"EB_PARENT_DATE")
            overrides[oid]=dict(members=members,before=before,contrast=unlike["subject"],
                                source=[oid,p,e["side"],ref["project_parent_at"]],
                                readers=list(_PINS.values()),proof=digest([ref,_EA,attested]))
    for k,p in branches.items():
        x=view[k]
        o=oa[x["row"]]
        f=faces[x["physical"]]
        require(f["primary"] and f["subject"]==k and not x["activated"]
                and (f["status"]=="AGREE" or k in alias and f["status"]=="REVIEW_MATCH"
                     and f["reread"]=="ALIAS"),"EB_FACE")
        hold=None
        if "CONDITION" in x["hold"] and k not in ea["pending"]:
            require(k==by_loc[swap],"EB_SWAP_TARGET")
            hold="SWAP"
        cards[k]=dict(side=x["side"],face=f["id"],parent=parents.get(k,p),printed=o["at"],hold=hold)
        if x["direct"]:
            key=x["direct"]
            t=raw[key]
            require(t["kind"]=="arrive" and t["subject"]==k and t["at"]==x["at"]==o["at"]
                    and t["side"]==x["side"] and key not in events,"EB_INDIVIDUAL")
            if t["flags"]==["OA_ONLY"]:
                require(x["groups"]==[root[p]["id"]] and not t["row"] and not t["mention"],
                        "EB_OA_ONLY")
                supplement.add(k)
                continue
            if k==by_loc[corrected]:
                require(t["flags"]==["R2_D08"] and t["at"]==when and t["row"] is None
                        and k in root[p]["row_exclusions"] and t["at"]<root[p]["at"],"EB_CORRECTION")
            else:
                require(t["row"] in contexts and key in contexts[t["row"]]["events"]
                        and mentions[t["mention"]]["subject"]==k,"EB_DIRECT_ROW")
            events[key]=dict(actor=k,side=x["side"],mode="ALL" if k in parents.values()
                             else "ONLY",at=t["at"],less=[])
    v=dict(cards=cards,tables=tables,events=events,overrides=overrides,
           proof=digest([_AX,_EA,sources(),_PINS,attested,alias,sorted(supplement)]))
    r=m.resolve(v,expected=digest(v))
    # Compare against the original ledger, not a second pass through the graph.
    manual={}
    for k,p in branches.items():
        x=view[k]
        if k in parents:
            key=view[parents[k]]["direct"]
        elif k in alias or k in supplement or x["groups"] or root[p]["id"] in overrides:
            key=root[p]["id"]
        elif x["direct"]:
            key=x["direct"]
        else:
            require(x["hold"]==["CONDITION","NO_DIRECT_OR_GROUP"] and
                    x["at"]>root[p]["at"],"EB_PENDING")
            key=None
        manual[k]=key
        item=r["entries"][k]
        require(key==item["event"] and item["at"]==(raw[key]["at"] if key else None)
                and (item["basis"]=="NAMED")==bool(x["direct"] and k not in supplement),
                "EB_COMPARISON")
        require((root[p]["id"] in item["excluded"])==(k in excluded[root[p]["id"]]
                or parents.get(k) in excluded[root[p]["id"]]),"EB_OUTSIDE")
    require(len(alias)==11 and len(cards)==270 and len(supplement)==2 and
            len(parents)==3 and len(r["pending"])==1 and len(r["changed"])==4,"EB_CENSUS")
    references={}
    for k in sorted(supplement):
        old=view[k]["direct"]
        new=manual[k]
        dependent=[i for i,e in raw.items() if old in e.get("predecessors",[])]
        require(new!=old and k in r["by_event"][new] and raw[old]["at"]==raw[new]["at"]
                and dependent and all(raw[i]["kind"]=="withdraw" and raw[i]["subject"]==k
                and raw[i]["at"]>raw[old]["at"] for i in dependent),"EB_HISTORY")
        references[old]=[new,k,sorted(dependent)]
    links=dict(aliases=alias,secondary=references,parents=parents,oracle=manual,rank=_size(v,r))
    return v,r,links


def run():
    v,r,links=inputs()
    seen=set()
    checks={}
    for i,group in r["by_event"].items():
        require(group and not seen.intersection(group),"EB_ONCE")
        seen.update(group)
        alt=deepcopy(v)
        del alt["events"][i]
        alt["overrides"].pop(i,None)
        x=m.resolve(alt,expected=digest(alt))
        require(set(x["pending"])==set(r["pending"])|set(group),"EB_EFFECT")
        checks[i]=x["seal"]
    require(seen==v["cards"].keys()-set(r["pending"]),"EB_ALL_KEYS")
    changed=0
    for k in r["changed"]:
        p=r["entries"][k]
        changed+=sum(p["printed"]<=[gt,os]<p["at"] for gt in range(1,112) for os in (1,2,3))
    batch=[r,v,links,checks]
    slots={tuple(p["at"]) for p in r["entries"].values() if p["event"]}
    require(len(slots)==32 and len(seen)==269 and changed==368,"EB_CALENDAR")
    return dict(anchor=digest(batch),parents=len(v["tables"]),physical=len(v["cards"]),slots=len(slots),
                aliases=len(links["aliases"]),secondary=len(links["secondary"]),
                predecessors=sum(len(t[2]) for t in links["secondary"].values()),
                nested=len(links["parents"]),named=sum(p["basis"]=="NAMED"
                for p in r["entries"].values()),excluded=sum(bool(p["excluded"])
                for p in r["entries"].values()),dated=len(seen),changed=len(r["changed"]),
                windows=changed,held=len(r["pending"]),controls=len(checks),size_disputes=1,
                activated=0,strict_grants=0),batch
