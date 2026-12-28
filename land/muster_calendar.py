"""EF. Partition a complete roster into first appearances and non-arrival markers."""

from . import initial
from .availability import _tick
from .entry_identity import _date
from .group_arrivals import _keys
from .kernel import SIDES,digest,require,token


def _inventory(v):
    fields={"rows","orders","held","change","refit","outside","secondary","proof","tables"}
    require(type(v) is dict and v.keys()==fields and initial._hash(v["proof"])
            and all(type(v[k]) is dict for k in fields-{"proof","refit","outside"})
            and v["rows"] and v["orders"] and _keys(v["refit"]) and _keys(v["outside"]),
            "EF_MANIFEST")
    pieces={}
    for k,p in sorted(v["rows"].items()):
        require(token(k) and type(p) is dict and p.keys()=={"side","faces","stamp"}
                and p["side"] in SIDES and (_date(p["stamp"]) or p["stamp"] is None)
                and _keys(p["faces"]) and len(p["faces"]) in (1,2)
                and not pieces.keys()&set(p["faces"]),"EF_FACE")
        for uid in p["faces"]:
            pieces[uid]=k
    kinds=(set(v["rows"]),set(pieces),set(v["tables"]),set(v["orders"]),set(v["secondary"]))
    require(sum(map(len,kinds))==len(set.union(*kinds)) and
            all(token(t) and side in SIDES for t,side in v["tables"].items()),"EF_IDENTIFIERS")
    return pieces


def _partition(v):
    rows=v["rows"]
    reserved=set()
    for group in ("refit","outside","change","held"):
        for k in v[group]:
            require(k in rows and k not in reserved and len(rows[k]["faces"])==1,"EF_PART")
            reserved.add(k)
            u=rows[k]
            if group=="outside":
                require(u["stamp"]==[1,1],"EF_OUTSIDE")
            elif group=="refit":
                require(u["side"]=="CW" and u["stamp"] and u["stamp"]!=[1,1],"EF_REFIT")
            elif group=="held":
                require(u["stamp"] and u["stamp"]!=[1,1] and v[group][k] in
                        ("IDENTITY","LATER","EXCLUDED","NO_ORDER"),"EF_REASON")
    return reserved


def _orders(v,policy,reserved):
    rows=v["rows"]
    result,owners={},set()
    for i,e in sorted(v["orders"].items()):
        require(token(i) and type(e) is dict and
                e.keys()=={"kind","actor","side","members","at"} and e["side"] in SIDES
                and _date(e["at"]) and _keys(e["members"]) and e["members"],"EF_PACKET")
        kind,actor,members=e["kind"],e["actor"],e["members"]
        require((kind=="START")==(e["at"]==[1,1]),"EF_CLOCK")
        if kind in ("START","SET"):
            require(actor is None and (kind=="START" or len(members)>=2),"EF_SET")
        else:
            require(token(actor) and actor not in owners,"EF_ACTOR")
            owners.add(actor)
            if kind=="PARENT":
                require(v["tables"].get(actor)==e["side"],"EF_HIERARCHY")
            else:
                require(kind=="NAMED" and actor in members or kind=="LOCAL" and members==[actor],
                        "EF_UNIT")
        for k in members:
            require(k in rows and k not in result and k not in reserved,"EF_REPEAT")
            p=rows[k]
            require(p["stamp"]==e["at"] and p["side"]==e["side"] and
                    (len(p["faces"])==1 or kind=="NAMED" and members==[actor]),"EF_SOURCE")
            mode="MEMBER" if kind=="NAMED" and k!=actor else kind
            reason="LOCAL" if kind=="LOCAL" and policy=="AGREE" else None
            result[k]=dict(side=p["side"],faces=p["faces"].copy(),basis=mode,reason=reason,
                           at=None if reason else e["at"].copy(),event=i,reference=None)
    require(result.keys()|reserved==rows.keys() and v["tables"].keys()<=owners,"EF_MISSING")
    return result


def _references(v,entries):
    for i,ref in v["secondary"].items():
        require(token(i) and i not in v["orders"] and type(ref) is list and len(ref)==3
                and token(ref[0]) and token(ref[1]) and _date(ref[2]) and ref[1] in entries,
                "EF_PREVIOUS")
        event,k,when=ref
        p=entries[k]
        require(p["basis"]=="PARENT" and p["event"]==event and not p["reference"]
                and p["at"]==when,"EF_REFERENCE")
        p["reference"]=i


def resolve(v,*,expected,policy="AGREE"):
    """Compile the host's entry ledger only. Locations and continued service are separate."""
    require(digest(v)==expected and policy in ("LOCAL","AGREE"),"EF_PIN")
    faces=_inventory(v)
    units=_orders(v,policy,_partition(v))
    _references(v,units)
    successors={}
    for new,k in v["change"].items():
        p=v["rows"][new]
        require(token(k) and k in units and k not in successors and len(units[k]["faces"])==1
                and units[k]["basis"]!="LOCAL" and units[k]["side"]==p["side"]
                and (p["stamp"] is None or p["stamp"]>units[k]["at"]),"EF_REPLACEMENT")
        successors[k]=new
    for k,why in v["held"].items():
        p=v["rows"][k]
        units[k]=dict(side=p["side"],faces=p["faces"].copy(),basis=None,event=None,at=None,
                      reason=why,reference=None)
    daily=[[] for _ in range(333)]
    pending=[]
    for k,p in sorted(units.items()):
        if p["at"]:
            daily[_tick(p["at"])].append(k)
        else:
            pending.append(k)
    r=dict(proof=expected,policy=policy,units=units,faces=faces,daily=daily,pending=pending,
           successors=successors,refit=sorted(v["refit"]),outside=sorted(v["outside"]),
           activated=False,strict="UNRESOLVED")
    return r|dict(seal=digest(r))
