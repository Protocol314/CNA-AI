"""EE. Two private readings and conservation tests with hypothetical attendance."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_siting import archive,index,sources
from land_opening_links import _where
from land_season_clock import raw
from land_entry_dates import _AX
from land_subunit_arrivals import _EB
from land_ordinal import _BM
from land import entry_dates,engine,artillery_refit as m
from land.kernel import canonical,digest,require


_EC="a3157bcaf371be9f5dff6bf3ef0e3b844e62d4a13c7d6ef2c62dff8b3e75f97b"
_PINS={
    "first":"bb68c7e6a6e717919dd3c14719e3857e945124a6e53d043073440b4a8be24de5",
    "second":"74ba5a01cfaa735537c7ab1d2bae92a71a16f3263ff0059ae7f162b8a3c9d7b9",
    "reread":"406e0f01f27d68149d655783a0427af0546d61cbef9b974c30db9bc94ef1e7e0"
}


def _compare():
    copies=[_read("p2-ee/"+k,h) for k,h in _PINS.items()]
    require([w["reader"] for w in copies]==list(_PINS),"EE_READERS")
    a,b,r=[w["values"] for w in copies]
    def stamp(s):
        return entry_dates.read(s,sheet=True)
    first=dict(a,guns={k:[tag,n] for k,tag,n in a["guns"]},
               rest={k:[stamp(d),flag] for k,d,flag in a["rest"]})
    first["from"]=[stamp(s) for s in a["from"]]
    require(canonical(first)==canonical(b) and len(b["guns"])==9 and len(b["rest"])==5
            and not b["linked"] and b["optional"] and b["assigned"]=="ARMOURED"
            and b["complete"]=="START" and b["price"]==0 and b["offered"]==1,"EE_READINGS")
    require(r["review"]==b["rest"][r["target"]][0] and r["review"]!=r["old"]
            and len(set(r["zoom"]))==2,"EE_REREAD")
    return b


def inputs():
    data=_compare()
    ax=archive("AX",_AX)[0]
    eb,ec=[archive(code,h)[0] for code,h in (("EB",_EB),("EC",_EC))]
    oa,faces,sub,events=map(index,("oa","faces","subjects","events"))
    by={_where(o["locator"]):o["subject"] for o in oa.values() if o["role"]=="PRIMARY"}
    unit={loc:by[loc] for loc in [data["spare"],*data["rest"],*data["guns"]]}
    require(len(unit)==len(set(unit.values()))==15 and set(
        k for k in ax if ax[k]["side"]=="CW" and sub[k]["key"].endswith("RHA")
    )=={unit[t] for t in [data["spare"],*data["guns"]]},"EE_ALL")
    units,pending={},{}
    spare=unit[data["spare"]]
    for key,uid in unit.items():
        p=ax[uid]
        o,f=oa[p["row"]],faces[p["physical"]]
        require(_where(o["locator"])==key and o["subject"]==f["subject"]==uid
                and o["at"]==p["at"] and f["primary"] and p["side"]=="CW"
                and not p["activated"] and (f["status"]=="AGREE" or
                f["status"]=="REVIEW_MATCH" and f["reread"]=="COUNTER-7B"),"EE_ID")
        if key in data["guns"]:
            if p["direct"]:
                e=events[p["direct"]]
                require(e["subject"]==uid and e["kind"] in ("initial","arrive")
                        and e["at"]==p["at"] and not e["applied"],"EE_ORIGIN")
            else:
                ref,=[src["entries"][uid] for src in (eb,ec) if uid in src["entries"]]
                require(ref["basis"]=="GROUP" and ref["at"]==p["at"]
                        and ref["face"]==p["physical"],"EE_MEMBER")
            model,n=data["guns"][key]
            units[uid]=dict(side="CW",role="HORSE",first=p["at"],face=p["physical"],
                            assigned="trial",attached=None,site=data["site"],live=True,
                            stock={model:n})
        else:
            require(not p["direct"] and not p["groups"] and uid not in eb["entries"]
                    and not any(e["subject"]==uid and e["kind"] in ("initial","arrive")
                                for e in events.values()),"EE_NO_ENTRY")
            if uid==spare:
                require(p["at"]==data["from"][0] and uid not in ec["entries"],"EE_ASSET")
                continue
            at,mode=data["rest"][key]
            require(at==p["at"] and (mode=="EXCLUDED" and
                    ec["entries"][uid]["reason"]=="EXCLUDED" or mode=="LATER" and
                    (ec["entries"][uid]["reason"]=="LATER" if uid in ec["entries"] else
                     _late(o,oa,events)) or mode=="NONE" and uid not in ec["entries"]),"EE_MISSING")
            pending[uid]=[p["physical"],p["at"],mode]
    early,normal=data["from"]
    dates=raw()
    require(dates["dates"][early[0]-1][:2]==dates["dates"][normal[0]-1][:2],"EE_MONTH")
    limits=dict(origin="25",result="SP",cap=data["cap"],weeks=data["weeks"],
                base=unit[data["base"]],early=early,normal=normal,site=data["site"],
                face=ax[spare]["physical"])
    proof=digest([sources(),_AX,_EB,_EC,_PINS,dates["proof"],pending])
    return units,limits,spare,pending,proof


def _late(o,oa,events):
    # A parent in the initial position withdrew before this entry's printed date.
    parents={u["subject"] for u in oa.values() if u["table"]==o["table"] and u["at"]==[1,1]
             and u["role"]=="PRIMARY" and u["locator"][-1]<o["locator"][-1]}
    head=archive("BM",_BM)[0][0]["start"]["source"]["units"][o["subject"]]["parent"]
    require(head in parents and any(w["subject"]==head and w["kind"]=="initial"
                                   for w in events.values()),"EE_BRIGADE")
    pairs=[(w,b) for w in events.values() if w["subject"]==head and w["kind"]=="withdraw"
           and w["at"]<o["at"] for b in events.values() if b["kind"]=="return"
           and b["subject"]==w["subject"] and w["id"] in b["predecessors"] and o["at"]<b["at"]]
    return len(pairs)==1


def _os(t):
    return [t//3+1,t%3+1]


def _num(at):
    return at[0]*3+at[1]-4


def _series(units,lim,proof):
    data=dict(proof=proof,limits=lim,roster=units,
              terms=digest([proof,lim,units[lim["base"]]["face"]]),heads={
              "trial":dict(parent=None,role="ARMOUR",active=True)},
              facts={k:[] for k in units},basis="AGREE")
    runs=[]
    delta=3*lim["weeks"]
    approved=0
    for t in range(333):
        data["start"]=_os(t)
        for policy in ("CLOSE","HANDOFF","AGREE"):
            data["basis"]=policy
            s=m.opening(data,expected=digest(data))
            allowed=sorted(args for act,args in m.choices(s,"CW") if act=="begin")
            expected=[]
            for k,p in sorted(units.items()):
                first=_num(p["first"])
                least=_num(lim["early" if k==lim["base"] else "normal"])
                low=max(first,least-delta+int(policy!="HANDOFF"))
                high=333-delta-int(policy!="CLOSE")
                if low<=t<=high and lim["origin"] in p["stock"]:
                    expected.append([k])
            require(allowed==expected,"EE_DATES")
            approved+=len(expected)
            runs.append([t,policy,expected])
    return runs,approved


def _trial(uid,units,lim,proof,loss,swap):
    unit=units[uid]
    threshold=lim["early" if uid==lim["base"] else "normal"]
    length=lim["weeks"]*3
    t=_num(threshold)+1-length
    trace=[dict(unit=uid,at=_os(t+i),site=lim["site"],live=True,
                loss=loss if i==length//2 else 0)
           for i in range(length)]
    for x in trace:
        x["proof"]=digest([proof,uid,unit["face"],x["at"],x["site"],True,x["loss"]])
    stock=unit["stock"][lim["origin"]]
    v=dict(proof=proof,terms=digest([proof,lim,units[lim["base"]]["face"]]),
           roster={lim["base"]:units[lim["base"]],uid:unit},limits=lim,start=_os(t),basis="AGREE",
           facts={lim["base"]:[],uid:trace},heads={"trial":dict(parent=None,role="ARMOUR",active=True)})
    g=engine.Engine(m.name,m.opening(v,expected=digest(v)),17)
    g.submit("start",0,"CW","begin",[uid])
    for i in range(length):
        require(g.candidates("CW")==[["post",[_os(t+i)]]],"EE_NEXT")
        g.submit(f"slot-{i}",i+1,"CW","post",[_os(t+i)])
        require(g.state["remaining"]==stock-(loss if i>=length//2 else 0),"EE_TEST_BALANCE")
    g.submit("final",length+1,"CW","finish",[swap])
    cp=g.checkpoint()
    r=m.release(cp,expected=digest(cp))
    require(r["unit"]==uid and r["closed"]==threshold and r["available"]==_os(t+length)
            and r["previous"]==unit["face"] and r["current"]==(lim["face"] if swap else unit["face"])
            and r["stock"]=={lim["result"]:stock} and r["restored"]==loss and not r["spent"]
            and not r["activated"] and not cp["record"]["cursor"],"EE_ORACLE")
    return [cp,r]


def run():
    units,lim,spare,pending,proof=inputs()
    series,allowed=_series(units,lim,proof)
    fixtures=[]
    total=0
    for uid,p in sorted(units.items()):
        n=p["stock"].get(lim["origin"],0)
        if n:
            total+=n
            for i in (0,n//2,n):
                fixtures.append(_trial(uid,units,lim,proof,i,i!=0))
    rows=[units,lim,spare,pending,series,fixtures]
    return dict(anchor=digest(rows),regiments=len(units),eligible=len(fixtures)//3,
                dated=len(series)*len(units),eligible_windows=allowed,material=total,
                cases=len(fixtures),commands=sum(len(c["record"]["events"]) for c,r in fixtures),
                pending=len(pending),reread=1,optional=1,added=0,strict_grants=0,activated=0),rows
