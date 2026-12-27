"""DR. Resolve a deployment into exclusive physical trees, without moving it."""
from collections import defaultdict
from copy import deepcopy

from . import hierarchy,initial
from .kernel import SIDES,digest,integer,require,token


def _ids(values):
    require(type(values) is list and all(token(i) for i in values)
            and len(values)==len(set(values)),"DR_IDS")
    return set(values)


def _check(v):
    require(type(v) is dict and v.keys()=={"people","first","second","readers","direct","detached","proof"}
            and initial._hash(v["proof"]) and type(v["readers"]) is list and len(v["readers"])==2
            and all(map(initial._hash,v["readers"])) and v["readers"][0]!=v["readers"][1]
            and all(type(v[k]) is dict for k in ("people","first","second","direct")),"DR_SOURCE")
    units,a,b=v["people"],v["first"],v["second"]
    skip=_ids(v["detached"])
    require(units and units.keys()==a.keys()==b.keys() and v["direct"].keys()<=units.keys()
            and skip<=units.keys() and skip.isdisjoint(v["direct"])
            and set(map(id,a.values())).isdisjoint(map(id,b.values())),"DR_ORDER")
    faces,lines=set(),set()
    for k,u in units.items():
        require(token(k) and type(u) is dict and u.keys()=={"physical","origin","side","level","hq",
                "at","holds","aliases","part"} and token(u["origin"]) and token(u["physical"])
                and u["physical"] not in faces and u["side"] in SIDES and token(u["at"])
                and u["level"] in (None,"division","brigade","battalion","company")
                and type(u["hq"]) is bool and (not u["hq"] or u["level"] in ("division","brigade")),
                "DR_UNIT")
        faces.add(u["physical"])
        _ids(u["holds"])
        aliases=_ids(u["aliases"])
        references=aliases|{u["origin"]}
        require(len(aliases)<=1 and u["origin"] not in aliases and not lines&references,"DR_ROW")
        lines.update(references)
        for row in (a[k],b[k]):
            require(type(row) is list and len(row)==2 and row[0]==u["origin"],"DR_READER")
    return units,skip


def _link(people,k,rel,p):
    if p is not None:
        require(token(p) and p in people and people[p]["hq"]
                and people[k]["level"] is not None,"DR_HQ")
        hierarchy._parent(people,k,rel,p)


def _part(people,k,part):
    require(type(part) is dict and part.keys()=={"host","at","companies","total","points"}
            and token(part["host"]) and people[k]["level"]=="battalion","DR_PART")
    host=part["host"]
    _link(people,k,"assigned",host)
    points=part["points"]
    require(people[k]["at"]!=part["at"]==people[host]["at"]
            and integer(part["companies"],1) and part["companies"]==1 and integer(part["total"],2)
            and (points is None or integer(points,1) and points<part["total"]),"DR_REMAINDER")
    return dict(part,remaining=None if points is None else part["total"]-points)


def project(v,*,expected):
    """Only the host can pin a complete double reading and its deployment."""
    require(digest(v)==expected,"DR_PIN")
    people,skip=_check(v)
    units,parts={},{}
    issues,uncertain,excluded=set(),[],[]
    count=dict(assigned=0,attached=0,remote=0,other=0,detached=len(skip))
    for k,u in sorted(people.items()):
        a,b=v["first"][k][1],v["second"][k][1]
        for p in (a,b):
            _link(people,k,"assigned",p)
        if u["level"] is None:
            require(k not in v["direct"] and k not in skip and not u["aliases"]
                    and u["part"] is None,"DR_EXCLUDED")
            excluded.append(k)
            continue
        if u["holds"]:
            issues.add(k)
        if k in skip:
            require(all(p is not None and people[p]["at"]==u["at"] for p in (a,b)),"DR_DETACH")
        if a!=b:
            uncertain.append(k)
            issues.update({a,b,k}-{None})
            a=None
        attached=None
        if a is not None:
            count["assigned"]+=1
            if people[a]["at"]==u["at"]:
                attached=a
            else:
                count["remote"]+=1
        if k in skip:
            attached=None
        if k in v["direct"]:
            row=v["direct"][k]
            require(type(row) is list and len(row)==2 and token(row[0])
                    and row[0]!=a and u["aliases"]==([] if row[1] is None else [row[1]]),
                    "DR_DIRECT")
            attached=row[0]
            _link(people,k,"attached",attached)
            count["other"]+=1
        else:
            require(not u["aliases"],"DR_ALIAS")
        if attached is not None:
            count["attached"]+=1
        if u["part"] is not None:
            parts[k]=_part(people,k,u["part"])
            issues.update((k,parts[k]["host"]))
        units[k]=dict(deepcopy(u),assigned=a,attached=attached)
    hierarchy.validate(units)
    roots,groups={},defaultdict(list)
    for k in units:
        top=k
        while units[top]["attached"] is not None:
            top=units[top]["attached"]
        roots[k]=top
        groups[top].append(k)
    return dict(units=units,counts=count,roots=roots,groups=dict(groups),excluded=excluded,
                omitted={k:deepcopy(people[k]) for k in excluded},
                parts=parts,pending=sorted({roots[k] for k in issues}),uncertain=uncertain,
                proof=expected,strict="UNRESOLVED",activated=False)
