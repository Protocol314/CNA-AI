"""DQ. Independent physical readings and printed stacking point checks."""
from collections import Counter,defaultdict
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import index
from land_loadout import inputs as earlier
from land_mixed import _read
from land_siting import archive,sources
from land import counter_sizes as m
from land.kernel import canonical,digest,require

_DP="044ff384f187e77758d01d4595b9eabb35faa88faef425db989681bd1e5d159f"
_PINS={
    "confirm":"ef4883e1c794e150a3e9e6ed693fdab5dae12b5c8da91fbcb0d0e2735a4ada1c",
    "first":"add56956e47f9bc09e7c15ee1dffb5da2214b1f0424d7abdaed280520381d3fe",
    "second":"927aa2548d90a4c78b5c0e277dece020ccac574d15af8fdd8375d0dd6b0cedc8",
}


def _history(faces):
    old=index("register",13)
    changes=[]
    for p in index("fields").values():
        if not p["link"].startswith("COUNTER-"):
            continue
        require(old[p["link"]]["applied"] and p["local_applied"] and not p["strict_approved"]
                and not p["propagate"] and p["face"] not in faces,"DQ_APPLIED")
        changes.append(p)
    possible=[]
    locations={tuple(r["position"]):f for f,r in faces.items()}
    for p in index("proposals").values():
        if not p["link"].startswith("COUNTER-"):
            continue
        a,b,name=p["field"].split("/")
        place=int(p["page"].split(":")[-1]),int(a),int(b)
        if place in locations:
            require(not old[p["link"]]["applied"] and not p["approved"]
                    and not p["applied"] and name in ("stripe","symbol")
                    and p["face"]["id"]==locations[place],"DQ_PROPOSAL")
            possible.append(p)
    require(len(changes)==4,"DQ_HISTORY")
    return [changes,possible]


def readings(people):
    catalog=index("faces")
    by_row=defaultdict(list)
    chosen={}
    for key,r in people.items():
        f=r["source"]["physical"]
        x=catalog[f]
        require(x["subject"]==key and f not in chosen,"DQ_OWNER")
        chosen[f]={k:x[k] for k in ("position","primary","subject","status","a","b")}
        p,row,col=x["position"]
        by_row[f"{p}.{row}"].append(col)
    require(len(chosen)==285 and len(by_row)==41,"DQ_COHORT")
    data={}
    for name,pin in _PINS.items():
        reader=_read("p2-dq/"+name,pin)
        require(reader["reader"]==name,"DQ_PROOF")
        data[name]=reader["values"]
    a,b,c=data["first"],data["second"],data["confirm"]
    require(a["rules"]==b["rules"] and not a["pending"] and b["pending"]==[c["pos"]]
            and c["scan"]==["E","F"] and c["oa"][-1]=="E","DQ_PENDING")
    held,=[r for r in people.values() if r["source"]["locator"]==["charts-cw",*c["oa"][:3]]]
    require(chosen[held["source"]["physical"]]["position"]==c["pos"],"DQ_ENGINEER")
    packets={}
    for label,src in (("first",a),("second",b)):
        require(src["rows"].keys()==by_row.keys(),"DQ_ROWS")
        result=[]
        for line,cols in sorted(by_row.items()):
            p,n=map(int,line.split("."))
            for j,mark in zip(sorted(cols),src["rows"][line],strict=True):
                pos=[p,n,j]
                if pos==c["pos"]:
                    require(mark.endswith("E"),"DQ_PRINTING")
                    mark=mark[:-1]+"e"
                result.append([pos,mark])
        packets[label]=result
    readers=[digest([_PINS[k],_PINS["confirm"]]) for k in ("first","second")]
    return dict(faces=chosen,weights=a["rules"],readers=readers,**packets)


def inputs():
    loadout,r,*_=earlier()
    require(canonical(r)==canonical(archive("DP",_DP)[0]),"DQ_PRIOR")
    people=loadout["roster"]["report"]["units"]
    v=dict(loadout=loadout,**readings(people))
    t=m.review(v,expected=digest(v))
    require(not t["disputed"] and t["units"].keys()==r["units"].keys(),"DQ_CROSS")
    return v,t,r


def run():
    pins=sources()
    v,t,r=inputs()
    changes,proposals=_history(v["faces"])
    a=v["weights"]
    grouped=Counter()
    issues=Counter()
    gross=[]
    flags=Counter()
    roots=t["units"]
    receipts={key:digest(row) for key,row in roots.items()}
    for key,row in roots.items():
        issues.update(row["issues"])
        if row["level"] is None:
            require(row["mark"]=="N-" and not r["units"][key]["lots"],"DQ_SHIP")
            continue
        grouped[row["level"]]+=1
        flags.update(k for k in ("hq","garrison","engineer") if row[k] is True)
        if set(row["issues"])-{"ENGINEER"}:
            continue
        rank,sp=row["level"],row["stack"]
        for low in (False,True):
            if low and rank=="company":
                continue
            for active in ((False,True) if row["hq"] else (None,)):
                result=m.weight(row,shell=low,attached=active,expected=receipts[key])
                after={"division":a["chart"][1],"brigade":a["chart"][3],"battalion":0}
                expected=0 if active is False else after[rank] if low else sp
                require(expected==result,"DQ_WEIGHT")
                gross.append([key,low,active,result])
    freight=[]
    for n in range(101):
        for p in range(101):
            result=m.auxiliary(a,n,p)
            truck,points=a["truck"][0],a["supply"][0]
            half=n//truck+bool(n%truck)
            replacement=p//points+bool(p%points)
            require(result==dict(road_halves=half,replacement=replacement),"DQ_ROAD")
            freight.append([n,p,half,replacement])
    records=[t,gross,[changes,proposals,pins],freight]
    return dict(anchor=digest(records),marks=dict(flags),weights=len(gross),levels=dict(grouped),
                faces=len(roots),disputed=len(t["disputed"]),issues=dict(issues),aux=len(freight),
                candidates=len(proposals),activated=0,strict_grants=0),records
