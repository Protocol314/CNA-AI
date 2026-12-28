"""EY. Verify private roster, instructor capacity, classroom and EW checkpoint."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_academy import inputs as details,_roster
from land_catalog import index
from land_short_column import inputs as trials
from land_siting import archive
from land import engine,short_training as m
from land.kernel import SIDES,canonical,digest,require


_EW="c546a235ed56cce53e34a4681f77237b74ba1ab0a304529824a21200b6462a06"


def inputs():
    r,proof,_,x,t=details()
    labels,_,students,tutor,key=_roster(x,t)
    sites=labels[x["cw"][0]]+labels[x["cw"][1]]+labels[x["cw"][2]]
    rates=r|dict(schools={"CW":sites,"AX":labels[x["axis"][0]]},home=labels[x["cw"][2]])
    for tags,mode,v in trials():
        q=v["ticket"]["source"]["source"]
        require(q["school"]==dict(students=students,teacher=tutor,proof=key),"EY_GROUP")
        yield tags,mode,dict(trial=v,rules=rates,proof=digest([proof,key,_EW]))


def _witness(v,people,faces,oa):
    trial=v["trial"]
    b=trial["entry"]["base"]
    q=trial["ticket"]["source"]["source"]
    group=q["school"]
    students=group["students"]
    row=b["units"]
    positions={row[k]["unit"]["at"] for k in students}
    at,=positions
    require(len(students)==10 and row[group["teacher"]]["unit"]["at"]!=at,"EY_REMOTE")
    site=trial["ticket"]["stop"]["sites"][at]
    other=set(site["pieces"])-set(students)
    require(len(other) in (0,3) and all(row[k]["controller"]==students[0] for k in students)
            and set(tuple(q["arrival"]["units"][k]["morale"]) for k in students)=={
                tuple(q["arrival"]["units"][students[0]]["morale"])},"EY_CHAIN")
    eligible=[]
    for k in sorted(other):
        u=row[k]["unit"]
        src=people[k]["entry"]
        individual=faces[src["face"]]
        label=oa[src["oa"]]
        require(src["basis"]=="CORROBORATED" and individual["id"]==u["physical"]
                and individual["primary"] and individual["status"]=="AGREE"
                and individual["subject"]==individual["a"]==individual["b"]==label["subject"]==k
                and label["at"]==src["at"]==[1,1] and not label["uncertain"]
                and individual["observed"]==[label["key"]]*2,"EY_FACE")
        a=q["arrival"]["units"][k]
        profile=q["catalog"]["index"]["CW"][a["code"]]
        if profile["role"]=="ARB":
            require(u["kind"]=="gun" and a["lots"],"EY_GUN")
            continue
        require(profile["role"]=="INB" and u["level"]=="battalion"
                and u["assigned"] is u["attached"] is None and not u["holds"]
                and u["current"]==u["maximum"]==profile["maximum"] and u["current"]>0
                and a["morale"]==[a["printing"]["basic"]]*2
                and a["source"]["locator"]==label["locator"] and not a["lots"],"EY_TUTOR")
        eligible.append(k)
    require(len(eligible)==(2 if other else 0),"EY_CHOICE")
    return at,eligible


def _trial(v,before,teacher):
    p=m.bind(v,expected=digest(v))
    h=engine.Engine(m.name,m.opening(p,expected=p["seal"]),before["seed"])
    count=0
    for e in before["record"]["events"]:
        if h.state["phase"]=="COURSE":
            op,args=("STUDY",[teacher]) if teacher else ("WAIT",[])
            h.submit("class"+str(count),h.version,"CW",op,args)
            count+=1
        h.submit(e["id"],h.version,e["actor"],e["action"],e["args"])
    cp=h.checkpoint()
    require(h.state["phase"]=="END" and count==18 and not any(h.candidates(k) for k in SIDES)
            and not h.disposition().strict and not h.disposition().ranked,"EY_DONE")
    out=m.release(v,cp,expected=digest(cp))
    require(canonical(out["column"])==canonical(before) and len(out["reports"])==count
            and cp["record"]["cursor"]==before["record"]["cursor"]
            and all(e["action"] not in ("STUDY","WAIT") or not e["draws"]
                    for e in cp["record"]["events"]),"EY_MATCH")
    return cp,out


def run():
    prior=archive("EW",_EW)
    people,faces,oa=map(index,("subjects","faces","oa"))
    records=[]
    totals=Counter()
    instructors=set()
    _,_,_,x,_=details()
    initial,basic=x["initial"]
    for (tags,mode,v),(label,how,before,position) in zip(inputs(),prior,strict=True):
        require(tags==label and mode==how,"EY_ARCHIVE")
        site,eligible=_witness(v,people,faces,oa)
        teacher=eligible[int(mode=="LIFT")] if eligible else None
        cp,out=_trial(v,before,teacher)
        program=cp["start"]["classroom"]["plan"]
        require(sorted(program["plans"])==eligible and position["stop"]==out["stop"]
                and all(position["positions"][k]==site for k in out["students"]+eligible),
                "EY_STAY")
        t=v["trial"]["ticket"]
        require(out["students"]==sorted(t["source"]["source"]["school"]["students"]),"EY_MORAL")
        sizes=t["source"]["source"]["base"]["roots"]
        stack=t["stop"]["sites"][site]["outcomes"][0][0]
        if teacher:
            instructors.add(teacher)
            stack-=sizes[teacher][0]
        credit=0
        due=0
        for record,wave,row in zip(out["reports"],v["trial"]["admission"]["waves"],
                                   position["periods"],strict=True):
            credit+=int(bool(teacher))
            bound,progress=divmod(credit,x["morale_period"])
            due+=sum(g["reserve"] for g in wave if g["at"]==site)
            remain=(basic-initial)*x["morale_period"]-credit
            require(record==dict(at=row["date"],teacher=teacher,progress=progress,
                    base=initial+bound,remaining=remain,reserved=due,occupied=stack+due),"EY_AUDIT")
            totals["classes" if teacher else "waits"]+=1
        require(out["morale"]==dict.fromkeys(out["students"],initial+bound) and remain>0
                and out["strict"]=="UNRESOLVED" and out["activated"] is False,"EY_NO_GRADUATION")
        totals.update(instructed=int(bool(teacher)),improvements=bound,orders=len(cp["record"]["events"]),
                      draws=cp["record"]["cursor"])
        records.append([tags,mode,cp,{k:y for k,y in out.items() if k!="column"}])
    require(len(records)==8 and totals["instructed"]==4 and len(instructors)==2,"EY_SAMPLES")
    return dict(anchor=digest(records),cases=len(records),tutors=len(instructors),**totals,
                graduates=0,activated=0,strict_grants=0),records
