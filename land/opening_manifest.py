"""EP. Build a host-only opening ledger from aligned, independently pinned checkpoints."""
from copy import deepcopy
import json

from . import first_line,initial,opening_armor,opening_depots,opening_grades,reserve_trucks
from . import service_lifecycle,sheet_distance
from .kernel import SIDES,canonical,digest,integer,require,token

_SOURCES=("trucks","armor","depots","history")


def _present(book):
    require(type(book) is dict and book.keys()=={"spans","faces","proof","entry","changes",
            "pending_swaps","policy","strict","activated","seal"} and book["strict"]=="UNRESOLVED"
            and book["activated"] is False and book["policy"] in ("AGREE","LOCAL")
            and type(book["spans"]) is dict and type(book["faces"]) is dict
            and type(book["pending_swaps"]) is list and all(map(token,book["pending_swaps"]))
            and all(initial._hash(book[k]) for k in ("seal","entry","changes","proof")),"EP_HISTORY")
    view=service_lifecycle.Timeline(book,expected=book["seal"])
    seen=set()
    for k,faces in book["faces"].items():
        require(token(k) and type(faces) is list and faces and all(map(token,faces))
                and len(set(faces))==len(faces) and not seen.intersection(faces),"EP_FACES")
        seen.update(faces)
    present,deferred={},[]
    heirs=set()
    for k,rows in book["spans"].items():
        require(k in book["faces"] and type(rows) is list and rows,"EP_ROWS")
        last=-1
        label=k
        for row in rows:
            require(type(row) is list and len(row)==4 and integer(row[0]) and
                    (last<row[0] if last>=0 else row[0]==0) and row[0]<333
                    and all(type(z) is list and len(z)==2 and token(z[0])
                            for z in row[2:]),"EP_EPOCH")
            last,current,a,b=row
            if last==0:
                valid=("PRESENT",) if current==k else ("HELD","BEFORE")
                require((current is None or current==k) and a==b and a[0] in valid
                        and a[1] is None and (a[0]!="HELD" or len(rows)==1)
                        and (a[0]!="BEFORE" or len(rows)>1),"EP_COHORT")
                continue
            require(token(current) and current in book["faces"] and (current==label or
                    label==k and current not in book["spans"] and current not in heirs),
                    "EP_SUCCESSION")
            if current!=label:
                heirs.add(current)
            label=current
            require(all(s in ("PRESENT","LOST") and receipt is None
                        or s=="AWAY" and token(receipt) for s,receipt in (a,b)),"EP_STATE")
        status=view.at(k,[1,1])
        if status["state"]=="PRESENT":
            require(status["current"]==k and status["custody"] is None,"EP_JOIN")
            present[k]=status["faces"]
        elif status["state"]=="HELD":
            deferred.append(k)
    return present,sorted(deferred)


def _identity(v):
    require(type(v) is dict and v.keys()=={"proof","pins","stop",*_SOURCES}
            and initial._hash(v["stop"]) and initial._hash(v["proof"])
            and type(v["pins"]) is dict and set(v["pins"])==set(_SOURCES)
            and all(type(v[k]) is dict and digest(v[k])==v["pins"][k] for k in _SOURCES),
            "EP_INPUT")
    fleet=reserve_trucks.release(v["trucks"],expected=v["pins"]["trucks"])
    armor=opening_armor.release(v["armor"],expected=v["pins"]["armor"])
    depot=opening_depots.review(v["depots"],expected=v["pins"]["depots"])
    rv,aj,dv=[json.loads(v[k]["start"]["source"]) for k in _SOURCES[:-1]]
    line=first_line.summary(rv["prior"],expected=rv["pin"])
    dy=json.loads(rv["prior"]["start"]["source"])
    require(fleet["parent"]==rv["pin"] and fleet["first"]==line["seal"]
            and dy["stop"]==armor["stop"]==v["stop"]
            and canonical(dy["start"])==canonical(aj["layout"]),"EP_LAYOUT")
    return dy["start"],rv,dv,line,fleet,armor,depot


def _vehicles(units,line,fleet,armor):
    links={}
    for k,u in sorted(units.items()):
        controller=k
        while units[controller]["attached"] is not None:
            controller=units[controller]["attached"]
        truck=line["recipients"].get(k,[0,0,0])
        total=line["controllers"].get(k,[0,0,0])
        added=armor["attached"].get(k)
        if added:
            require(u["side"]=="AX" and added["at"]==u["at"] and added["physical"]==u["physical"]
                    and added["root"]==controller,"EP_EXTRA")
        links[k]=dict(unit=deepcopy(u),controller=controller,received=truck.copy(),
                      controlled=total.copy(),extra=deepcopy(added))
    roots={}
    for k,u in links.items():
        control=u["controller"]
        values=roots.setdefault(control,[0,0,0])
        for i,n in enumerate(u["received"]):
            values[i]+=n
    require(all(u["controlled"]==roots.get(k,[0]*3) for k,u in links.items()),"EP_CONTROL")
    for side in SIDES:
        r=fleet["by"][side]
        for i in range(3):
            assigned=sum(n[i] for k,n in roots.items() if units[k]["side"]==side)
            reserve=sum(p["total"][i] for p in r["positions"].values())
            require(assigned==r["attached"][i] and reserve==r["reserve"][i]
                    and assigned+reserve==r["combined"][i],"EP_TRANSPORT")
    return links


def _sites(rv,dv,army,fleet,armor,depot):
    prior=dv["prior"]
    grid=prior["grid"]
    forces={s:sorted({u["at"] for u in army.values() if u["side"]==s
                      and not u["at"].startswith("BOX/")}) for s in SIDES}
    require(all(sorted(prior["occupied"][s])==forces[s] for s in SIDES),"EP_LOCATIONS")
    def locate(k):
        return k if k.startswith("BOX/") else sheet_distance.position(grid,k)
    claim={}
    cells={}
    fixed={locate(r["at"]) for r in dv["lots"].values() if r["role"]=="FIXED"}
    for k,b in dv["sites"].items():
        position=locate(k)
        cells[position]=b
        claim[position]=b["side"]
    inherent=set(rv.get("inherent",{}).get("cells",[]))
    occupied=set()
    for k,a in rv["sites"].items():
        position=locate(k)
        require(position not in occupied,"EP_ALIAS")
        occupied.add(position)
        require(claim.setdefault(position,a["side"])==a["side"],"EP_ENEMY")
        if a["depot"]:
            require(position in fixed,"EP_FIXED")
        if position in cells:
            b=cells[position]
            facility="AIRFIELD" if k in inherent else a["facility"]
            require(facility==b["facility"] and (a["type"]=="CITY")==(b["kind"]=="CITY")
                    and (a["type"]=="BOX")==(b["kind"]=="BOX"),"EP_SITE")
    for side in SIDES:
        assets=depot["by"][side]
        places=set(forces[side])|fleet["by"][side]["positions"].keys()|assets["stock"].keys()
        places.update(assets["dummy"])
        if side=="CW":
            places.update(armor["broken"])
        elif armor["reserve"]:
            places.add(armor["reserve"]["at"])
        for k in places:
            position=locate(k)
            require(claim.setdefault(position,side)==side,"EP_ENEMY")
    both=set(forces["CW"])|fleet["by"]["CW"]["positions"].keys()|armor["broken"].keys()
    extra=sorted(both-set(forces["CW"]))
    stock=depot["by"]["AX"]
    choices={at for at,u in stock["stock"].items()
             if u["lot"] and dv["lots"][u["lot"]]["role"]=="CHOOSE"}
    choices.update(stock["dummy"])
    affected=sorted(k for k in choices if any(sheet_distance.distance(grid,k,at)
                                              <=prior["radius"] for at in extra))
    return dict(near=affected,extra=extra,selected=sorted(choices))


def combine(v,*,expected):
    """Pin one actual arrangement before any planned movement, repair or supply use."""
    require(digest(v)==expected,"EP_PIN")
    base,rv,dv,line,fleet,armor,depot=_identity(v)
    units=base["army"]["units"]
    present,deferred=_present(v["history"])
    require(present.keys()==units.keys(),"EP_COHORT")
    require(all(u["physical"] in present[k] for k,u in units.items()),"EP_FACE")
    sensitivity=_sites(rv,dv,units,fleet,armor,depot)
    linked=_vehicles(units,line,fleet,armor)
    grades=opening_grades.assess(base["army"],expected=digest(base["army"]))
    for k,item in linked.items():
        item["grade"]=grades["grades"][k]
        item["service"]=deepcopy(base["services"][k])
    attached=[item["root"] for item in armor["attached"].values()]
    flags={
        "DEFERRED":bool(deferred),
        "ENTRY":any(u["holds"] for u in units.values()),
        "CAPACITY":depot["status"]=="CONFLICT",
        "DISTANCE":bool(sensitivity["near"]),
        "SAME_COMMAND":len(attached)!=len(set(attached)),
        "FACE":any(len(f)!=1 for f in present.values()),
        "RECON_TARGET":any(u["pending"] for u in armor["attached"].values()),
        "GRADES":bool(grades["uncertain"]),
        "TRUCK_TARGET":any(any(p["received"]) and p["unit"]["holds"] for p in linked.values()),
        "UNLISTED":bool(line["unmarked"]),
    }
    r=dict(proof=expected,date=[1,1],stop=v["stop"],units=linked,deferred=deferred,
           reserve=deepcopy(armor["reserve"]),broken=deepcopy(armor["broken"]),
           trucks=deepcopy(fleet["by"]),depots=deepcopy(depot["by"]),depot_status=depot["status"],
           holds=sorted(k for k,t in flags.items() if t),sensitivity=sensitivity,
           parents=dict(trucks=fleet["seal"],first=line["seal"],armor=armor["seal"],
                        depots=depot["seal"],history=v["history"]["seal"]),
           roots=grades["pieces"],omitted=deepcopy(base["nonland"]),special=deepcopy(base["special"]),
           unlisted=line["unmarked"].copy(),activated=False,strict="UNRESOLVED")
    return r|dict(seal=digest(r))
