"""DO. Private cross-edition and dated equipment audit of the opening."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_axis_pool import _LINKS,_lines,index
from land_characteristics import inputs as earlier
from land_mixed import _read
from land_siting import archive,sources
from land import weapon_profiles as m
from land.kernel import digest,canonical,require

_DN="2a812f0246b7047eb0303a572ee3734e10ddb1a1585374c071e905d2be3328af"
_PINS={
    "first":"44def16825c262a624eefcf3a588f9d513e864e5a75044fb0b0d0f0e15c0f9cf",
    "second":"8751b02a466532c556c87d80ffda27cb7546644ef6afc9f3d4b4330ad522051e",
}


def readings():
    data={"readers":list(_PINS.values())}
    for name,pin in _PINS.items():
        raw=_read("p2-do/"+name,pin)
        require(raw["reader"]==name,"DO_READER")
        data[name]=raw["values"]
    return data


def chart():
    data=readings()
    t=m.catalog(data,expected=digest(data))
    require({k:len(r) for k,r in t["index"].items()}=={"CW":32,"IT":21,"DE":28},"DO_ALL")
    return t


def inputs():
    v,result,x,_=earlier()
    old=archive("DN",_DN)
    require(canonical([v["catalog"],result,x])==canonical([old[0],old[1],old[2]["extra"]]),"DO_PRIOR")
    return chart(),v,result,x


def _review(t):
    cases={}
    approvals=index("register",13)
    proofs={p["id"]:p for p in _lines("p2-a/review-001/links-001",_LINKS)}
    for k,case,status in (("SEP-011-1","4.47","SUPPORTED"),("SEP-012-1","4.49","SPLIT")):
        a,b=proofs[k],approvals[k]
        require(a["status"]==b["status"]==status and a["index_case"]==case and
                a["source"]=="errata-1979-09:1" and not (a["applied_private"] or
                a["project_effect"] or b["applied"]) and b["strict"]=="UNRESOLVED","DO_PRIOR_ERR")
        cases[k]=[a,b]
    proposals=sorted((p for p in index("proposals").values() if p["link"] in cases),
                     key=lambda p:p["id"])
    guns=[x for x in t["index"]["DE"].values() if x["printed"]["role"]=="AT"]
    seen=set()
    for p in proposals:
        page,field=p["page"],p["field"]
        require(not (p["approved"] or p["applied"]) and p["strict"]=="UNRESOLVED"
                and (page,field) not in seen,"DO_HISTORY")
        seen.add((page,field))
        if p["link"]=="SEP-011-1":
            r=next(iter(t["index"]["CW"].values()))
            require(page=="charts-axis:36" and field=="4.47/first-group/row1/ArmorPrtctn"
                    and r["issue"]=="CORROBORATED","DO_PROTECTION")
            slot,edition=5,"ax"
        else:
            require(page in ("charts-axis:30","charts-cw:29") and field in (
                    "4.49/third-group/row4/CPA","4.49/third-group/row6/CPA"),"DO_PROP")
            r=guns[int(field.split("/")[2][-1])-1]
            slot,edition=0,"ax" if "axis" in page else "cw"
            require(r["issue"]=="SHIFT_REVIEW" and r["literal"]!=r["printed"][edition]
                    and r["literal"][-1]=="?" and r["preview"]["cpa"]==int(p["proposed"]),"DO_INSERT")
        orig=r["printed"]
        require(not r["applied"] and orig[edition][slot]==p["before"]
                and orig["note"][1:]==[p["before"],p["proposed"]],"DO_MATCH")
    require(len(seen)==5,"DO_ERRATA")
    return [cases,proposals]


def run():
    source=sources()
    t,v,result,_=inputs()
    review=_review(t)
    units=v["report"]["units"]
    counts=Counter()
    traces=[]
    for nation,table in t["index"].items():
        for model,r in table.items():
            require(not r["applied"],"DO_NOT_INSTALLED")
            counts[r["issue"]]+=1
            raw=r["printed"]
            cw=raw["cw"]
            times=[]
            for stage in range(333):
                turn,sub=divmod(stage,3)
                data=m.at(r,1+turn,1+sub)
                if data is None:
                    require(r["issue"] in ("SHIFT_REVIEW","ROW_REVIEW","UNREADABLE"),"DO_SUPPRESS")
                    times.append(None)
                    continue
                shift=cw[-1]
                actual=None if shift=="-" else 0 if shift=="0" else int(shift[:-1])*(-1 if "L" in shift else 1)
                if nation=="DE" and raw["role"]=="TK" and stage<90:
                    actual=1
                anti=cw[3]
                power=(None if anti=="-" else 0 if stage<186 and "*" in anti
                       else int(anti.strip("()*")))
                require([data["bar"],data["ratings"]["anti"],data["cpa"],data["fuel"]]
                        ==[actual,power,int(cw[0].rstrip("+")),int(cw[7])],"DO_DATE")
                times.append([actual,power])
            traces.append([nation,model,times])
    joined=[]
    for key,r in sorted(units.items()):
        nation=result["units"][key]["nation"]
        for model,amount,limit in r["lots"]:
            x=t["index"][nation][model]
            require(x["base"] is not None and x["base"]["model"]==model,"DO_LOT")
            joined.append([key,nation,model,amount,limit,x["seal"],x["issue"]])
    names={(n,k) for _,n,k,*_ in joined}
    require(len(names)==26 and len(joined)==138 and len(traces)==81,"DO_TOTAL")
    records=[t,review,source,traces,joined]
    return dict(anchor=digest(records),issues=dict(counts),proposals=len(review[1]),
                models=len(traces),joined=len(joined),types=len(names),
                partial=sum(r[-1]=="PARTIAL" for r in joined),
                clocks=sum(len(row[-1]) for row in traces),
                held=sum(c is None for row in traces for c in row[-1]),
                activated=0,strict_grants=0),records
