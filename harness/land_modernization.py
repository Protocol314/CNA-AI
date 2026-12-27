"""DF. Private comparison of equipment codes, roster and dated offers."""
from collections import Counter
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import index
from land_detachments import inputs as prior
from land_mixed import _read
from land_season_clock import raw
from land_siting import archive
from land import engine,modernization as m
from land.kernel import canonical,digest,require
from tests_land.test_modernization import rates,plan,unit,stock,head,start,send,receipt


_A = "0080c611a02bb40a261167baafdd79828d7abd0e33f6ef1dd820364ed8863217"
_B = "29eaae20eaa28882aa482c5247661bd2a161a08d5f5136481710b12cc1bfce0b"
_PLACEMENT = "5ecf86902a8781933ab09b899d50df949041642eca005cf0149da410e89be714"


def _samples(x):
    people,faces,oa,events = map(index,("subjects","faces","oa","events"))
    initial = archive("BK",_PLACEMENT)
    where = [(4,1,11),(19,1,13),(20,1,18),(20,1,19),(21,1,14),
             (6,2,10),(6,2,11),(6,2,14),(9,1,15),(14,2,2),(14,2,5)]
    rows = []
    for i,(locator,sample) in enumerate(zip(where,x["samples"],strict=True)):
        code,n,gt,os = sample
        key = ["charts-axis" if i<5 else "charts-cw",*locator]
        doc, = (p for p in oa.values() if p["locator"]==key)
        who = people[doc["subject"]]
        entry = who["entry"]
        face = faces[entry["face"]]
        require(doc["role"]=="PRIMARY" and doc["side"]==entry["side"]==who["side"]
                and [gt,os]==doc["at"]==entry["at"] and entry["oa"]==doc["id"]
                and doc["subject"]==face["a"]==face["b"]==face["subject"]==who["id"]
                and face["primary"] and not entry["applied"] and doc["uncertain"]==(i==4)
                and face["status"]==("POSSIBLE" if i==4 else "AGREE"),"DF_FACE")
        links = []
        if entry["basis"]=="CORROBORATED":
            event = events[entry["start"]]
            require(event["subject"]==who["id"] and not event["applied"]
                    and event["at"]==[gt,os] and event["kind"]==("initial" if gt==1 else "arrive"),
                    "DF_ENTRY")
            links.append(event)
        else:
            require(entry["basis"]=="OA_ONLY" and entry["start"] is None,"DF_OA")
        if gt==1:
            placements = [p["proposed"][who["id"]] for p in initial]
            require(doc["printed"]=="D" and len(placements)==2
                    and all(p["physical"]==face["id"] and p["side"]==doc["side"]
                            for p in placements),"DF_BK")
            links.extend(placements)
        if i==10:
            require(str(x["excluded"]) in doc["key"].split(".")[0],"DF_EXCEPTION")
        rows.append([doc,entry,face,links])
    require(len({r[2]["id"] for r in rows})==len(rows),"DF_PHYSICAL")
    return rows


def inputs():
    a,b = [_read("p2-df/"+k,p) for k,p in zip(("first","second"),(_A,_B),strict=True)]
    require(a["reader"]=="first" and b["reader"]=="second"
            and canonical(a["values"])==canonical(b["values"]),"DF_READINGS")
    x = a["values"]
    source,_,foot,_ = prior()
    dates = raw()
    links = _samples(x)
    require(dates["dates"][x["infantry"][0]-1]==[1942,7,1] and x["at_cap"] and not x["training"]
            and x["codes"][1]!=x["chart"][1] and x["samples"][3][0]==x["codes"][1]
            and x["samples"][1][0]==x["samples"][4][0]==x["chart"][1],"DF_CONFLICT")
    profiles = {nation:{code:["scout",*p] for code,*p in group}
                for nation,group in x["rows"].items()}
    cw = list(profiles["CW"])
    require([cw[0],cw[-1]]==x["codes"][2:] and len(cw)==len(set(cw))==len(x["rows"]["CW"])
            and set(foot).isdisjoint(cw) and x["inf_codes"]==[k for k,row in foot.items()
            if row[2:4]==x["infantry"][1:3]],"DF_INFANTRY")
    first = _read("p2-df/line","a66ef511d380cd4300ad33e27c6303ca4bba3d04415dd84057269b176361750a")
    confirm = _read("p2-df/review","5582635e1b68f48bc9acf43241c1f1e2e83515dd0ddd6cfd4e9218bbb759fc89")
    require(first["reader"]=="line" and confirm["reader"]=="review"
            and first["values"]==confirm["values"],"DF_ANTI_ARMOR")
    for (k,row),aa in zip(foot.items(),first["values"]["aa"],strict=True):
        profiles["CW"][k]=["infantry",aa,*row[2:]]
    fixed = {k:source["rules"][k] for k in rates() if k in source["rules"]}
    common = {k:x[k] for k in ("start","infantry","new","uses","inf_codes","costs")}
    def tokens(pair):
        return dict(IT=[pair[0]],DE=[pair[1]],CW=cw)
    cfg = common|fixed|dict(classes=profiles,recon=x["uses"]["IT"][-1],listed=first["values"]["listed"],
        text=tokens(x["codes"]),
        chart=tokens(x["chart"]))
    require(cfg.keys()==rates().keys() and cfg["listed"]==[x["new"][1]-1,x["new"][1]],"DF_LIST")
    proof = digest([source["proof"],dates["proof"],links,_A,_B,_PLACEMENT,first,confirm])
    return dict(rules=cfg,proof=proof),x,links


def _target(src,nation,code,*,kind=None,present=None,gt=111,mtype=None,qty=None,known=True,
            policy="COMMON",assault="COMMON",arrived=None,who="u",rounding="EXACT"):
    cfg = src["rules"]
    side = "CW" if nation=="CW" else "AX"
    row = cfg["classes"][nation].get(code)
    if kind is None:
        kind = "other" if row is None else "infantry" if row[0]=="infantry" else "recce"
    n = present or (row[4] if row else 1)
    foot = kind=="infantry"
    model = mtype or ("infantry" if foot else cfg["uses"][nation][0])
    qty = qty or (n if foot else 1)
    loc = unit(side=side,nation=nation,kind=kind,steps=n,code=code,known=known,arrived=arrived or [1,1])
    supplies = stock(nation=nation,to=who,model=model,count=qty,trained=not foot)
    return plan(**src,units={who:loc},stock={"a":supplies},offers={"fit":["IMPROVE",[["a",qty]]]},
                clock=[gt,3],side=side,policy=policy,assault=assault,rounding=rounding)


def _trial(v,expected,archive=None):
    h = start(v)
    if expected=="DENY":
        before = h.record()
        require(h.candidates(v["side"])==[["END",[]]],"DF_UNEXPECTED")
        try:
            send(h)
        except ValueError as exc:
            require(str(exc)=="ILLEGAL_ORDER" and before==h.record(),"DF_REJECT")
        else:
            raise ValueError("DF_NOT_DENIED")
    else:
        send(h)
        require((h.state["reason"] or "ALLOW")==expected,"DF_DECISION")
    if h.state["phase"]=="ORG":
        send(h,None)
    cp = h.checkpoint()
    require(not h.record()["cursor"] and not h.disposition().strict,"DF_QUALIFICATION")
    if archive is not None:
        require(engine.restore(cp,expected=digest(cp)).record()==h.record(),"DF_REPLAY")
        archive.append(cp)
    if expected.startswith("UNRESOLVED"):
        require(h.state["stock"]==v["stock"] and h.state["units"]==v["units"]
                and not h.state["receipts"],"DF_PARTIAL")
    elif expected=="ALLOW":
        k = v["stock"]["a"]["to"]
        before = v["units"][k]
        row = v["rules"]["classes"][before["nation"]][before["code"]]
        after = h.state["units"][k]
        if row[0]=="scout":
            wanted = [*v["rules"]["new"],row[3]]
            gain = int(before["steps"]<row[4])
        else:
            wanted = [row[1],*v["rules"]["infantry"][3:5]]
            gain = 0
        require(h.state["ratings"][k]==wanted and after["steps"]==before["steps"]+gain
                and h.state["stock"]["a"]["count"]==0 and after["changed"],"DF_GAIN")
    return expected


def _roster(src,x,links,runs):
    results = []
    for i,(sample,row) in enumerate(zip(x["samples"],links,strict=True)):
        code,n,gt,os = sample
        doc,entry,face,chain = row
        key = doc["subject"]
        country = "IT" if not i else "DE" if i<5 else "CW"
        for p in ("COMMON","TEXT","CHART"):
            v = _target(src,country,code,present=n,known=bool(chain),policy=p,
                        arrived=entry["at"],who=key)
            if i in (8,10):
                special = i==10
                v["units"][key]["assigned"]="parent"
                v["units"]["parent"]=head(kind="exception" if special else "infantry_division",
                                           level="brigade" if special else "division")
            if i in (2,3,8,10) or i in (1,4) and p=="TEXT":
                expect = "DENY"
            elif not chain:
                expect = "UNRESOLVED_DF_IDENTITY"
            elif i==1 and p=="COMMON":
                expect = "UNRESOLVED_DF_CODE"
            else:
                expect = "ALLOW"
            results.append([i,p,_trial(v,expect,runs)])
    return results


def _calendar(src,x):
    trials = []
    for country,codes in sorted(src["rules"]["classes"].items()):
        for code,(kind,aa,att,defense,cap) in sorted(codes.items()):
            for gt in range(1,112):
                if kind=="infantry":
                    expect = "ALLOW" if gt>=x["infantry"][0] and code in x["inf_codes"] else "DENY"
                elif gt<x["start"] or aa:
                    expect = "DENY"
                elif country=="DE":
                    expect = "UNRESOLVED_DF_CODE"
                elif att<x["new"][1]-1:
                    expect = "UNRESOLVED_DF_ATTACK"
                else:
                    expect = "ALLOW"
                v = _target(src,country,code,gt=gt)
                state = m.opening(v,expected=digest(v))
                try:
                    result = m._fill(state,"fit") or "ALLOW"
                except ValueError as exc:
                    require(str(exc) in ("DF_SCOUT_ENTRY","DF_FOOT_DATE","DF_CODE"),"DF_ERROR")
                    result = "DENY"
                require(expect==result,"DF_DATE")
                trials.append([country,code,gt,result])
    return trials


def _armor(src,x,runs):
    trials = []
    for nation,profiles in sorted(x["rows"].items()):
        for code,aa,off,defense,cap in profiles:
            for tag,steps in product(("COMMON","LISTED","ALL_ZERO"),range(1,cap+1)):
                v = _target(src,nation,code,present=steps,assault=tag,policy="CHART")
                expect = "DENY" if aa else "ALLOW"
                if not aa and off not in src["rules"]["listed"]:
                    expect = dict(COMMON="UNRESOLVED_DF_ATTACK",LISTED="DENY",ALL_ZERO="ALLOW")[tag]
                record = runs if steps==cap and tag=="COMMON" else None
                trials.append([nation,code,tag,steps,_trial(v,expect,record)])
    options = sorted({k for values in x["uses"].values() for k in values})
    for country,code in (("IT",x["chart"][0]),("DE",x["chart"][1]),("CW",x["samples"][7][0])):
        for model,kind,n,trained in product(options,("car","recce"),(1,2,3),(False,True)):
            v = _target(src,country,code,kind=kind,qty=n,mtype=model,policy="CHART")
            v["stock"]["a"]["trained"]=trained
            cost = x["costs"][(0 if model==x["uses"]["IT"][-1] else 2)+int(kind=="car")]
            ok = trained and model in x["uses"][country] and n==cost
            trials.append([country,code,model,kind,n,trained,_trial(v,"ALLOW" if ok else "DENY")])
    return trials


def _infantry(src,x,runs):
    outcomes,follow = [],[]
    for code in x["inf_codes"]:
        cap = src["rules"]["classes"]["CW"][code][-1]
        for steps in range(1,cap+1):
            for n in range(1,cap+2):
                v = _target(src,"CW",code,present=steps,qty=n,gt=x["infantry"][0])
                expect = "ALLOW" if n==steps else "DENY"
                outcomes.append([code,steps,n,_trial(v,expect,runs if n==steps else None)])
            prev = runs[-1]
            q = m.release(prev,expected=digest(prev))
            for trained in (True,False):
                delivery = stock(model="infantry",purpose="RESTORE",count=1,trained=trained)
                w = dict(prior=digest(prev),clock=[x["infantry"][0]+1,1],quiet=True,
                         arrivals={"next":delivery},offers={"fit":["RESTORE",[["next",1]]]})
                ok = trained and steps<cap
                after = m.followup(prev,w,expected=digest(prev),authorized=digest(w))
                require(after["plan"]["retired"]==["a"],"DF_SPENT")
                h = engine.Engine(m.name,after,17)
                require((["APPLY",["fit"]] in h.candidates("CW"))==ok,"DF_REPLACEMENT")
                if ok:
                    send(h)
                send(h,None)
                result = receipt(h)
                require(result["ratings"]==q["ratings"] and result["units"]["u"]["steps"]==steps+ok
                        and bool(result["stock"])!=ok,"DF_CONTINUITY")
                runs.append(h.checkpoint())
                follow.append([code,steps,w,ok])
    return outcomes,follow


def run():
    src,x,links = inputs()
    runs = []
    roster = _roster(src,x,links,runs)
    calendar = _calendar(src,x)
    armor = _armor(src,x,runs)
    foot,follow = _infantry(src,x,runs)
    records = [links,roster,calendar,armor,foot,follow,*runs]
    def totals(data):
        return dict(Counter(row[-1] for row in data))
    return dict(anchor=digest(records),profiles=sum(map(len,x["rows"].values())),subjects=len(links),
                linked=sum(bool(r[3]) for r in links),disputed=sum(r[0]["uncertain"] for r in links),
                roster=totals(roster),dates=totals(calendar),equipment=totals(armor),infantry=totals(foot),
                next_total=len(follow),restored=sum(p[-1] for p in follow),runs=len(runs),
                commands=sum(len(cp["record"]["events"]) for cp in runs),strict_grants=0),records
