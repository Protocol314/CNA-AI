"""EV. Bind the two entry readings and check placement counts by ordered permutations."""
from collections import Counter,defaultdict
from functools import cache
from itertools import permutations
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_academy import inputs as directions
from land_catalog import index
from land_mixed import _read
from land_opening_ready import _PINS as opening
from land_opening_manifest import _SEALS
from land_siting import archive
from land_sheet_distance import inputs as geometry
from land import short_placement as m
from land.kernel import digest,require


_EU="6dbcc8d2191ae32bdbc7315960cf0453387b459159b616a50fab9bed17fa140e"
_PINS={
    "first":"c91275de6d7ff8b7cffaba3e7f1adcada2f3168a16ff74219c7d908ce8554ccd",
    "second":"ecb8e06aee4b8eade5d3b40d03491129228170151d8c745511623aa019de4eaf",
}


def _links():
    scans=[_read("p2-ev/"+k,h) for k,h in _PINS.items()]
    require([x["reader"] for x in scans]==list(_PINS),"EV_PRIOR")
    x,y=[r["values"] for r in scans]
    port=directions()[3]["cw"][0]
    require(x["port"]==y["route"][0]==port and x["when"]==y["route"][1]=="ARRIVAL_START"
            and x["trucks"]==y["fleet"]=="FIRST" and x["zero"] and y["cost"]==[0,0]
            and y["choice"]==[x["detachment"],x["separate"]]==[True,True],"EV_RULES")
    labels={}
    for u in index("oa").values():
        if u["side"]=="CW" and u["role"]=="PRIMARY":
            tag=".".join(map(str,u["locator"][1:]))
            require(tag not in labels,"EV_ADDRESS")
            labels[tag]=u["subject"]
    first,second={},{}
    for address,n,parent in x["links"]:
        page,part,offset=address.split(".")
        root=labels[address]
        require(root not in first,"EV_DOUBLE")
        first[root]="?" if parent=="HELD" else labels[parent] if parent else None
        for j in range(1,n):
            k=labels[".".join((page,part,str(int(offset)+j)))]
            require(k not in first,"EV_OVERLAP")
            first[k]=root
    for parent,targets in y["byparent"].items():
        for address in targets.split():
            k=labels[address]
            require(k not in second,"EV_AMBIGUOUS")
            second[k]={"-":None,"?":"?"}[parent] if parent in ("-","?") else labels[parent]
    require(len(first)==21 and first==second,"EV_PAIR")
    return port,first,second


def inputs():
    port,a,b=_links()
    grid=geometry()[0]["grid"]
    stack=archive("DY",_SEALS["DY"])[0]
    for (tags,_,base),(check,entries) in zip(archive("EP",opening["EP"]),archive("EU",_EU),
                                            strict=True):
        require(tags==check and entries["manifest"]==base["seal"],"EV_TAGS")
        cp=stack[tags[0]][tags[1]][0]
        w=json.loads(cp["start"]["source"])["start"]
        yield tags,dict(base=base,entries=entries,first=a,second=b,readers=list(_PINS.values()),
                        stacks=w,city=port,grid=grid)


def _count(groups,start):
    @cache
    def remaining(i,room):
        if i==len(groups):
            return 1
        total=0
        costs=groups[i]
        for order in permutations(range(len(room)),len(costs)):
            left=list(room)
            for site,amount in zip(order,costs,strict=True):
                left[site]-=amount
            if min(left)>=0:
                total+=remaining(i+1,tuple(left))
        return total
    return remaining(0,tuple(start))


def _oracle(v,r):
    e=v["entries"]
    w=v["stacks"]
    current=v["base"]
    sites=current["depots"]["CW"]["unlimited"][v["city"]]
    limit=w["ground"]["scale"]["city"]
    used=Counter()
    for k,costs in current["roots"].items():
        pos=current["units"][k]["unit"]["at"]
        if pos in sites:
            used[pos]+=max(costs)
    space={k:limit-used[k] for k in sorted(sites)}
    require(space==r["free"] and r["trucks"]==e["trucks"],"EV_REMAINING")
    members=e["units"]
    by=defaultdict(list)
    for k,person in members.items():
        gt,os=person["at"]
        by[3*gt+os-4].append(k)
    cohorts=[]
    for i,rows in enumerate(r["waves"]):
        if not rows:
            require(not by[i],"EV_SKIPPED")
            continue
        counts=Counter(g["at"] for g in rows)
        require(max(counts.values())==1 and sorted(k for g in rows for k in g["members"])
                ==sorted(by[i]),"EV_DISTINCT")
        children=defaultdict(list)
        for k in by[i]:
            p=v["second"][k]
            if p and p!="?":
                children[p].append(k)
        expected=[]
        for k in by[i]:
            if v["second"][k] in by[i]:
                continue
            group=sorted([k,*children[k]])
            g,=[q for q in rows if q["members"]==group]
            joined=sorted(children[k]) if r["style"]=="JOIN" else []
            cost=sum(int(members[z]["mark"][-1]) for z in group
                     if z not in joined and (not members[z]["hq"] or joined))
            require(g["attached"]==joined and cost==g["reserve"] and g["landing"]==0,"EV_COST")
            expected.append(cost)
            used[g["at"]]+=cost
        cohorts.append(tuple(expected))
    require(len(cohorts)==6 and sum(map(len,cohorts))==8 and min(r["left"].values())>=0
            and r["left"]=={k:limit-used[k] for k in sites},"EV_COHORTS")
    return _count(cohorts,space.values())


def run():
    results=[]
    ways=defaultdict(set)
    occupied=set()
    for tags,v in inputs():
        for style in ("JOIN","SEPARATE"):
            r=m.plan(v,style=style,expected=digest(v),budget=450000)
            require(r["status"]=="FOUND" and len(r["held"])==1 and _oracle(v,r)==r["paths"]
                    and sum(len(g["attached"]) for batch in r["waves"] for g in batch)
                    ==(13 if style=="JOIN" else 0),"EV_COUNTS")
            ways[style].add(r["paths"])
            occupied.add(sum(r["free"].values()))
            results.append([tags,r])
    require(len(results)==16,"EV_RESULTS")
    assigned=results[0][1]["assigned"]
    return dict(anchor=digest(results),cases=len(results),profiles=len(occupied),
                policies={k:sorted(s) for k,s in ways.items()},members=len(assigned),
                direct=sum(p not in (None,"?") for p in assigned.values()),
                held=len(results[0][1]["held"]),sites=len(results[0][1]["free"]),
                activated=0,strict_grants=0),results
