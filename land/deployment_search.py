"""DX. Exact bounded placement search for indivisible opening formations."""
from collections import defaultdict
from copy import deepcopy
from itertools import product
from functools import lru_cache
from heapq import heappop,heappush

from . import initial,opening_stacks
from .kernel import digest,integer,require,token


def _ids(seq):
    return type(seq) is list and all(map(token,seq)) and len(set(seq))==len(seq)


def _domains(v,groups):
    w=v["start"]
    units=w["army"]["units"]
    require(_ids(v["locked"]) and set(v["locked"])<=units.keys()
            and type(v["forbid"]) is dict and v["forbid"].keys()<=units.keys(),"DX_RESTRICTIONS")
    locked=set(v["locked"])
    locked.update(k for k,u in units.items()
                  if {"SPLIT","PART","SPLIT_RECEIVER"}.intersection(u["holds"]))
    domains={}
    for root,group in groups.items():
        shared=None
        for k in group:
            current=units[k]["at"]
            menu=set(w["ground"]["menus"].get(k,[current]))
            ban=v["forbid"].get(k,[])
            require(_ids(ban) and set(ban)<=menu,"DX_DOMAIN")
            if k in locked:
                menu={current}
            if units[k]["side"]!="AX":
                menu={at for at in menu if w["ground"]["sites"][at]!="BOX"}
            menu.difference_update(ban)
            shared=menu if shared is None else shared&menu
        domains[root]=sorted(shared)
    return domains


def _parts(current,domains):
    """Independent components share neither possible nor starting positions."""
    links=defaultdict(list)
    for k,choices in domains.items():
        for at in [current[k],*choices]:
            links[at].append(k)
    visited=set()
    for root in sorted(domains):
        if root in visited:
            continue
        members=set()
        queue=[root]
        while queue:
            key=queue.pop()
            if key in members:
                continue
            members.add(key)
            for at in [current[key],*domains[key]]:
                queue.extend(links.pop(at,[]))
        visited.update(members)
        yield sorted(members)


def _search(part,model,domains,current,budget):
    v,grades,ground,groups=model
    units=v["army"]["units"]
    targets={k:[at for at in domains[k] if at!=current[k]] for k in part}
    forced=tuple(k for k in part if current[k] not in domains[k])
    movable={k for k in part if targets[k]}
    if not movable.issuperset(forced):
        return "EXHAUSTED",(),1,1

    @lru_cache(maxsize=2048)
    def fits(at,keys):
        if len({units[k]["side"] for k in keys})>1:
            return False
        row=opening_stacks._status(v,grades,groups,keys,at,ground["sites"][at])
        return row["status"] in ("FIT","BOX")

    def violation(places):
        sites=defaultdict(list)
        for k,at in places.items():
            sites[at].append(k)
        for at,keys in sorted(sites.items()):
            if not fits(at,tuple(sorted(keys))):
                return keys
        return None

    todo=[(sum(len(groups[k]) for k in forced),len(forced),forced)]
    seen={forced}
    generated,opened=1,0
    while todo:
        cost,n,removed=heappop(todo)
        opened+=1
        retained={k:current[k] for k in part if k not in removed}
        bad=violation(retained)
        if bad is None:
            if not removed:
                return "FOUND",(),generated,opened
            for sites in product(*(targets[k] for k in removed)):
                if generated>=budget:
                    return "LIMIT",(),generated,opened
                generated+=1
                opened+=1
                moves=tuple(zip(removed,sites,strict=True))
                if violation(retained|dict(moves)) is None:
                    return "FOUND",moves,generated,opened
        # With no destination tuple, even a different site may have to
        # vacate. Otherwise some current member of the bad site must leave.
        for k in bad if bad is not None else retained:
            if k not in movable:
                continue
            child=tuple(sorted((*removed,k)))
            if child in seen:
                continue
            if generated>=budget:
                return "LIMIT",(),generated,opened
            seen.add(child)
            generated+=1
            heappush(todo,(cost+len(groups[k]),n+1,child))
    return "EXHAUSTED",(),generated,opened


def solve(v,*,expected,budget):
    """Minimize changed physical locations, then roots, then root IDs and destinations.

    The budget counts distinct departure sets and tested destination tuples,
    including each original placement. A limit never certifies infeasibility.
    """
    require(type(v) is dict and digest(v)==expected
            and v.keys()=={"start","locked","forbid","proof"} and initial._hash(v["proof"])
            and integer(budget,1),"DX_INPUT")
    w=v["start"]
    original=opening_stacks.review(w,expected=digest(w))
    grades,ground,groups=opening_stacks._check(w)
    domains=_domains(v,groups)
    current={k:w["army"]["units"][k]["at"] for k in groups}
    remaining=budget
    steps=[]
    changed={}
    status="FOUND"
    for part in _parts(current,domains):
        if not remaining:
            status="LIMIT"
            break
        model=(w,grades,ground,groups)
        status,moves,generated,opened=_search(part,model,domains,current,remaining)
        steps.append(dict(status=status,roots=part,generated=generated,opened=opened))
        remaining-=generated
        if status!="FOUND":
            break
        changed.update(moves)
    result=dict(status=status,components=steps,generated=budget-remaining,budget=budget,
                proof=expected,moves=[],locations={},cost=None,original=original["seal"],final=None,
                activated=False,strict="UNRESOLVED")
    if status=="FOUND":
        final=deepcopy(w)
        locations={k:changed.get(root,current[root]) for root,members in groups.items() for k in members}
        for k,at in locations.items():
            final["army"]["units"][k]["at"]=at
        audit=opening_stacks.review(final,expected=digest(final))
        require(all(r["status"] in ("FIT","BOX") for r in audit["sites"].values()),"DX_RECHECK")
        count=sum(len(groups[k]) for k in changed)
        require(count==sum(w["army"]["units"][k]["at"]!=at for k,at in locations.items()),
                "DX_PHYSICAL")
        result.update(locations=locations,moves=[[k,t] for k,t in sorted(changed.items())],
                      final=audit["seal"],cost=[count,len(changed)])
    return result|dict(seal=digest(result))
