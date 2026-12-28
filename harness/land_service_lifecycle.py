"""EG. Compare sparse whole-roster windows with the earlier dense custody histories."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_availability import _reference,_idx
from land_siting import archive
from land import service,service_lifecycle as m
from land.kernel import canonical,digest,require


_PINS={
    "BM":"2b6675ddb87794355dd025b561abcd2db2a434e03ac914bbcffd69820a07efe0",
    "CK":"7f14d99a1e8dd025557c8de4938f29c63f4e08ea266bb9e9b28123fdaddefe1b",
    "ED":"bdd622a6ff437275eb57deacea6b2885c001e444b06f46e268b76651e3da9127",
    "EF":"c908b3f2182e795aa931451be6533efd05a4b06c2e42751bd94476bba02f232f",
}


def _materials():
    prior={name:archive(name,pin) for name,pin in _PINS.items()}
    cal,verified=prior["EF"][:2]
    clocks=prior["CK"][0]["direct"]
    linked={}
    counts=Counter()
    for cp,_,out,*_ in prior["ED"][3:]:
        if not out["returns"]:
            continue
        key=int(len(out["changes"])==len(cal["change"]))
        counts[key]+=1
        baseline=linked.setdefault(key,cp)["start"]["source"]
        src=cp["start"]["source"]
        require(all(src[k]==baseline[k] for k in ("cards","transfers","service"))
                and len(src["cards"])==4 and src["units"].keys()==baseline["units"].keys()
                and all(p|{"toe":0}==baseline["units"][k]|{"toe":0}
                        for k,p in src["units"].items()),"EG_SAME_TIMING")
    require(counts=={0:2,1:2},"EG_CONDITIONS")
    return prior,cal,verified,clocks,linked


def _dense(cp,prior,edits):
    book=cp["start"]["source"]
    plan=cp["start"]["plan"]
    require(cp["domain"]==service.name and digest(cp)==prior["bundle"] and
            plan==service._compile(book),"EG_PARENT_ORDERS")
    main,_=_reference(book,plan)
    alternate={k:list(xs) for k,xs in main.items()}
    owners={k:[None]*333 for k in main}
    for p,e in zip(plan,book["events"],strict=True):
        t=_idx(e["at"])
        for k in p["departed"]:
            owners[k][t:]=[p["id"]]*(333-t)
        for k,i in p["returned"].items():
            require(owners[k][t]==i,"EG_RECEIPT")
            owners[k][t:]=[None]*(333-t)
    for edit in edits:
        e,=[x for x in book["events"] if x["id"]==edit["event"]]
        left,right=_idx(e["at"]),_idx(edit["at"])
        head=edit["leader"]
        for k,p in book["units"].items():
            if k==head or p["parent"]==head:
                alternate[k][min(left,right):max(left,right)]=[
                    "AWAY" if left>right else "PRESENT"]*abs(left-right)
    require(digest(main)==prior["schedule"] and digest(alternate)==prior["notes"],"EG_CK")
    return main,alternate,owners


def _project(v,policy,cert,main,notes,holders,swaps):
    h=m.compile_history(v,expected=digest(v),policy=policy)
    timeline=m.Timeline(h,expected=h["seal"])
    require(h["entry"]==cert["seal"] and h["spans"].keys()==cert["units"].keys(),"EG_INDEX")
    status,total,final=Counter(),Counter(),Counter()
    unknown=0
    for k,p in cert["units"].items():
        first=_idx(p["at"]) if p["at"] else None
        next_id=cert["successors"].get(k)
        switch=_idx(swaps[next_id]) if next_id in swaps else 333
        for t in range(333):
            stamp=[t//3+1,t%3+1]
            owner=None
            key=None
            if first is None:
                state="HELD"
            elif t<first:
                state="BEFORE"
            else:
                key=next_id if t>=switch else k
                if key not in main:
                    state="PRESENT"
                elif main[key][t]!=notes[key][t]:
                    state="UNRESOLVED"
                    require(timeline.at(k,stamp,"SCHEDULE")["state"]==main[key][t]
                            and timeline.at(k,stamp,"NOTE")["state"]==notes[key][t],"EG_DATES")
                    unknown+=1
                else:
                    state=main[key][t]
                    owner=holders[key][t]
            actual=timeline.at(k,stamp)
            require(actual["current"]==key and actual["state"]==state and
                    actual["faces"]==(v["muster"]["rows"][key]["faces"] if key else [])
                    and actual["custody"]==owner,"EG_SLOT")
            status[state]+=1
            if state=="PRESENT":
                total[t]+=1
            if t==332:
                final[state]+=1
    require(total[0]==285 and len(total)==333 and sum(status.values())==len(h["spans"])*333
            and sum(final.values())==len(h["spans"]),"EG_EXHAUSTIVE")
    return h,dict(status=dict(status),final=dict(final),unknown=unknown,peak=max(total.values()),
                  floor=min(total.values()),counts=digest([total[t] for t in range(333)]))


def run():
    prior,cal,verified,clocks,linked=_materials()
    records=[]
    reference={}
    overlaps=set()
    for i,(cp,expected,remaining) in enumerate(prior["BM"]):
        require(len(expected)==len(cp["record"]["events"]) and remaining,"EG_LEDGER")
        stock=cp["start"]["source"]
        main,notes,holders=_dense(cp,prior["CK"][i+1],clocks)
        require(len(main)==212,"EG_CLOSED")
        overlaps.update(set(main)&set(verified["AGREE"]["pending"]))
        for assigned,swap in sorted(linked.items()):
            record,=[r for a,_,r,*_ in prior["ED"][3:] if a==swap]
            v=dict(proof=digest([_PINS,digest(cp),digest(swap)]),muster=cal,book=stock,
                   exchange=swap,changes=clocks)
            for policy,cert in sorted(verified.items()):
                h,stats=_project(v,policy,cert,main,notes,holders,record["changes"])
                require(h["changes"]==record["seal"] and not h["activated"]
                        and len(h["pending_swaps"])==1-assigned,"EG_EXCHANGE")
                label=f"{i}/{policy}"
                if label in reference:
                    require(canonical(stats)==canonical(reference[label]),"EG_ZERO_GAIN")
                else:
                    reference[label]=stats
                records.append([i,assigned,policy,h])
    require(len(records)==8 and len(overlaps)==4,"EG_COUNT")
    batch=[reference,*records]
    total=sum(sum(x["status"].values()) for x in reference.values())*len(linked)
    return dict(anchor=digest(batch),cases=len(records),unit_windows=total,
                regular=len(verified["AGREE"]["units"]),service=len(main),
                withheld=len(overlaps),gaps=sorted({x["unknown"] for x in reference.values()}),
                final={k:r["final"] for k,r in reference.items()},activated=0,strict_grants=0),batch
