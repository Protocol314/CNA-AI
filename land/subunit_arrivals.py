"""EC. Assign exclusions on shared reinforcement lines to the right formation."""
from . import group_arrivals as groups,initial
from .entry_dates import _stamp
from .kernel import SIDES,canonical,digest,integer,require,token


def _index(v):
    expected={"proof","tables","cards","rows","sets"}
    require(type(v) is dict and v.keys()==expected and initial._hash(v["proof"])
            and all(type(v[k]) is dict for k in expected-{"proof"}) and v["rows"],"EC_FRAME")
    _,branch,paths=groups._hierarchy(v)
    faces={p["face"] for p in v["cards"].values()}
    named,foreign,used=set(),{},set()
    events={}
    references={}
    for key,x in sorted(v["rows"].items()):
        require(token(key) and type(x) is dict and x.keys()=={"side","at","entries","less","group"}
                and x["side"] in SIDES and _stamp(x["at"]) and groups._keys(x["less"])
                and type(x["entries"]) is dict and (x["group"] is None or token(x["group"])
                and x["group"] in v["sets"] and x["group"] not in used),"EC_ROW")
        owners={}
        for i,pair in sorted(x["entries"].items()):
            require(token(i) and i not in events and i not in foreign and i not in v["sets"]
                    and type(pair) is list and len(pair)==2 and token(pair[0])
                    and pair[0] not in named and pair[1] in ("ALL","ONLY","OTHER"),"EC_ITEM")
            actor,mode=pair
            named.add(actor)
            if mode=="OTHER":
                require(actor not in branch and actor not in faces,"EC_OUTSIDE")
                foreign[i]=actor
                continue
            require(actor in v["cards"] and x["at"]==v["cards"][actor]["printed"]
                    and x["side"]==v["cards"][actor]["side"],"EC_NAME")
            events[i]=dict(side=x["side"],actor=actor,at=x["at"],mode=mode,less=[])
            if mode=="ALL":
                owners[actor]=i
        for k in x["less"]:
            # The scope is local to this line, even when several heads arrive together.
            require(k in paths and k not in references,"EC_LESS")
            hits=[owners[t] for t in paths[k][1:] if t in owners]
            require(len(hits)==1,"EC_OWNER")
            references[k]=hits[0]
            events[hits[0]]["less"].append(k)
        if x["group"]:
            used.add(x["group"])
        require(x["group"] or any(i in events for i in x["entries"]),"EC_EMPTY_ROW")
    require(used==v["sets"].keys(),"EC_ORPHAN")
    return events,foreign,references,named,branch


def _sets(v,events,foreign,named,branch):
    markers=set(events)|set(foreign)|set(v["sets"])
    tables,proofs=set(),set()
    for row,x in v["rows"].items():
        key=x["group"]
        if not key:
            continue
        g=v["sets"][key]
        require(type(g) is dict and g.keys()=={"proof","readers","table","members","mentions","count","source"}
                and initial._hash(g["proof"]) and g["proof"] not in proofs
                and groups._keys(g["readers"]) and len(g["readers"])==2
                and all(map(initial._hash,g["readers"])) and integer(g["count"],2)
                and groups._keys(g["members"]) and groups._keys(g["mentions"])
                and g["count"]==len(g["members"])==len(g["mentions"])
                and not markers.intersection(g["mentions"]),"EC_QUANTITY")
        p=g["table"]
        require(canonical(g["source"])==canonical([row,key,p,x["side"],x["at"],
                sorted(g["members"]),sorted(g["mentions"])]),"EC_TARGET")
        require(token(p) and p in v["tables"] and p not in tables and v["tables"][p]==x["side"]
                and branch[p]==set(g["members"]) and not named.intersection(branch[p])
                and all(v["cards"][k]["parent"]==p and v["cards"][k]["printed"]==x["at"]
                        and not v["cards"][k]["hold"] for k in branch[p]),"EC_SET")
        tables.add(p)
        markers.update(g["mentions"])
        proofs.add(g["proof"])
        events[key]=dict(side=x["side"],actor=p,at=x["at"],mode="ALL",less=[])


def resolve(v,*,expected):
    """Return a host-side crosswalk. No unnamed marker is paired to a specific unit."""
    require(digest(v)==expected,"EC_PIN")
    events,others,references,named,branch=_index(v)
    _sets(v,events,others,named,branch)
    scope=dict(tables=v["tables"],cards=v["cards"],events=events,overrides={},proof=expected)
    r=groups.resolve(scope,expected=digest(scope))
    result=dict(proof=expected,less=references,outside=others,sets=sorted(v["sets"]),
                entries=r["entries"],pending=r["pending"],by_event=r["by_event"],
                scope=r["seal"],activated=False,strict="UNRESOLVED")
    return result|dict(seal=digest(result))
