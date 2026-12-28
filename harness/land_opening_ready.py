"""EQ. Cross-check authenticated opening personnel, including held and inactive members."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_siting import archive
from land_academy import inputs as training,_roster
from land import opening_ready as m
from land.kernel import digest,require


_PINS={
    "DD":"2c2bd4b6408e3ae8d999bbacbfed1936b54a96a11273eee8209ddbb5291fe365",
    "DM":"fa0758f6bf0d6f9be4ef995756f468b61d3fdeb50d03f876f395affeec022a90",
    "DN":"2a812f0246b7047eb0303a572ee3734e10ddb1a1585374c071e905d2be3328af",
    "DP":"044ff384f187e77758d01d4595b9eabb35faa88faef425db989681bd1e5d159f",
    "DQ":"4e03cb5f5428db9166ffd5a3c4743bdb8fe6368d8674a82e100f20acc4cc9341",
    "DR":"d5fe763ce7c90d7cb7dc1bc6d97ced2b9cbd31145f178b4954e0774591c16f3f",
    "DX":"2df19c89aca0af10eba3043a59eedf9af98750770885eb40b419b8c17e50401f",
    "DZ":"68e92eb482787ad147f616acbbceabf167046885919c4daf6081724e4b8e4d92",
    "EP":"8b20897d5b260b4e6d44cbf59aacf1ea16171cbec17c01929a17d7e8984db20b",
}


def inputs():
    src={k:archive(k,h) for k,h in _PINS.items()}
    _,_,_,roster,detail=training()
    _,rooms,group,teacher,proof=_roster(roster,detail)
    school=dict(students=group,teacher=teacher,proof=proof)
    scripts=[cp["start"] for cp in src["DD"] if cp["domain"]=="DD/academy-v1"
             and cp["start"]["plan"]["plans"].get("course")=={group[0]:teacher}]
    require(len(scripts)==108 and all(x["plan"]["first"]==[1,1] for x in scripts)
            and {(x["units"][group[0]]["at"],x["units"][teacher]["at"])
                 for x in scripts}==set(rooms),"EQ_ENROLLMENT")
    for tags,_,base in src["EP"]:
        name=tags[0]
        plan=src["DR"][0][name]
        layout=src["DX"][0][name]
        require(base["stop"]==layout["stop"]["seal"] and len(group)==10
                and teacher not in group and all(layout["plan"]["units"][k]["at"]==p["unit"]["at"]
                for k,p in base["units"].items()),"EQ_ANCESTRY")
        v=dict(base=base,army=layout["army"],school=school,arrival=src["DM"][1],
               loads=src["DP"][0],marks=src["DQ"][0],catalog=src["DN"][0],
               identity=src["DZ"][0],proof=digest([_PINS,tags]))
        yield tags,v,plan,rooms[int(name[0])]


def _compare(v,plan,sites,r):
    student,tutor=sites
    cohort=v["school"]
    base=v["base"]["units"]
    course=r["course"]
    leader=course["teacher"]
    actual=base[leader]["unit"]["at"]
    locations={base[k]["unit"]["at"] for k in course["students"]}
    require(course["students"]==sorted(cohort["students"]) and
            all(plan["units"][k]["at"]==student for k in cohort["students"])
            and plan["units"][leader]["at"]==tutor and len(locations)==1
            and course["colocated"]==(actual in locations),"EQ_CAMP")
    require(len(base)==len(r["units"])==285 and r["units"].keys()==plan["units"].keys()
            and r["roots"].keys()==plan["groups"].keys(),"EQ_SNAPSHOT_SIZE")
    records=v["arrival"]["units"]
    review=v["marks"]["units"]
    known={k for k in base if k in review and "IDENTITY" in review[k]["issues"]}
    require(len(known)==3 and known<=set(v["identity"]["opening"]),"EQ_DZ_SCOPE")
    raw={k for k,t in base.items() if t["unit"]["holds"]}
    held={k for k,t in r["units"].items() if t["pending"]}
    require(raw==held|known and not held&known and len(raw)==38,"EQ_HELD_COUNT")
    for k,item in r["units"].items():
        u=base[k]["unit"]
        require(all(plan["units"][k][field]==u[field] for field in
                    ("level","side","assigned","attached","physical")),"EQ_PLAN")
        require(set(item["pending"]+item["resolved"])==set(u["holds"])
                and bool(item["resolved"])==(k in known),"EQ_REASONS")
        if k not in records:
            require(k in v["base"]["special"] and item["morale"] is None,"EQ_H03")
            continue
        printed=records[k]["printing"]
        active=printed["entry"]
        if active is None:
            active=printed["basic"]
        require(item["morale"]==[printed["basic"],active] and
                item["pace"]==v["loads"]["units"][k]["pace"],"EQ_LINE")
    for k,g in plan["groups"].items():
        p=r["roots"][k]
        require(p["members"]==sorted(g) and p["held"]==sorted(held.intersection(g)),
                "EQ_MEMBERSHIP")
        if p["provisional"]:
            unit=base[k]
            q=unit["unit"]
            require(k in records and k!=leader and len(g)==1 and not unit["service"]["marked"]
                    and q["assigned"] is None and not q["holds"] and q["kind"]=="line"
                    and review[k]["role"]=="INB" and q["current"]>0 and not any(unit["received"])
                    and not records[k]["lots"] and p["rates"][0]>0 and not p["unknown"],
                    "EQ_INFANTRY")


def run():
    cases=[]
    counts=Counter()
    root_counts=[]
    samples=[]
    for tags,v,plan,sites in inputs():
        r=m.screen(v,expected=digest(v))
        _compare(v,plan,sites,r)
        counts.update(reason for u in r["units"].values() for reason in u["pending"])
        counts["PRIOR_TOGETHER"]+=int(sites[0]==sites[1])
        counts["CLASS_TOGETHER"]+=int(r["course"]["colocated"])
        counts["TEACHER_RELOCATED"]+=int(sites[1]!=v["base"]["units"][
                r["course"]["teacher"]]["unit"]["at"])
        counts["IDENTIFIED"]+=sum(bool(t["resolved"]) for t in r["units"].values())
        counts["PACE"]+=sum(t["pace"] is not None for t in r["units"].values())
        counts["MORALE"]+=sum(t["morale"] is not None for t in r["units"].values())
        counts["FOOT_CONFIRMED"]+=sum(p["foot"] for p in r["roots"].values())
        samples.append({k for k,p in r["roots"].items() if p["provisional"]})
        root_counts.append(len(r["roots"]))
        cases.append([tags,r])
    require(len(cases)==8 and len({r["manifest"] for _,r in cases})==8,"EQ_CASES")
    return dict(anchor=digest(cases),cases=len(cases),entries=285*len(cases),
                held=35*len(cases),counts=dict(counts),groups=sorted(set(root_counts)),
                provisional=sorted(set(map(len,samples))),shared=len(set.intersection(*samples)),
                distinct=len(set.union(*samples)),activated=0,strict_grants=0),cases
