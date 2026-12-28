"""EC. Resolve nested parent and group scope on shared reinforcement lines."""
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_siting import archive,index,sources
from land_opening_links import _where
from land_entry_dates import _AX
from land import entry_dates,subunit_arrivals as m
from land.kernel import canonical,digest,require

_BL="8474d5f84326476ad8a432416cea462d82333fd8b903c3a0e24d584f7420a247"
_EB="cb335cf6e14cb450d764634fcf507bd91294ee3c4165244487e2df5777d1dd4c"
_PINS={
    "first":"0acf9c68e5bba360e802759abd08a46b137addc1f3dd345365cb12dc04cbcdea",
    "second":"70a682d4a15b6d8ce51f72633bee492b7d6f22fb8765ca75f7b7dbd96cfd4d6d",
}


def _readings():
    a,b=[_read("p2-ec/"+key,pin) for key,pin in _PINS.items()]
    first={}
    for root,i,text,children,less in a["values"]["heads"]:
        k=root+"."+str(i)
        require(k not in first,"EC_DUPLICATE")
        first[k]=[entry_dates.read(text,sheet=False),
                  [root+"."+str(t) for t in children],[root+"."+str(t) for t in less]]
    second={}
    for k,(at,all_rows,omitted) in b["values"]["heads"].items():
        root=k.rsplit(".",1)[0]
        second[k]=[at,[root+"."+str(t) for t in all_rows],[root+"."+str(t) for t in omitted]]
    line,stamp,layout,indices=a["values"]["block"]
    block=[line,entry_dates.read(stamp,sheet=False),[layout+"."+str(i) for i in indices]]
    require([a["reader"],b["reader"]]==list(_PINS) and len(first)==40
            and canonical(first)==canonical(second)
            and canonical(block)==canonical(b["values"]["block"]),"EC_READING")
    return first,block


def _lines(keys,ledger,lookup,cards,heads,group):
    rows={}
    for row in sorted(keys):
        x=lookup[row]
        require(x["kind"]=="ARRIVE" and x["events"] and not x["applied"],"EC_LINE")
        entries={}
        omitted=None
        for i in x["events"]:
            e=ledger[i]
            k=e["subject"]
            require(e["row"]==row and e["kind"]=="arrive" and e["at"]==x["at"]
                    and e["side"]==x["side"] and not e["inherit_members"]
                    and e["mention"] in x["mentions"] and not e["applied"],"EC_LINK")
            if omitted is None:
                omitted=sorted(e["row_exclusions"])
            require(sorted(e["row_exclusions"])==omitted,"EC_SHARED")
            entries[i]=[k,"ALL" if k in heads else "ONLY" if k in cards else "OTHER"]
        allocation=group["id"] if row==group["row"] else None
        require(x["scope"]==([allocation] if allocation else [])
                and sorted(x["row_exclusions"].values())==omitted
                and x["row_exclusions"].keys()<=set(x["mentions"]),"EC_SET_ROW")
        rows[row]=dict(entries=entries,side=x["side"],at=x["at"],less=omitted,group=allocation)
    return rows


def inputs():
    scopes,block=_readings()
    view=archive("AX",_AX)[0]
    bl=archive("BL",_BL)[1]
    prior=archive("EB",_EB)[0]
    faces,oa,ledger,rows=index("faces"),index("oa"),index("events"),index("contexts")
    by={_where(p["locator"]):p for p in oa.values() if p["role"]=="PRIMARY"}
    cards,tables,expected,less={},{},{},{}
    marks=set()
    heads=set()

    def card(loc,parent=None):
        u=by[loc]
        k=u["subject"]
        p=view[k]
        face=faces[p["physical"]]
        require(k not in cards and k not in prior["entries"] and u["id"]==p["row"]
                and u["side"]==p["side"] and p["at"]==u["at"] and not p["activated"]
                and face["subject"]==k and face["primary"] and not p["groups"],"EC_CARD")
        if p["direct"]:
            e=ledger[p["direct"]]
            require(e["kind"]=="arrive" and e["subject"]==k and e["at"]==p["at"],"EC_START")
            marks.add(e["row"])
        hold=None
        if face["status"]=="POSSIBLE":
            require(bl["aliases"][k]["scope"]=="PARENT_ONLY" and
                    "IDENTITY" in p["hold"] and not p["direct"],"EC_DISTINCT")
            hold="IDENTITY"
        else:
            require(face["status"]=="AGREE" or face["status"]=="REVIEW_MATCH"
                    and face["reread"]=="COUNTER-7B","EC_MARK")
        tables[u["table"]]=p["side"]
        cards[k]=dict(side=p["side"],face=p["physical"],parent=parent or u["table"],
                      printed=p["at"],hold=hold)
        return k

    for loc,(at,children,omitted) in scopes.items():
        k=card(loc)
        heads.add(k)
        uid=view[k]["direct"]
        require(uid and view[k]["at"]==at and children and
                not set(omitted)-set(children),"EC_BRANCH")
        expected[k]=uid
        for sub in children:
            require(by[sub]["table"]==by[loc]["table"],"EC_BRANCH_SIDE")
            t=card(sub,k)
            if sub in omitted:
                less[t]=uid
            direct=view[t]["direct"]
            expected[t]=direct or (uid if sub not in omitted and view[t]["at"]==at
                                   and not cards[t]["hold"] else None)
    group,=[x for x in index("scopes").values() if x["kind"]=="SET"]
    q=group["id"]
    receipt=bl["directives"][q]
    require(_where(rows[group["row"]]["locator"])==block[0] and group["at"]==block[1]
            and not group["applied"] and not group["selected"] and receipt["kind"]=="SET"
            and receipt["at"]==group["at"] and not bl["activated"],"EC_COLLECTIVE")
    part=sorted(card(loc) for loc in block[2])
    require(part==sorted(group["members"])==receipt["add"] and
            all(not view[k]["direct"] and view[k]["at"]==block[1] for k in part),"EC_BL")
    expected.update(dict.fromkeys(part,q))
    marks.add(group["row"])
    g=dict(table=cards[part[0]]["parent"],members=part,count=len(part),mentions=group["mentions"],
           readers=list(_PINS.values()),proof=digest([_BL,group,block]))
    g["source"]=[group["row"],q,g["table"],group["side"],receipt["at"],
                 receipt["add"],sorted(group["mentions"])]
    snapshot=_lines(marks,ledger,rows,cards,heads,group)
    v=dict(tables=tables,cards=cards,sets={q:g},rows=snapshot,
           proof=digest([_AX,_BL,_EB,sources(),_PINS,scopes,block]))
    r=m.resolve(v,expected=digest(v))
    require(len(heads)==40 and len(cards)==168 and len(less)==7 and r["less"]==less
            and {k:x["event"] for k,x in r["entries"].items()}==expected
            and set(r["by_event"][q])==set(part) and not r["activated"],"EC_CENSUS")
    return v,r,expected


def run():
    v,r,expected=inputs()
    held=r["pending"]
    require(len(held)==3 and {r["entries"][k]["reason"] for k in held}==
            {"EXCLUDED","IDENTITY","LATER"},"EC_HELD")
    paid=sum(r["by_event"].values(),[])
    require(sorted(paid+held)==sorted(v["cards"]),"EC_ONCE")
    checks=[]
    shared=0
    for row,line in sorted(v["rows"].items()):
        if len(line["entries"])>1:
            shared+=1
        w=deepcopy(v)
        del w["rows"][row]
        if line["group"]:
            del w["sets"][line["group"]]
        removed=set(line["entries"])|{line["group"]}
        test=m.resolve(w,expected=digest(w))
        require(set(test["pending"])=={k for k,e in expected.items() if e in removed or e is None}
                and all(test["entries"][k]["event"]==e for k,e in expected.items()
                        if e not in removed),"EC_MISSING")
        checks.append([row,test["seal"]])
    x=deepcopy(v)
    x["rows"]=dict(reversed(x["rows"].items()))
    for p in x["rows"].values():
        p["entries"]=dict(reversed(p["entries"].items()))
    require(canonical(r)==canonical(m.resolve(x,expected=digest(x))),"EC_ORDER")
    batch=[r,v,expected,checks]
    return dict(anchor=digest(batch),lines=len(checks),shared=shared,nested=sum(
                spec[1]=="ALL" for p in v["rows"].values() for spec in p["entries"].values()),
                physical=len(v["cards"]),outside=len(r["outside"]),excluded=len(r["less"]),
                named=sum(p["basis"]=="NAMED" for p in r["entries"].values()),
                group=sum(p["basis"]=="GROUP" for p in r["entries"].values()),
                collective=sum(t["count"] for t in v["sets"].values()),
                dated=len(paid),pending=len(held),activated=0,strict_grants=0),batch
