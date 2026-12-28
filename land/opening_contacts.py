"""EZ. Necessary size conditions for hostile control along the opening frontier."""
from collections import defaultdict

from . import opening_ready,opening_stacks,sheet_distance,short_column,site_orders
from .kernel import SIDES,canonical,digest,integer,require,token


_NEIGHBORS=((0,-2),(0,2),(-1,-1),(-1,1),(1,-1),(1,1))


def _fronts(grid,sites):
    index={}
    for at in sorted(sites):
        spot=sheet_distance.position(grid,at)
        require(spot not in index,"UNRESOLVED_EZ_ALIAS")
        index[spot]=at
    pairs=[]
    for (r,x),at in index.items():
        if sites[at]["side"]=="AX":
            for dr,dx in _NEIGHBORS:
                other=index.get((r+dr,x+dx))
                if other and sites[other]["side"]=="CW":
                    pairs.append([at,other])
    return sorted(pairs)


def _roots(q):
    b=q["base"]
    pieces={}
    for k,t in b["units"].items():
        u=t["unit"]
        root=t["controller"]
        parent=b["units"][root]["unit"]
        require(u["at"]==parent["at"] and u["side"]==parent["side"],"EZ_LINK")
        if root==k:
            weights=b["roots"][k]
            require(weights and all(integer(w) for w in weights),"EZ_WEIGHTS")
            pieces[k]=dict(side=u["side"],at=u["at"],upper=max(weights),members=[])
    for k,t in sorted(b["units"].items()):
        pieces[t["controller"]]["members"].append(k)
    return pieces


def _sites(roots):
    by=defaultdict(list)
    taken=set()
    for k,v in roots.items():
        ids=v["members"]
        require(token(k) and v["side"] in SIDES and integer(v["upper"]) and type(ids) is list
                and k in ids and all(map(token,ids)) and len(ids)==len(set(ids))
                and taken.isdisjoint(ids) and token(v["at"]),"EZ_ROSTER")
        taken.update(ids)
        if v["at"].startswith("BOX/"):
            label=v["at"][4:]
            require(v["side"]=="AX" and token(label) and "/" not in label
                    and site_orders._location([label])=="NAME","EZ_BOX")
            continue
        by[v["at"]].append(k)
    sites={}
    for at,keys in sorted(by.items()):
        sides={roots[k]["side"] for k in keys}
        require(len(sides)==1 and sides<=set(SIDES),"EZ_OCCUPIED")
        sites[at]=dict(side=next(iter(sides)),roots=sorted(keys),
                       members=sorted(u for k in keys for u in roots[k]["members"]),
                       upper=sum(roots[k]["upper"] for k in keys))
    return sites


def _review(grid,pieces,rules):
    sites=_sites(pieces)
    pairs=_fronts(grid,sites)
    require(not pairs or integer(rules.get("zoc_stack")),"EZ_LIMIT")
    # No strength, morale, terrain or exemption can qualify a smaller stack.
    # Keep both directions. The opposite player will also have a movement turn.
    fringe={k:sites[k] for k in sorted({site for pair in pairs for site in pair})}
    excluded=[]
    pending=[]
    for x,y in pairs:
        for source,target in ((x,y),(y,x)):
            store=excluded if sites[source]["upper"]<=rules["zoc_stack"] else pending
            store.append([source,target])
    return dict(pairs=pairs,fringe=fringe,excluded=excluded,pending=pending)


def snapshot(ticket):
    """Extract opening evidence only. Transport and movement are separate decisions."""
    return dict(ready=ticket["source"]["source"],stacks=ticket["stacks"],
                grid=ticket["grid"],rules=ticket["area"]["rules"])


def opening(v,*,expected):
    require(type(v) is dict and v.keys()=={"ready","stacks","grid","rules"}
            and type(v["rules"]) is dict and digest(v)==expected,"EZ_PIN")
    try:
        q,w=v["ready"],v["stacks"]
        s=opening_ready.screen(q,expected=digest(q))
        b=q["base"]
        stop=opening_stacks.review(w,expected=digest(w))
        require(stop["seal"]==b["stop"] and canonical(w["army"])==canonical(q["army"])
                and all(row["status"] in ("FIT","BOX") for row in stop["sites"].values())
                and canonical(w["services"])==canonical(
                    {k:r["service"] for k,r in b["units"].items()}),"EZ_STOP")
        sheet_distance._grid(v["grid"])
        report=_review(v["grid"],_roots(q),v["rules"])
        out=dict(proof=expected,manifest=s["manifest"],opening=report,
                 activated=False,strict="UNRESOLVED")
        return out|dict(seal=digest(out))
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError("EZ_INPUT") from exc


def audit(v,cp,*,expected):
    """Rebind the EW trial. Scan every step, reinforcement wave and closed OS."""
    result=short_column.release(v,cp,expected=expected)
    ticket=v["ticket"]
    q=ticket["source"]["source"]
    grid=ticket["grid"]
    rules=ticket["area"]["rules"]
    pieces=_roots(q)
    entry=v["entry"]["entries"]["units"]
    moving=ticket["member"]
    require(pieces[moving]["members"]==[moving],"EZ_MARCH")
    rows=[]
    def take(date,event):
        record=_review(grid,pieces,rules)
        rows.append(dict(date=list(date),event=event,fingerprint=digest(record),count=len(record["pairs"]),
                         pending=len(record["pending"])))
    start=_review(grid,pieces,rules)
    take(v["window"]["start"],"START")
    for i,t in enumerate(result["periods"]):
        wave=v["admission"]["waves"][i]
        if wave:
            for group in wave:
                for k in group["members"]:
                    receipt=result["entered"][k]
                    require(receipt["at"]==group["at"] and receipt["entered"]==i
                            and entry[k]["side"]=="CW" and k not in pieces,"EZ_ARRIVALS")
                    if receipt["attached"] is None:
                        pieces[k]=dict(side="CW",at=group["at"],upper=entry[k]["stack"],
                                       members=sorted([k]+[p for p in group["attached"]
                                                if result["entered"][p]["attached"]==k]))
            take(t["date"],"ARRIVE")
        for leg in t["steps"]:
            require(pieces[moving]["at"]==leg["origin"],"EZ_WALK")
            pieces[moving]["at"]=leg["at"]
            take(t["date"],"STEP")
        require(pieces[moving]["at"]==t["at"],"EZ_STOP")
        take(t["date"],"CLOSE")
    people=[k for row in pieces.values() for k in row["members"]]
    require(len(people)==len(set(people)) and result["positions"]=={
        k:p["at"] for p in pieces.values() for k in p["members"]},"EZ_CENSUS")
    out=dict(proof=expected,opening=start,records=rows,unchanged=all(
             x["fingerprint"]==rows[0]["fingerprint"] for x in rows),
             activated=False,strict="UNRESOLVED")
    return out|dict(seal=digest(out))
