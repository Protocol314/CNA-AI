"""DS. Match direct assignments to a dated, ordered set of alternative formations."""
from collections import defaultdict,deque

from . import hierarchy,initial
from .kernel import SIDES,digest,integer,require,token

_NEXT={"division":"brigade","brigade":"battalion"}
_ALLOWED={"division":{"brigade","battalion","company"},"brigade":{"battalion","company"}}


def _labels(seq):
    return type(seq) is list and all(map(token,seq)) and len(seq)==len(set(seq))


def _rule(r):
    require(type(r) is dict and r.keys()=={"level","windows","choices","side"}
            and r["side"] in SIDES and token(r["level"]) and r["level"] in _NEXT
            and type(r["windows"]) is list and r["windows"]
            and type(r["choices"]) is list and r["choices"],"DS_TABLE")
    end=0
    for pair in r["windows"]:
        require(type(pair) is list and len(pair)==2 and all(integer(i,1) for i in pair)
                and end<pair[0]<=pair[1]<=111,"DS_WINDOW")
        end=pair[1]
    for plan in r["choices"]:
        require(type(plan) is list and plan,"DS_FORMAT")
        for cell in plan:
            require(type(cell) is dict and cell and cell.keys()<=_ALLOWED[r["level"]]
                    and all(x and _labels(x) for x in cell.values()),"DS_SLOT")


def _check(v):
    require(type(v) is dict and v.keys()=={"units","rules","at","proof"}
            and initial._hash(v["proof"]) and type(v["at"]) is list and len(v["at"])==2
            and all(integer(i,1) for i in v["at"]) and v["at"][0]<=111 and v["at"][1]<=3
            and type(v["rules"]) is dict and v["units"],"DS_INPUT")
    rules,units=v["rules"],v["units"]
    for code,row in rules.items():
        require(token(code),"DS_KEY")
        _rule(row)
    hierarchy.validate(units)
    seen=set()
    for u in units.values():
        require(u.keys()=={"side","level","kind","physical","hq","profiles","assigned","attached","at"}
                and type(u["hq"]) is bool and (not u["hq"] or u["level"] in _NEXT)
                and (u["kind"] is None or token(u["kind"])) and token(u["physical"])
                and u["physical"] not in seen and _labels(u["profiles"])
                and (not u["profiles"] or u["hq"]),"DS_UNIT")
        seen.add(u["physical"])
        for code in u["profiles"]:
            require(code in rules and all(rules[code][t]==u[t] for t in ("level","side")),"DS_BIND")
    for u in units.values():
        require(all(u[k] is None or units[u[k]]["hq"] for k in ("assigned","attached")),"DS_PARENT")


def _fit(edges,blocked=None):
    """Find an augmenting path for each child. Keep an explicit injective witness."""
    taken,used={},{}
    for k in edges:
        queue,previous=deque([k]),{}
        while queue:
            child=queue.popleft()
            for slot in edges[child]:
                if slot==blocked or slot in previous:
                    continue
                previous[slot]=child
                if slot in taken:
                    queue.append(taken[slot])
                    continue
                while slot is not None:
                    node=previous[slot]
                    taken[slot]=node
                    old=used.get(node)
                    used[node]=slot
                    slot=old
                break
            else:
                continue
            break
        else:
            return None
    return used


def _cases(v,head,children):
    units=v["units"]
    for code in sorted(head["profiles"]):
        row=v["rules"][code]
        if not any(a<=v["at"][0]<=b for a,b in row["windows"]):
            continue
        for number,slots in enumerate(row["choices"]):
            edges={}
            for k in children:
                level,kind=units[k]["level"],units[k]["kind"]
                edges[k]=[i for i,slot in enumerate(slots) if level in slot
                          and (kind is None or kind in slot[level])]
            used=_fit(edges)
            spare=[] if used is None else [i for i in range(len(slots))
                                            if _fit(edges,i) is not None]
            limit=sum(_NEXT[head["level"]] in cell for cell in slots)
            yield dict(rule=code,option=number,maximum=limit,use=used,can_spare=spare)


def inspect(v,*,expected):
    """Compare a pinned host roster with its normal assignment slots, including absentees.

    A witness is conditional if some members lack a type. Each spare is
    achievable separately. Neither a witness nor a spare authorizes changes.
    """
    require(digest(v)==expected,"DS_PIN")
    _check(v)
    units,groups,heads=v["units"],defaultdict(list),{}
    for k in sorted(units):
        groups[units[k]["assigned"]].append(k)
    for k,head in sorted(units.items()):
        if not head["hq"]:
            continue
        members=groups[k]
        away=[c for c in members if units[c]["attached"]!=k]
        unread=[c for c in members if units[c]["kind"] is None]
        cases=list(_cases(v,head,members))
        maxima=sorted({row["maximum"] for row in cases if row["use"] is not None})
        if not cases:
            status="NO_PERIOD" if head["profiles"] else "EXCEPTION"
        elif not maxima:
            status="MISMATCH"
        else:
            status="UNREAD" if unread else "MATCH"
        heads[k]=dict(members=members,away=away,unread=unread,cases=cases,maxima=maxima,status=status)
    return dict(heads=heads,proof=expected,seal=digest(heads),activated=False,strict="UNRESOLVED")
