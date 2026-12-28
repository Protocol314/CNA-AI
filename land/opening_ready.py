"""EQ. Check opening personnel against source rows before any movement decision."""
from collections import defaultdict
from copy import deepcopy

from . import arrival_strength,characteristics,counter_sizes,initial,opening_grades,site_orders
from .entry_identity import _date
from .kernel import canonical,digest,integer,require,token


def _sealed(row,key="seal"):
    return type(row) is dict and row.get(key)==digest({k:r for k,r in row.items() if k!=key})


def _ids(xs):
    require(type(xs) is list and all(map(token,xs)) and len(set(xs))==len(xs),"EQ_KEYS")
    return set(xs)


def _check(v):
    require(type(v) is dict and v.keys()=={"base","army","arrival","loads","marks","catalog",
            "identity","school","proof"} and initial._hash(v["proof"]),"EQ_INPUT")
    b=v["base"]
    require(_sealed(b) and _date(b["date"]) and b["date"]==[1,1] and b["activated"] is False
            and b["strict"]=="UNRESOLVED" and initial._hash(b["stop"]),"EQ_MANIFEST")
    units=v["army"]["units"]
    grades=opening_grades.assess(v["army"],expected=digest(v["army"]))
    require(units.keys()==b["units"].keys() and canonical(grades["pieces"])==canonical(b["roots"])
            and b["special"].keys()<=units.keys() and not units.keys()&b["omitted"].keys(),"EQ_SET")
    expected=(units.keys()-b["special"].keys())|b["omitted"].keys()
    for key in ("arrival","loads","marks"):
        h=v[key]
        require(type(h) is dict and h["activated"] is False and h["strict"]=="UNRESOLVED"
                and h["units"].keys()==expected,"EQ_ROSTER")
        if key!="arrival":
            require(digest(h["units"])==h["seal"],"EQ_CONTENTS")
    cat=v["catalog"]
    require(cat["seal"]==digest(cat["index"]) and cat["strict"]=="UNRESOLVED","EQ_CATALOG")
    for k,x in b["omitted"].items():
        q=v["marks"]["units"][k]
        require(x["kind"]=="SHIP" and x["physical"]==q["face"] and x["evidence"]==q["seal"]
                and q["level"] is None and _sealed(q),"EQ_NAVAL")
    linked=defaultdict(list)
    for k,u in units.items():
        row=b["units"][k]
        require(site_orders._site(u["at"]) or u["at"].startswith("BOX/") and token(u["at"][4:]),
                "EQ_LOCATION")
        require(canonical(u)==canonical(row["unit"]) and row["service"]["physical"]==u["physical"]
                and canonical(row["grade"])==canonical(grades["grades"][k]),"EQ_SNAPSHOT")
        root=k
        while units[root]["attached"]:
            root=units[root]["attached"]
        require(row["controller"]==root,"EQ_CONTROL")
        linked[root].append(k)
    for root,group in linked.items():
        amounts=[0,0,0]
        for k in group:
            p=b["units"][k]
            require(all(type(p[t]) is list and len(p[t])==3 and all(integer(i) for i in p[t])
                        for t in ("received","controlled")) and
                    (k==root or not any(p["controlled"])),"EQ_TRANSPORT")
            amounts=[x+y for x,y in zip(amounts,p["received"],strict=True)]
        require(amounts==b["units"][root]["controlled"],"EQ_RECEIPTS")
    return linked


def _training(v,groups):
    units=v["base"]["units"]
    x=v["school"]
    require(type(x) is dict and x.keys()=={"students","teacher","proof"}
            and initial._hash(x["proof"]),"EQ_SCHOOL")
    students=_ids(x["students"])
    require(students=={k for k,r in units.items() if "TRAINING" in r["unit"]["holds"]},
            "EQ_STUDENTS")
    if not students:
        require(x["teacher"] is None,"EQ_NONE")
        return None
    instructor=x["teacher"]
    roots={units[k]["controller"] for k in students}
    require(len(roots)==1 and token(instructor) and instructor in units and instructor not in students
            and units[instructor]["unit"]["side"]=="CW","EQ_TEACHER")
    root=next(iter(roots))
    who=units[root]["unit"]
    require(set(groups[root])==students and who["side"]=="CW" and who["kind"]=="hq"
            and who["level"]=="division","EQ_COURSE")
    return dict(root=root,teacher=instructor,students=sorted(students),
                colocated=who["at"]==units[instructor]["unit"]["at"])


def _identity(v):
    s=v["identity"]
    require(_sealed(s) and s["strict"]=="UNRESOLVED" and s["activated"] is False
            and initial._hash(s["proof"]),"EQ_DZ")
    joined=_ids(s["opening"])
    require(joined=={k for k,x in s["entries"].items() if x["use"]=="OPENING"
                    and x["status"]=="JOINED"} and joined<=v["base"]["units"].keys()
            and not v["base"]["units"].keys()&_ids(s["pending"]),"EQ_OPENING")
    used=set()
    for k in joined:
        e=s["entries"][k]
        p=v["base"]["units"][k]["unit"]
        require(e["face"]==p["physical"] and e["at"]==[1,1] and e["reason"] is None
                and all(_date(e[t]) for t in ("at","printed","legacy"))
                and type(e["piece"]) is list and len(e["piece"])==5
                and all(token(x) and "?" not in x and x.upper() not in
                        ("UNKNOWN","UNREAD","UNRESOLVED") and (i==1 or x!="-")
                        for i,x in enumerate(e["piece"][:4]))
                and e["piece"][4] is (p["kind"]=="hq"),"EQ_PAIR")
        tickets=_ids(e["tickets"])
        require(not used&tickets and (e["legacy"]==e["printed"]==[1,1] or tickets),"EQ_TICKET")
        used.update(tickets)
    return joined


def _grade(v,k,d,q,role):
    # Recreate the original marking. The DZ resolution is a separate decision.
    issues=set()
    if "IDENTITY" in q["issues"]:
        issues.add("IDENTITY")
    if d["audit"]=="HELD" or {"DATE","REVIEW","SPLIT"}.intersection(d["issues"]):
        issues.add("ENTRY_REVIEW")
    match=counter_sizes._FRAME.fullmatch(q["mark"])
    require(match and role==q["role"],"EQ_ROLE")
    fields=counter_sizes._grade(v["army"]["weights"],match,role,issues)
    u=v["army"]["units"][k]
    require(issues==_ids(q["issues"]) and issues<=set(u["holds"])
            and all(canonical(q[t])==canonical(n) for t,n in fields.items())
            and q["grade"]==u["grade"] and q["level"]==u["level"]
            and q["hq"] is (u["kind"]=="hq"),"EQ_MARKS")


def _entry(v,k,joined):
    p=v["base"]["units"][k]
    u=p["unit"]
    holds=set(u["holds"])
    if k in v["base"]["special"]:
        require("H03" in holds and u["at"]==v["base"]["special"][k]
                and u["kind"]=="hq" and k not in joined,"EQ_SPECIAL")
        return dict(role="HQ",morale=None,pace=None,code=None,nation=None,printed_motor=None,
                    armed=None,issues=[],tickets=[],resolved=[],pending=sorted(holds))
    a,d,q=[v[key]["units"][k] for key in ("arrival","loads","marks")]
    require(_sealed(a,"receipt") and _sealed(q) and q["loadout"]==digest(d)
            and d["source"]==a["receipt"] and a["subject"]==q["subject"]==k
            and a["evidence"]==v["arrival"]["evidence"] and q["proof"]==v["marks"]["proof"]
            and a["source"]["physical"]==q["face"]==u["physical"] and not a["activated"]
            and a["source"]["side"]==u["side"]==("CW" if d["nation"]=="CW" else "AX"),"EQ_FACE")
    printed=a["printing"]
    source=a["source"]
    code=d["code"]
    require(printed["code"]==a["code"] and (code==a["code"] or d["audit"]=="HELD"
            and {"CODE_REVIEW","ALTERNATIVE"}<=set(d["issues"])),"EQ_CODE")
    require(_date(source["at"]) and (source["at"]==[1,1] or k in joined)
            and (source["at"]!=[1,1])==("DATE" in d["issues"])
            and source["review"] is ("REVIEW" in d["issues"]),"EQ_DATE")
    raw=arrival_strength._read(dict(locator=source["locator"],reading=printed),source["locator"])
    require(all(canonical(a[t])==canonical(raw[t]) for t in ("kind","toe","lots")),
            "EQ_EQUIPMENT")
    nation=d["nation"]
    char=v["catalog"]["index"][nation][code]
    require(char["code"]==code and canonical(char)==canonical(
            characteristics._profile(nation,char["printed"])),"EQ_PROFILE")
    _grade(v,k,d,q,char["role"])
    require(d["audit"] in ("NONE","CHECKED","ENTRY_ONLY","HELD") and
            (d["pace"] is None if d["audit"]=="HELD" else integer(d["pace"]))
            and canonical(a["lots"])==canonical([[r["model"],r["qty"],r["restriction"]]
                                                   for r in d["lots"]]),"EQ_EQUIPMENT")
    if d["audit"]!="HELD":
        rates=[l["fields"]["cpa"] for l in d["lots"]]
        require(d["pace"]==characteristics.pace(char,char,rates)["common"]
                and (d["audit"]=="NONE")== (not d["lots"]),"EQ_PACE")
        if raw["kind"]=="NORMAL" and char["maximum"] is not None:
            require(integer(d["toe"],1) and d["toe"]==char["maximum"],"EQ_AMOUNT")
        elif raw["toe"] is not None:
            require(integer(d["toe"],1) and d["toe"]==raw["toe"],"EQ_AMOUNT")
    t=a["printing"]
    require(type(t) is dict and type(t["basic"]) is int
            and (t["entry"] is None or type(t["entry"]) is int)
            and canonical(a["morale"])==canonical([t["basic"],t["basic"] if t["entry"] is None
                                                       else t["entry"]]),"EQ_MORALE")
    if u["kind"] not in ("company","hq"):
        if "PART" in holds:
            require("SPLIT" in d["issues"] and integer(d["toe"],2)
                    and u["current"]==[1,d["toe"]-1],"EQ_PART")
        elif "STRENGTH" in holds:
            require(u["current"] is None,"EQ_HELD")
        else:
            require(integer(d["toe"],1) and d["toe"]==u["current"]
                    and char["maximum"]==u["maximum"] and d["audit"]!="HELD","EQ_STRENGTH")
    done=set()
    tickets=[]
    if k in joined:
        e=v["identity"]["entries"][k]
        require(e["legacy"]==a["source"]["at"],"EQ_LEGACY")
        tickets=e["tickets"]
        if "IDENTITY" in q["issues"]:
            done.add("IDENTITY")
            if "ENTRY_REVIEW" in q["issues"] and d["audit"]!="HELD" and (
                    set(d["issues"])<={"DATE","REVIEW"} and "REVIEW" in d["issues"]):
                done.add("ENTRY_REVIEW")
    return dict(role=q["role"],morale=a["morale"],pace=d["pace"],code=code,nation=nation,
                printed_motor=char["motor"],armed=bool(d["lots"]),issues=d["issues"],
                tickets=tickets,resolved=sorted(done),pending=sorted(holds-done))


def _foot(p,entry,group):
    u=p["unit"]
    return (len(group)==1 and not entry["pending"] and entry["role"]=="INB"
            and entry["printed_motor"] is False and not entry["armed"] and not entry["issues"]
            and u["kind"]=="line" and u["level"]=="battalion" and u["assigned"] is None
            and not u["at"].startswith("BOX/") and not p["service"]["marked"]
            and not p["service"]["pure"] and not p["service"]["zero_plus"]
            and (p["service"]["motor"] is None or p["service"]["motor"] is False)
            and not any(p["controlled"]) and p["extra"] is None
            and p["grade"]["active"] and p["grade"]["shell"] is False and integer(entry["pace"],1))


def screen(v,*,expected):
    """Host-side preconditions for isolated infantry examples. No legal orders issued."""
    require(digest(v)==expected,"EQ_PIN")
    try:
        groups=_check(v)
        course=_training(v,groups)
        joined=_identity(v)
        base=v["base"]
        units={k:_entry(v,k,joined) for k in sorted(base["units"])}
        roots={}
        for k,group in sorted(groups.items()):
            detail=[units[n] for n in group]
            waits=sorted(n for n in group if units[n]["pending"])
            row=base["units"][k]
            candidate=(not course or course["teacher"] not in group) and _foot(row,units[k],group)
            roots[k]=dict(members=sorted(group),held=waits,at=row["unit"]["at"],
                          provisional=candidate,foot=candidate and row["service"]["motor"] is False,
                          rates=sorted({d["pace"] for d in detail if d["pace"] is not None}),
                          unknown=sorted(n for n in group if units[n]["pace"] is None))
        out=deepcopy(dict(proof=expected,manifest=base["seal"],course=course,units=units,
                          roots=roots,carry=base["holds"],activated=False,strict="UNRESOLVED"))
        return out|dict(seal=digest(out))
    except (TypeError,KeyError,IndexError,AttributeError) as exc:
        raise ValueError("EQ_SCHEMA") from exc
