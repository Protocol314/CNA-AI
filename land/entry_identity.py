"""DZ. Bind targeted counter corrections to a single evidence row and arrival."""
from collections import Counter
from copy import deepcopy

from . import initial
from .kernel import canonical,digest,integer,require,token


def _date(x):
    return (type(x) is list and len(x)==2 and all(integer(i,1) for i in x)
            and x[0]<=111 and x[1]<=3)


def _position(x):
    return type(x) is list and len(x)==3 and all(integer(n,1) for n in x)


def _authority(k,p,x,authorized):
    used=set()
    tickets=[]
    piece,line=deepcopy(x["piece"]),deepcopy(x["line"])
    for change in x["patches"]:
        require(type(change) is list and len(change)==4 and token(change[0]),"DZ_ADDITION")
        ticket,field,before,after=change
        require(field in ("symbol","stripe","date") and field not in used
                and ticket in authorized and canonical(authorized[ticket])==
                canonical([k,p["face"],field,before,after]),"DZ_SCOPE")
        used.add(field)
        tickets.append(ticket)
        if field=="date":
            dest,i,valid=line,6,_date
        elif field=="stripe":
            dest,i,valid=piece,4,lambda b:type(b) is bool
        else:
            dest,i,valid=piece,3,token
        require(valid(before) and valid(after) and before!=after and before==dest[i],"DZ_BEFORE")
        dest[i]=after
    return piece,line,sorted(tickets)


def _reading(k,p,x,authorized):
    require(type(x) is dict and x.keys()=={"face","position","locator","piece","line","patches"}
            and type(x["patches"]) is list and all(canonical(x[t])==canonical(p[t])
                for t in ("face","position","locator")),"DZ_READER")
    a,b=x["piece"],x["line"]
    require(type(a) is list and len(a)==5 and all(map(token,a[:4])) and type(a[4]) is bool
            and type(b) is list and len(b)==7 and all(map(token,b[:5])) and type(b[5]) is bool
            and (b[6] is None or _date(b[6])),"DZ_TEXT")
    return _authority(k,p,x,authorized)


def _arrays(x):
    if type(x) in (list,dict):
        yield id(x)
        for t in x if type(x) is list else x.values():
            yield from _arrays(t)


def _check(v):
    require(type(v) is dict and v.keys()=={"proof","readers","index","first","second","authorized"}
            and initial._hash(v["proof"]) and type(v["readers"]) is list and len(v["readers"])==2
            and all(map(initial._hash,v["readers"])) and len(set(v["readers"]))==2
            and all(type(v[t]) is dict for t in ("index","first","second","authorized"))
            and v["index"] and v["index"].keys()==v["first"].keys()==v["second"].keys()
            and set(_arrays(v["first"])).isdisjoint(_arrays(v["second"])),"DZ_INPUT")
    seen,positions,locators,events=set(),set(),set(),set()
    for k,p in v["index"].items():
        require(token(k) and type(p) is dict and p.keys()-{"deployment"}=={"face","position",
                "locator","use","legacy","expected","events"}
                and ("deployment" not in p or p["use"]=="OPENING"
                     and initial._hash(p["deployment"])) and token(p["face"]) and p["face"] not in seen
                and p["use"] in ("OPENING","FUTURE","NAVAL")
                and _date(p["legacy"]) and _date(p["expected"])
                and _position(p["position"]) and tuple(p["position"]) not in positions
                and type(p["locator"]) is list and len(p["locator"])==4
                and token(p["locator"][0]) and _position(p["locator"][1:])
                and tuple(p["locator"]) not in locators and type(p["events"]) is list,"DZ_INDEX")
        seen.add(p["face"])
        positions.add(tuple(p["position"]))
        locators.add(tuple(p["locator"]))
        for e in p["events"]:
            require(type(e) is list and len(e)==3 and token(e[0]) and e[0] not in events
                    and e[1] in ("initial","arrive") and _date(e[2]),"DZ_EVIDENCE")
            events.add(e[0])


def _reason(p,piece,line,agree,distinct):
    if not agree:
        return "READING"
    if any("?" in x or x.upper() in ("UNKNOWN","UNREAD","UNRESOLVED") or
           (x=="-" and i!=1) for values in (piece[:4],line[1:5]) for i,x in enumerate(values)):
        return "UNREAD"
    if line[0]=="-" or "?" in line[0] or line[0].upper() in ("UNKNOWN","UNREAD","UNRESOLVED"):
        return "UNREAD"
    if not distinct or piece[0] not in line[:2] or piece[1:]!=line[2:6]:
        return "IDENTITY"
    if p["use"]=="NAVAL":
        return None if piece[3]=="naval" and line[6] is None and not p["events"] else "EXCLUSION"
    if piece[3]=="naval" or line[6]!=p["expected"]:
        return "DATE"
    early=p["use"]=="OPENING"
    if (line[6]==[1,1])!=early:
        return "SCOPE"
    event="initial" if early else "arrive"
    if early and not p["events"] and "deployment" not in p:
        return "EVENT"
    if len(p["events"])>1 or any(e[1:]!=[event,line[6]] for e in p["events"]):
        return "EVENT"
    return None


def _ambiguous(rows):
    # A second bijection differs from the claimed one by cycles of exchanges.
    # An extra one-way abbreviation match does not imply such a cycle.
    graph={k:{other for other,(piece,_,_) in rows.items() if other!=k
              and piece[0] in line[:2] and piece[1:]==line[2:6]}
           for k,(_,line,_) in rows.items()}
    for origin,edges in graph.items():
        pending=list(edges)
        seen=set()
        while pending:
            t=pending.pop()
            if t==origin:
                yield origin
                break
            if t not in seen:
                seen.add(t)
                pending.extend(graph[t])


def resolve(v,*,expected):
    """Project existing initial/arrival evidence. Never synthesize an extra event."""
    require(digest(v)==expected,"DZ_PIN")
    _check(v)
    choices={}
    used=set()
    for side in ("first","second"):
        rows=choices[side]={}
        for k,p in v["index"].items():
            rows[k]=_reading(k,p,v[side][k],v["authorized"])
            used.update(rows[k][2])
    require(used==v["authorized"].keys(),"DZ_UNUSED")
    signatures={side:Counter(tuple(x[0]) for x in rows.values()) for side,rows in choices.items()}
    ambiguous={k for rows in choices.values() for k in _ambiguous(rows)}
    entries,opening,pending={},[],[]
    for k,p in sorted(v["index"].items()):
        piece,line,tickets=choices["first"][k]
        same=canonical(v["first"][k])==canonical(v["second"][k])
        distinct=k not in ambiguous and all(group[tuple(piece)]==1 for group in signatures.values())
        problem=_reason(p,piece,line,same,distinct)
        label=None
        if problem:
            pending.append(k)
        else:
            if p["use"]=="OPENING":
                opening.append(k)
            label="SHORT" if piece[0]==line[1] else "NAME_ONLY"
        entries[k]=dict(face=p["face"],use=p["use"],status="UNRESOLVED" if problem else "JOINED",
                        reason=problem,label=label,legacy=p["legacy"],
                        printed=v["first"][k]["line"][6] if same else None,
                        at=None if problem else line[6],piece=None if problem else piece,
                        tickets=[] if problem else tickets,
                        events=[] if problem else [x[0] for x in p["events"]])
    result=deepcopy(dict(entries=entries,opening=opening,pending=pending,proof=expected,
                         strict="UNRESOLVED",activated=False))
    return result|dict(seal=digest(result))
