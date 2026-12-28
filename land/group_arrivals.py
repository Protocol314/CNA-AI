"""EB. Resolve the scope of whole formations without cloning scheduled entries."""
from collections import defaultdict
from copy import deepcopy

from . import initial
from .entry_dates import _stamp
from .kernel import SIDES,digest,require,token


def _keys(items):
    return (type(items) is list and all(map(token,items))
            and len(items)==len(set(items)))


def _hierarchy(v):
    """Each card has exactly one ancestry in this review, including detached cards."""
    tables,cards=v["tables"],v["cards"]
    require(tables and cards and not tables.keys()&cards.keys()
            and all(token(k) and side in SIDES for k,side in tables.items()),"EB_ROOT")
    faces=set()
    sides=tables.copy()
    for k,p in cards.items():
        require(token(k) and type(p) is dict and p.keys()=={"face","side","parent","printed","hold"}
                and p["side"] in SIDES and token(p["parent"]) and token(p["face"])
                and p["face"] not in faces and (_stamp(p["printed"]) or
                p["printed"] is None and p["hold"] is not None)
                and p["hold"] in (None,"SWAP","IDENTITY","CONDITION","UNREAD"),"EB_CARD")
        faces.add(p["face"])
        sides[k]=p["side"]
    branch=defaultdict(set)
    paths={}
    for k,p in cards.items():
        path=paths[k]=[]
        node=k
        while True:
            require(node not in path and sides.get(node)==p["side"],"EB_PARENT")
            path.append(node)
            branch[node].add(k)
            if node in tables:
                break
            node=cards[node]["parent"]
    require(branch.keys()==sides.keys(),"EB_EMPTY")
    return sides,branch,paths


def _events(v,sides,branch):
    hits=defaultdict(list)
    exclusions=defaultdict(list)
    contacts=defaultdict(set)
    for i,e in sorted(v["events"].items()):
        require(token(i) and type(e) is dict and e.keys()=={"side","actor","at","mode","less"}
                and _stamp(e["at"]) and token(e["actor"]) and e["actor"] in sides
                and sides[e["actor"]]==e["side"] and _keys(e["less"]),"EB_EVENT")
        actor=e["actor"]
        only=e["mode"]=="ONLY"
        require(e["mode"]=="ALL" or only and actor in v["cards"] and not e["less"],"EB_MODE")
        group={actor} if only else branch[actor]
        less=set()
        for child in e["less"]:
            require(child!=actor and child in group,"EB_EXCLUSION")
            less.update(branch[child])
        for k in group:
            contacts[k].add(i)
            (exclusions if k in less else hits)[k].append(i)
    return hits,exclusions,contacts


def _permitted(v,branch,contacts):
    """A documented earlier OA stamp may be superseded only for a complete parent."""
    corrected={}
    seen,proofs=set(),set()
    for i,u in v["overrides"].items():
        require(i in v["events"] and type(u) is dict and u.keys()=={"members","before","proof",
                "contrast","readers","source"} and _keys(u["members"]) and _stamp(u["before"])
                and initial._hash(u["proof"]) and _keys(u["readers"]) and len(u["readers"])==2
                and all(map(initial._hash,u["readers"])) and token(u["contrast"])
                and u["contrast"] not in branch and u["contrast"] not in seen,"EB_AUTHORITY")
        seen.add(u["contrast"])
        event=v["events"][i]
        root=event["actor"]
        require(u["proof"] not in proofs and u["source"]==[i,root,event["side"],event["at"]]
                and _stamp(u["source"][3]),"EB_TARGET")
        proofs.add(u["proof"])
        require(root in v["tables"] and not event["less"] and u["before"]<event["at"]
                and len(u["members"])>=2 and set(u["members"])==branch[root],"EB_WHOLE")
        for k in u["members"]:
            p=v["cards"][k]
            require(not p["hold"] and p["printed"]==u["before"] and contacts[k]=={i},"EB_ONLY")
            corrected[k]=i
    return corrected


def _select(k,p,ids,path,excluded,events,corrected):
    claims=[]
    late=[]
    early=[]
    reason=p["hold"]
    for i in ids:
        e=events[i]
        if corrected==i or e["at"]==p["printed"]:
            claims.append(i)
        elif e["actor"]==k:
            reason=reason or "NAMED_DATE"
        elif p["printed"] is not None:
            (late if p["printed"]>e["at"] else early).append(i)
    if not claims:
        reason=reason or ("EARLY" if early else "LATER" if late else
                          "EXCLUDED" if excluded else "ABSENT")
    if len({events[i]["actor"] for i in claims})!=len(claims):
        reason=reason or "REPEATED"
    winner=basis=at=None
    if not reason:
        winner=min(claims,key=lambda i:path.index(events[i]["actor"]))
        actor=events[winner]["actor"]
        at=events[winner]["at"]
        # A distinct order for the omitted formation can bring it separately.
        # Wider membership alone cannot erase a specific exclusion on that date.
        for other in excluded:
            e=events[other]
            if e["at"]==at and any(x in path[:path.index(actor)] for x in e["less"]):
                reason="SCOPE"
                winner=at=None
                break
        if not reason:
            basis="NAMED" if actor==k else "GROUP"
    return dict(face=p["face"],side=p["side"],printed=deepcopy(p["printed"]),at=deepcopy(at),
                event=winner,basis=basis,supports=claims,excluded=excluded,
                later=late,earlier=early,reason=reason)


def resolve(v,*,expected):
    """Select one delivery event per row. No attachment or deployment is inferred."""
    require(digest(v)==expected,"EB_PIN")
    require(type(v) is dict and v.keys()=={"tables","cards","events","overrides","proof"}
            and all(type(v[k]) is dict for k in v if k!="proof")
            and initial._hash(v["proof"]),"EB_FRAME")
    sides,branch,paths=_hierarchy(v)
    hits,excluded,contacts=_events(v,sides,branch)
    corrected=_permitted(v,branch,contacts)
    entries,pending={},[]
    claimed={k:[] for k in sorted(v["events"])}
    for k,p in sorted(v["cards"].items()):
        x=_select(k,p,hits[k],paths[k],excluded[k],v["events"],corrected.get(k))
        entries[k]=x
        if x["reason"]:
            pending.append(k)
        else:
            claimed[x["event"]].append(k)
    r=dict(entries=entries,by_event=claimed,pending=pending,changed=sorted(corrected),
           proof=expected,activated=False,strict="UNRESOLVED")
    return r|dict(seal=digest(r))
