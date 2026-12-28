"""EV. First scenario arrivals, with stationary city occupants and no stack discounts."""
from collections import defaultdict
from copy import deepcopy

from . import counter_sizes,hierarchy,initial,opening_ready,opening_stacks,sheet_distance,site_orders
from .kernel import canonical,digest,integer,require,token


def _room(v):
    b,w=v["base"],v["stacks"]
    army=w["army"]["units"]
    require(canonical({k:z["unit"] for k,z in b["units"].items()})==canonical(army),
            "EV_LAYOUT")
    stop=opening_stacks.review(w,expected=digest(w))
    require(stop["seal"]==b["stop"] and all(o["status"] in ("FIT","BOX")
            for o in stop["sites"].values()),"EV_PRIOR")
    label=v["city"]
    require(token(label),"EV_CITY")
    sites=b["depots"]["CW"]["unlimited"][label]
    require(site_orders._ids(sites) and sites,"EV_PORT")
    tiles={sheet_distance.position(v["grid"],at):at for at in sites}
    require(len(tiles)==len(sites),"EV_DUPLICATE")
    for k,u in army.items():
        if u["at"].startswith("BOX/"):
            continue
        at=tiles.get(sheet_distance.position(v["grid"],u["at"]))
        require(at is None or at==u["at"] and u["side"]=="CW","EV_ENEMY")
    g=w["ground"]
    limit=g["scale"]["city"]
    space={}
    for at in sorted(sites):
        require(g["first"][at][0]==g["second"][at][0]=="CITY","EV_TERRAIN")
        row=stop["sites"].get(at)
        if row:
            require(row["limits"]==[limit] and row["outcomes"],"EV_STACK")
        space[at]=limit-max((n for n,_ in row["outcomes"]),default=0) if row else limit
    return space


def _identity(v):
    b,e=v["base"],v["entries"]
    require(all(opening_ready._sealed(t) and t["activated"] is False
                and t["strict"]=="UNRESOLVED" for t in (b,e))
            and e["manifest"]==b["seal"] and e["initial"]==sorted(b["units"])
            and e["history"]==b["parents"]["history"] and initial._hash(e["window"]),
            "EV_LINK")
    require(initial._hash(e["history"]) and canonical(b["date"])==canonical([1,1])
            and e["pending"]==b["deferred"]
            and canonical(b["omitted"])==canonical(v["stacks"]["nonland"])
            and type(e["future"]) is type(e["pending"]) is list
            and site_orders._ids(e["initial"]+list(e["units"])+list(b["omitted"])
                                 +e["pending"]+e["future"]),"EV_POPULATION")
    a,other=v["first"],v["second"]
    require(type(v["readers"]) is list and len(v["readers"])==2
            and all(map(initial._hash,v["readers"])) and v["readers"][0]!=v["readers"][1]
            and type(a) is dict and type(other) is dict and a is not other
            and canonical(a)==canonical(other) and a and a.keys()==e["units"].keys()
            and not a.keys()&b["units"].keys() and "?" not in a and "?" not in b["units"],
            "EV_READINGS")
    history={k:z["unit"] for k,z in b["units"].items()}
    faces={u["physical"] for u in history.values()}
    faces.update(x["physical"] for x in v["stacks"]["nonland"].values())
    raw=e["calendar"]
    require(type(raw) is list and 0<len(raw)<333 and len(raw)%3==0 and raw[0]==[]
            and type(e["trucks"]) is list and len(e["trucks"])==len(raw),"EV_SCOPE")
    w=v["stacks"]["army"]["weights"]["chart"]
    for i,ids in enumerate(raw):
        trucks=e["trucks"][i]
        require(site_orders._ids(ids) and ids==sorted(ids) and type(trucks) is list
                and len(trucks)==3 and all(integer(x) for x in trucks)
                and (ids or not any(trucks)),"EV_BATCH")
        for k in ids:
            u=e["units"][k]
            level=u["level"]
            tag=u["grade"]
            require(k not in history and u["side"]=="CW" and token(u["face"])
                    and u["face"] not in faces and tag in counter_sizes._GRADES
                    and level==("brigade" if tag=="super" else tag)
                    and u["hq"] is (level=="brigade") and level!="division"
                    and integer(u["stack"]) and u["stack"]==w[counter_sizes._GRADES.index(tag)]
                    and canonical(u["at"])==canonical([i//3+1,i%3+1]),"EV_UNIT")
            faces.add(u["face"])
            history[k]=dict(side=u["side"],level=level,kind="hq" if u["hq"] else "line")
        for k in ids:
            p=a[k]
            require((p=="?")==("UNRESOLVED" in e["units"][k]["notes"]),"EV_HOLD")
            if p is not None and p!="?":
                require(token(p) and p in history and history[p]["kind"]=="hq","EV_PARENT")
                hierarchy._parent(history,k,"assigned",p)
    require(history.keys()==a.keys()|b["units"].keys(),"EV_COUNT")


def _waves(v,style):
    e,parents=v["entries"],v["first"]
    units=e["units"]
    waves=[]
    for ids in e["calendar"]:
        clusters=defaultdict(list)
        for k in ids:
            p=parents[k]
            # A newly arriving HQ anchors its own party, even if assigned
            # to a division already on the board. No remote attachment.
            grouping=k if units[k]["hq"] or p in (None,"?") else p
            clusters[grouping].append(k)
        groups=[]
        for root,members in sorted(clusters.items(),key=lambda x:x[1]):
            children=[k for k in members if k!=root]
            linked=children if root in ids and style=="JOIN" else []
            if linked:
                points=units[root]["stack"]
            else:
                points=sum(units[k]["stack"] for k in members if not units[k]["hq"])
            groups.append(dict(members=members,attached=linked,reserve=points,landing=0))
        waves.append(groups)
    return waves


def _search(free,waves,budget):
    # Equal loads on different labelled sites are distinct. Merge prefixes
    # only when both remaining room and the current wave's used sites agree.
    states={(tuple(free.values()),0):(1,())}
    probes=0
    for wave in waves:
        for pos,g in enumerate(wave):
            after={}
            cost=g["reserve"]
            for (room,used),(count,path) in states.items():
                for i,available in enumerate(room):
                    if probes==budget:
                        return "LIMIT",None,(),probes
                    probes+=1
                    bit=1<<i
                    if available<cost or used&bit:
                        continue
                    left=room[:i]+(available-cost,)+room[i+1:]
                    index=left,0 if pos+1==len(wave) else used|bit
                    n,earliest=after.get(index,(0,path+(i,)))
                    after[index]=n+count,min(earliest,path+(i,))
            if not after:
                return "HELD",0,(),probes
            states=after
    n=sum(x for x,_ in states.values())
    return "FOUND",n,min(p for _,p in states.values()),probes


def plan(v,*,expected,style,budget):
    """Count strictly separated witnesses for one attachment policy, no activation."""
    require(type(v) is dict and v.keys()=={"base","entries","first","second","stacks",
            "grid","readers","city"} and digest(v)==expected and style in ("JOIN","SEPARATE")
            and integer(budget,1),"EV_REQUEST")
    try:
        _identity(v)
        space=_room(v)
        waves=_waves(v,style)
        status,count,path,spent=_search(space,waves,budget)
        e=v["entries"]
        left=space.copy()
        if status=="FOUND":
            sites=list(space)
            rows=[g for wave in waves for g in wave]
            for i,g in zip(path,rows,strict=True):
                g["at"]=sites[i]
                left[sites[i]]-=g["reserve"]
        else:
            waves=[]
        out=dict(proof=expected,manifest=e["manifest"],window=e["window"],source=e["seal"],
                 status=status,style=style,paths=count,budget=budget,probes=spent,waves=waves,
                 free=space,left=left,trucks=deepcopy(e["trucks"]),assigned=v["first"].copy(),
                 held=sorted(k for k,p in v["first"].items() if p=="?"),
                 strict="UNRESOLVED",activated=False)
        return out|dict(seal=digest(out))
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError("EV_SCHEMA") from exc
