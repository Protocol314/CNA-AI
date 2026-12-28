"""DX. Re-submit every placement decision and audit the changed trees."""
from collections import Counter
from copy import deepcopy
from itertools import combinations
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import land_site_orders as choices
from land_siting import archive
from land_opening_grades import _army
from land_opening_links import _build,_readings
from land_extra_attachments import inputs as prior
from land import deployment_search as m,engine,site_orders,opening_links
from land import extra_attachments,formation_chart,opening_grades,opening_stacks
from land.kernel import SIDES,canonical,digest,require

_DW="341499cd74b16223f8edb0ba7c4e5a8694ef2449df2c6c6643cbdd00fd8e6229"
_BK="5ecf86902a8781933ab09b899d50df949041642eca005cf0149da410e89be714"
_DS="7b82d0a85ad827dc44919277328abf7f5f2c09edf8836548c812c6a39cb4cb13"
_DT="1c8c7883adeef5634d1687373aa9d39d7dde0967310b78077f37583e9baf16e0"


def _replay(raw,reader,seed,places):
    initial=site_orders.opening(raw,expected=choices._INPUT)
    game=engine.Engine(site_orders.name,initial,seed)
    for side in SIDES:
        while menu:=game.candidates(side):
            k=menu[0][1][0]
            action,args=next(pair for pair in menu if pair[1]==[k,places[k]])
            game.submit("dx-"+str(game.version),game.version,side,action,args)
    cp=game.checkpoint()
    state=game.state
    require(choices.audit(raw,reader,cp,seed)==state==engine.restore(cp,expected=digest(cp)).state
            and not game.disposition().strict and not game.disposition().ranked,"DX_REPLAY")
    result=site_orders.summary(state)
    require(all(r["main"]==places[k] for k,r in result.items() if k in places),"DX_PICKS")
    return [cp,result]


def _relocate(template,locations):
    out=deepcopy(template)
    for k,row in out["units"].items():
        row["at"]=locations[k]
    return out


def _bind(start,r,proposal,plan,history,dq,dp,load,reading,base,prepared,extra,slots,normal,attached):
    source=load["loadout"]["roster"]["report"]["units"]
    case=_build(proposal,history,source,dq,base,digest([r["proof"],r["final"]]),reading)
    # A nominal subordinate originally detached must not be reunited by
    # accident just because both end up eligible for the same location.
    loc=r["locations"]
    case["detached"]=[k for k,row in plan["units"].items() if row["assigned"]
                      and row["attached"] is None and loc[k]==loc[row["assigned"]]]
    after=opening_links.project(case,expected=digest(case))
    require(after["groups"]==plan["groups"] and after["parts"]==plan["parts"]
            and after["units"]==_relocate(plan,loc)["units"],"DX_LINKS")
    chart=_relocate(prepared,loc)
    a=formation_chart.inspect(chart,expected=digest(chart))
    updated=_relocate(extra,loc)
    b=extra_attachments.audit(updated,expected=digest(updated))
    require(a["heads"]==normal["heads"] and b["reports"]==attached["reports"],"DX_HQ")
    beginning=start["army"]
    new=_army(after,dq,dp,load,beginning["singles"],a,slots,"super",base)
    require(new==_relocate(beginning,loc)["units"],"DX_ARMY")
    trial=start|dict(army=beginning|dict(units=new))
    grade=opening_grades.assess(trial["army"],expected=digest(trial["army"]))
    result=opening_stacks.review(trial,expected=digest(trial))
    require(result["seal"]==r["final"] and grade["seal"]==result["grades"]
            and all(x["status"] in ("FIT","BOX") for x in result["sites"].values()),"DX_STOP")
    return dict(plan=after,army=trial["army"],normal=a["seal"],extra=b["seal"],
                grade=grade,stop=result)


def _bound(w,groups,original,weights,locked):
    """Minimum physical departures needed to shed the excess, ignoring destinations."""
    sites={}
    for at,r in original["sites"].items():
        if r["status"]!="OVER":
            continue
        limit,=r["limits"]
        (points,companies),=r["outcomes"]
        ground=w["ground"]
        terrain,_,facility=ground["first"][at]
        require(points>limit and not companies and ground["second"][at]==ground["first"][at],
                "DX_SURPLUS")
        options=[]
        for k in r["pieces"]:
            g=groups[k]
            if any(i in locked or len(ground["menus"].get(i,[]))<=1 for i in g):
                continue
            s=w["services"][k]
            # A city ignores every pure AA. With no eligible departing
            # counters, a limited strip or field cannot release extra slots.
            require(not s["marked"] and not s["zero_plus"]
                    and (not s["pure"] or facility not in ("AIRFIELD","STRIP")
                         or terrain=="CITY"),"DX_ALLOWANCE")
            options.append((len(g),max(weights[k])))
        require(len(options)<=16,"DX_ENUMERATION")
        lower=min((sum(size for size,_ in seq),n)
                  for n in range(1,len(options)+1) for seq in combinations(options,n)
                  if sum(wt for _,wt in seq)>=points-limit)
        sites[at]=list(lower)
    return sites


def inputs():
    before,starts,_=archive("DW",_DW)
    extra,values,plans,base,dq,dp,load,regular,prepared=prior()
    require(canonical(extra)==canonical(archive("DT",_DT)[0]),"DX_EXTRA")
    slots=archive("DS",_DS)[3]
    raw,reader=choices.inputs()
    reading=_readings(load["loadout"]["roster"]["report"]["units"],base)
    bk=archive("BK",_BK)
    computed,new,events={},{},{}
    for name,w in starts.items():
        plan=plans[name]
        locked=set(base["units"])|{k for k,row in w["services"].items() if row["marked"]}
        for k,p in plan["parts"].items():
            locked.update((k,p["host"]))
        v=dict(start=w,locked=sorted(locked),forbid={},proof=digest([_DW,name]))
        r=m.solve(v,expected=digest(v),budget=25000)
        require(r["status"]=="FOUND" and r["original"]==before[name]["seal"]
                and not r["activated"] and r["strict"]=="UNRESOLVED","DX_SEARCH")
        loc=r["locations"]
        baseline=bk[int(name[0])]["proposed"]
        occupied=opening_grades.assess(w["army"],expected=digest(w["army"]))
        bound=_bound(w,plan["groups"],before[name],occupied["pieces"],locked)
        require(r["cost"]==[sum(x[i] for x in bound.values()) for i in (0,1)]
                and all(loc[k]==w["army"]["units"][k]["at"] for k in locked),"DX_LOWER")
        key=digest([name[0],loc])
        if key not in events:
            events[key]=_replay(raw,reader,int(name[0]),loc)
        cp,proposal=events[key]
        require(proposal.keys()==baseline.keys() and all(proposal[k]==(record|dict(
                main=loc.get(k,record["main"]))) for k,record in baseline.items()),"DX_UNCHANGED")
        new[name]=_bind(w,r,proposal,history=name[1]=="B",dq=dq,dp=dp,load=load,reading=reading,
                        base=base,prepared=prepared[name],extra=values[name],plan=plan,
                        slots=slots,normal=regular[name],attached=extra[name])
        computed[name]=dict(search=r,bound=bound,event=key,locked=sorted(locked))
    return new,computed,events


def run():
    new,computed,events=inputs()
    records=[new,computed,events]
    layouts={}
    for name,row in computed.items():
        r=row["search"]
        by=new[name]["stop"]["sites"]
        layouts[name]=dict(cost=r["cost"],generated=r["generated"],
                           opened=sum(k["opened"] for k in r["components"]),
                           components=len(r["components"]),sources=len(row["bound"]),
                           stops=dict(Counter(t["status"] for t in by.values())),
                           pending=sum(len(p["pending"]) for p in by.values()))
    return dict(anchor=digest(records),layouts=layouts,orders=sum(len(cp["record"]["events"])
                for cp,_ in events.values()),replayed=len(events),strict_grants=0,activated=0),records
