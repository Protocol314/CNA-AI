"""EN. Compare two shoreline masks with the real DX positions and all EL counts."""
from collections import Counter,defaultdict
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_first_line import _DX,_BA
from land_mixed import _read
from land_seam_options import _EL
from land_sheet_distance import _cube,inputs as geometry
from land_siting import archive
from land import depot_ground as m
from land.kernel import SIDES,digest,require


_PINS={
    "first":"692ced0e0835e603679a63c9d74f5888249a8de53095d4eb64c57982b83ee93e",
    "second":"39bf7709d29ed4e8dc4ee2384dfd557190bdcba87b05b4ea32894297aea03ee2",
}


def _normalize(x,grid):
    body=x["coast"]
    lines={}
    for sheet in ("C","D"):
        groups=[]
        for i,end in enumerate(body[sheet],1):
            blocks=[[1,end]] if end else []
            groups.append(blocks+body["extra"].get(f"{sheet}{i:02}",[]))
        lines[sheet]=groups
    require(x["more"]==len(x["border"])+1 and 1<x["more"]<=grid["rows"],"EN_BORDER")
    return dict(border=x["border"]+[None]*(grid["rows"]-len(x["border"])),
                spans=lines,held=body["uncertain"])


def inputs():
    sources=[_read("p2-en/"+k,h) for k,h in _PINS.items()]
    require([x["reader"] for x in sources]==list(_PINS),"EN_READERS")
    a,b=[x["values"] for x in sources]
    world,_,proof=geometry()
    grid=world["grid"]
    setup=archive("BA",_BA)[2]
    dx=archive("DX",_DX)[0]
    masks=archive("EL",_EL)[2]
    fields=sorted(k for kind in ("airfields","strips","basins","water")
                  for k in setup["assets"][kind] if k and k[0] in ("C","D"))
    require(dx.keys()==masks.keys() and len(dx)==4 and a["border"]==b["border"],"EN_PRIOR")
    for label,layout in sorted(dx.items()):
        occupied={s:sorted({u["at"] for u in layout["army"]["units"].values()
                            if u["side"]==s and not u["at"].startswith("BOX/")}) for s in SIDES}
        el=masks[label]
        require(el["locations"]==occupied["CW"] and el["stop"]==layout["stop"]["seal"] and
                el["limit"]==setup["special"]["radius"][-1],"EN_STOP")
        v=dict(readers=list(_PINS.values()),grid=grid,first=_normalize(a,grid),second=_normalize(b,grid),
               proof=digest([proof,label,el["stop"],_EL,_BA,_DX,_PINS]),radius=el["limit"],
               air=fields,occupied=occupied)
        yield label,v,el["counts"],[a,b]


def _kind(scan,k):
    i,j=int(k[1:3]),int(k[3:])
    coast=scan["coast"]
    tail=coast[k[0]][i-1]
    if j>tail and not any(start<=j<=end for start,end in coast["extra"].get(k[:3],[])):
        return "OFF"
    if k[0]=="D":
        return "CW"
    return "AX" if i>=scan["more"] or j<=scan["border"][i-1] else "CW"


def _verify(v,r,counts,readings):
    grid=v["grid"]
    pitch=grid["pitch"]
    points=defaultdict(list)
    areas=Counter()
    choices=Counter()
    army={_cube(k,pitch):s for s in SIDES for k in v["occupied"][s]}
    fields={_cube(k,pitch) for k in v["air"]}
    for k in sorted(counts):
        if k[0] in "CD":
            points[_cube(k,pitch)].append(k)
    require(len(points)==len(r["cells"]) and
            len(r["index"])==sum(map(len,points.values())),"EN_AREA")
    for pos,keys in points.items():
        key=keys[0]
        current=r["cells"][key]
        require(current["sites"]==keys and all(r["index"][k]==key and
                current["nearest"]==counts[k] for k in keys),"EN_ALIAS")
        claims={_kind(scan,k) for k in keys for scan in readings}
        blocked=any(k in scan["coast"]["uncertain"] for k in keys for scan in readings)
        holds=[]
        district=None
        if blocked or "OFF" in claims and len(claims)>1:
            holds=["COAST"]
        elif claims=={"OFF"}:
            holds=["NO_LAND"]
        elif len(claims)>1:
            holds=["BORDER"]
        else:
            district=claims.pop()
            if pos[0]%2 and ((key[0]=="C" and key[3:]=="01") or
                              (key[0]=="D" and int(key[3:])==pitch+1)):
                holds.append("EDGE")
            if pos in army and army[pos]!=district:
                holds.append("OPPOSING")
            if district=="AX" and counts[key]<=v["radius"]:
                holds.append("RADIUS")
        require(current["area"]==district and current["hold"]==holds and
                current["air"]==(pos in fields) and current["occupant"]==army.get(pos),"EN_LAND")
        for side in SIDES:
            for role in ("real","dummy"):
                allowed=side==district and not holds and (role=="real" or pos not in fields)
                if allowed:
                    choices[side+"_"+role]+=1
                require((key in r["menus"][side][role])==allowed,"EN_CANDIDATE")
        areas.update(holds or [district])
    for s in SIDES:
        for role in ("real","dummy"):
            require(len(r["menus"][s][role])==choices[s+"_"+role],"EN_UNIQUE")
    return areas,choices


def run():
    cases={}
    totals=Counter()
    options=Counter()
    for label,v,counts,scans in inputs():
        result=m.inspect(v,expected=digest(v))
        areas,choices=_verify(v,result,counts,scans)
        require(not result["activated"] and result["strict"]=="UNRESOLVED"
                and len(choices)==4,"EN_SCOPE")
        totals.update(areas)
        options.update(choices)
        cases[label]=[v,result]
    records=[cases]
    return dict(anchor=digest(records),cases=len(cases),labels=len(result["index"]),
                positions=len(result["cells"]),frontier=len(scans[0]["border"]),
                areas=dict(totals),options=dict(options),sites=len(v["air"]),
                activated=0,strict_grants=0),records
