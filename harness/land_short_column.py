"""EW. Local-only paired trials on the first scenario's actual entry ledger and sites."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_opening_roads import inputs as roads,_oracle
from land_opening_march import _ES,inputs as route
from land_season_clock import raw
from land_scenarios import _windows
from land_short_placement import inputs as entries
from land_terrain import _tables
from land_siting import archive
from land import engine,short_column as m
from land.kernel import SIDES,canonical,digest,require


_ET="715a558371640404f316e3dfb760935f04204c2b4d71b3d97b0b66488d4e63f4"
_EV="65f79aefd66e73b53262953a568d5ac394b6519582da9168f55eba6c328a1249"


def inputs():
    calendar=raw()
    w=_windows()[0]["60.22"]
    t=_tables()[0]
    rates={k:t[k] for k in ("faces","cw","ax")}
    begin=archive("ET",_ET)[8]
    tickets={(tuple(t),mode):v for t,mode,v in route() if t[1]==0}
    options=archive("EV",_EV)
    for tags,v in entries():
        for ident,mode,p in begin:
            if tags!=ident:
                continue
            style={"WALK":"JOIN","LIFT":"SEPARATE"}[mode]
            a,=[q for label,q in options if label==tags and q["style"]==style]
            yield tags,mode,dict(entry=v,admission=a,march=p,window=w,climate=calendar,
                                 ticket=tickets[tuple(tags),mode],table=rates)


def _send(h,op,args=None):
    actor=h.state["actor"]
    h.submit("w"+str(h.version),h.version,actor,op,[] if args is None else args)


def _drive(p,seed,adjacency,quotes):
    h=engine.Engine(m.name,m.opening(p,expected=p["seal"]),seed)
    rules=p["march"]["area"]["rules"]
    cap=Fraction(p["march"]["cap"])
    cpa=p["march"]["cpa"]
    count=0
    for i,lead in enumerate(list(SIDES)*(p["window"]["length"]//2)):
        if i and not i%3:
            _send(h,"INITIATIVE")
        _send(h,"FIRST",[lead])
        _send(h,"WEATHER")
        if h.state["phase"]=="ARRIVE":
            _send(h,"ARRIVE")
        for who in (lead,"CW" if lead=="AX" else "AX"):
            require(h.state["actor"]==who,"EW_ACTIVE")
            if who=="CW" and i%4!=1:
                s=h.state
                price=quotes[s["sky"]["local"]]
                paid=Fraction()
                at=s["at"]
                for j in range(8 if not i%4 else i%5+1):
                    if h.state["cohesion"]<=rules["collapse"]:
                        break
                    offers=[]
                    for dest,via in adjacency[at]:
                        q=paid+price[at,dest,via]
                        if q<=cap and (q<=cpa or q.denominator==1):
                            offers.append((q,dest,via))
                    if not offers:
                        break
                    index=(seed+count)%len(offers)
                    paid,at,via=sorted(offers)[index]
                    _send(h,"STEP",[at,via])
                    count+=1
            _send(h,"STOP")
    require(h.state["phase"]=="END" and not h.disposition().ranked and not h.disposition().strict
            and not any(h.candidates(side) for side in SIDES),"EW_TERMINAL")
    return h.checkpoint()


def _dice(cp):
    cursor=0
    for event in cp["record"]["events"]:
        dice=[]
        for d in event["draws"]:
            value=sha256(("land/v1/%d/%d"%(cp["seed"],cursor)).encode()).digest()[0]
            accepted=value<(256//6)*6
            require(d==dict(index=cursor,faces=6,accepted=accepted,raw=value),"EW_RANDOM")
            if accepted:
                dice.append(value%6+1)
            cursor+=1
        require(event["action"] in ("INITIATIVE","WEATHER") or not dice,"EW_UNEXPECTED_ROLL")
        yield event,dice
    require(cursor==cp["record"]["cursor"],"EW_INDEX")


def _verify(v,cp,out,quotes):
    e=v["entry"]["entries"]
    b=v["entry"]["base"]
    col=v["march"]
    climate=v["climate"]
    rules=climate["rules"]
    events=iter(_dice(cp))
    winner="AX"
    positions={k:x["unit"]["at"] for k,x in b["units"].items()}
    at=col["origin"]
    moving=col["member"]
    cohesion=0
    counts=Counter()
    for i,w in enumerate(out["periods"]):
        turn=i//3+1
        scores=[]
        if turn>1 and i%3==0:
            x,dice=next(events)
            require(x["actor"]=="AX" and x["action"]=="INITIATIVE" and dice and not len(dice)%2,
                    "EW_ROLL")
            table=v["table"]
            ally,=[val for first,last,val in table["cw"] if first<=turn<=last]
            scores=[[a+table["ax"]["other"],b+ally] for a,b in zip(dice[::2],dice[1::2],strict=True)]
            require(all(a==b for a,b in scores[:-1]) and scores[-1][0]!=scores[-1][1],"EW_TIE")
            counts["ties"]+=len(scores)-1
            winner=SIDES[int(scores[-1][0]<scores[-1][1])]
        first=SIDES[i%2]
        x,_=next(events)
        require(x["action"]=="FIRST" and x["actor"]==winner and x["args"]==[first]
                and w["holder"]==winner and w["first"]==first and w["scores"]==scores
                and w["date"]==[turn,i%3+1],"EW_WINNER")
        x,dice=next(events)
        season,=[k for k,t in climate["calendar"].items() if any(a<=turn<=b for a,b in t)]
        n=10*dice[0]+dice[1]
        sky,=[k for k,(a,z) in rules["weather"][season].items() if a<=n<=z]
        storm=sky in ("sand","rain")
        zone=rules["zones"][dice[-1]-1] if storm else "ABCDE"
        local=sky if at[0] in zone else "normal"
        require(x["actor"]==winner and x["action"]=="WEATHER" and len(dice)==2+int(storm)
                and w["sky"]==dict(dice=dice,weather=sky,local=local,area=zone,season=season),
                "EW_CLIMATE")
        counts[local]+=1
        due=sorted(k for k,z in e["units"].items() if z["at"]==w["date"])
        require(due==w["arrivals"],"EW_SCHEDULE")
        if due:
            x,_=next(events)
            require(x["action"]=="ARRIVE" and x["actor"]=="CW","EW_ARRIVAL")
            for part in v["admission"]["waves"][i]:
                for k in part["members"]:
                    positions[k]=part["at"]
                    require(k in due and out["entered"][k]["at"]==positions[k]
                            and out["entered"][k]["entered"]==i,"EW_POSITION")
        paid=Fraction()
        before=cohesion
        for who in (first,SIDES[1-i%2]):
            if who=="CW":
                for t in w["steps"]:
                    x,_=next(events)
                    dest,via=x["args"]
                    cost=quotes[local][at,dest,via]
                    require(x["action"]=="STEP" and x["actor"]==who and
                            cohesion>col["area"]["rules"]["collapse"],"EW_WALK")
                    paid+=cost
                    excess=max(Fraction(),paid-col["cpa"])
                    require(excess.denominator==1 and paid<=Fraction(col["cap"]),"EW_LIMIT")
                    cohesion=before-int(excess)
                    require(t==dict(origin=at,at=dest,way=via,cost=str(cost),spent=str(paid),
                                    cohesion=cohesion),"EW_DEBIT")
                    at=dest
                    counts["steps"]+=1
            x,_=next(events)
            require(x["action"]=="STOP" and x["actor"]==who,"EW_STOP")
        if not paid and cohesion<0:
            cohesion=min(0,cohesion+col["area"]["rules"]["idle_gain"])
            counts["recovery"]+=1
        counts["exceeded"]+=paid>col["cpa"]
        require(w["spent"]==str(paid) and w["at"]==at and w["cohesion"]==cohesion,"EW_CLOSE")
    positions[moving]=at
    require(next(events,None) is None and out["positions"]==positions and len(positions)==306
            and out["portions"]==36 and out["stop"]==v["window"]["stop"]
            and out["received"]==list(map(sum,zip(*e["trucks"],strict=True))),"EW_DONE")
    return counts


def run():
    starts=archive("ES",_ES)
    readings,rows,_=roads()
    quotes={k:_oracle(readings,rows,k)[1] for k in ("normal","rain","hot","sand")}
    adjacency={a:sorted((y,z) for x,y,z in quotes["normal"] if x==a)
               for a in starts[1]["board"]["cells"]}
    results=[]
    periods=orders=draws=0
    counts=Counter()
    for j,(tags,mode,v) in enumerate(inputs()):
        p=m.bind(v,expected=digest(v))
        require(p["march"]["area"]["seal"]==starts[1]["seal"] and p["initial"]==285,"EW_REGION")
        cp=_drive(p,100+j//2,adjacency,quotes)
        out=m.release(v,cp,expected=digest(cp))
        counts.update(_verify(v,cp,out,quotes))
        if j%2:
            require(results[-1][0]==tags and results[-1][1]!=mode and
                    canonical(results[-1][-1]["periods"])==canonical(out["periods"]),"EW_PAIRS")
        orders+=len(cp["record"]["events"])
        periods+=len(out["periods"])
        draws+=cp["record"]["cursor"]
        results.append([tags,mode,cp,out])
    require(len(results)==8 and periods==144,"EW_CASES")
    return dict(anchor=digest(results),cases=len(results),periods=periods,portions=periods*2,
                orders=orders,draws=draws,counts=dict(counts),observed=len(out["positions"]),
                scores=0,activated=0,strict_grants=0),results
