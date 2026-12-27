"""DQ. Physical markings and the table of organizational equivalents."""
import re

from . import initial,loadout
from .kernel import canonical,digest,integer,require,token


_GRADES=("division","super","brigade","battalion","company")
_FRAME=re.compile(r"([CBRXDN?])(H?)(0|[1-9][0-9]*|[-?])(G?)([Ee]?)")


def _table(w):
    require(type(w) is dict and w.keys()=={"chart","shell","truck","supply"},"DQ_TABLE")
    regular=w["chart"]
    require(type(regular) is list and len(regular)==5 and all(integer(n) for n in regular)
            and regular[-1]==0 and all(a>b for a,b in zip(regular,regular[1:]))
            and canonical(w["shell"])==canonical([regular[1],regular[3],regular[3],0,None]),
            "DQ_LEVELS")
    for k,denominator in (("truck",2),("supply",1)):
        row=w[k]
        require(type(row) is list and len(row)==2 and all(integer(n,1) for n in row)
                and row[1]==denominator,"DQ_AUX")


def auxiliary(w,trucks,replacements):
    """Single convoy and one replacement pool, before any local exemptions."""
    _table(w)
    require(integer(trucks) and integer(replacements),"DQ_QUANTITY")
    t,r=w["truck"][0],w["supply"][0]
    return dict(road_halves=(trucks+t-1)//t,replacement=(replacements+r-1)//r)


def _key(x):
    require(type(x) is list and len(x)==3 and all(integer(i,1) for i in x),"DQ_LOCATOR")
    return tuple(x)


def _read(rows,places):
    require(type(rows) is list,"DQ_INPUT")
    marks={}
    for line in rows:
        require(type(line) is list and len(line)==2,"DQ_LINE")
        pos,raw=line
        key=_key(pos)
        require(key in places and key not in marks and token(raw),"DQ_TARGET")
        match=_FRAME.fullmatch(raw)
        require(match and (match[3]!="-" or raw=="N-"),"DQ_FIELD")
        marks[key]=match
    require(marks.keys()==places.keys(),"DQ_COVER")
    return marks


def _join(v,result):
    people=v["loadout"]["roster"]["report"]
    faces=v["faces"]
    require(type(faces) is dict and faces.keys()==people["by_face"].keys(),"DQ_FACE_SET")
    places={}
    for face,r in faces.items():
        uid=people["by_face"][face]
        require(type(r) is dict and r.keys()=={"position","subject","primary","status","a","b"}
                and r["primary"] is True and r["subject"]==uid==r["a"]
                and ((r["status"] in ("AGREE","REVIEW_MATCH") and r["b"]==uid)
                     or (r["status"]=="ROOT_REREAD" and r["b"] is None))
                and result["units"][uid]["source"]==people["units"][uid]["receipt"],"DQ_OWNER")
        key=_key(r["position"])
        require(key not in places,"DQ_COLLISION")
        places[key]=face
    return places


def _grade(w,raw,role,issues):
    symbol,h,number,g,e=raw.groups()
    points=int(number) if number.isdecimal() else None
    index=w["chart"].index(points) if points in w["chart"] else None
    if symbol=="N" and points is not None:
        issues.add("NO_SYMBOL")
    if points is None or index is None:
        issues.add("BLANK" if number=="-" else "POINTS")
    elif symbol not in ("DN","XRN","XRN","BRN","CBRN")[index]:
        issues.add("SYMBOL")
    if role is None:
        issues.add("NO_ROLE")
    elif bool(h)!=(role=="HQ"):
        issues.add("HQ_MISMATCH")
    elif index is not None:
        if h:
            accept=index<=2
        elif role=="IND":
            accept=index in (1,2)
        else:
            accept=index==(4 if role.endswith("C") or role=="CO" else 3)
        if not accept:
            issues.add("ROLE")
    if e=="e":
        issues.add("ENGINEER")
    if not issues<={"NO_SYMBOL","IDENTITY","ENTRY_REVIEW","ENGINEER"}:
        index=None
    tag=_GRADES[index] if index is not None else None
    level="brigade" if tag=="super" else tag
    return dict(mark=raw[0],stack=points,hq=bool(h),garrison=bool(g),engineer=None if e=="e" else bool(e),
                level=level,grade=tag,shell=w["shell"][index] if tag else None)


def review(v,*,expected):
    require(type(v) is dict and digest(v)==expected and
            v.keys()=={"loadout","faces","weights","readers","first","second"},"DQ_PIN")
    readers=v["readers"]
    require(type(readers) is list and len(readers)==2 and all(map(initial._hash,readers))
            and readers[0]!=readers[1],"DQ_READERS")
    _table(v["weights"])
    prior=loadout.review(v["loadout"],expected=digest(v["loadout"]))
    places=_join(v,prior)
    a,b=[_read(v[k],places) for k in ("first","second")]
    require(set(map(id,v["first"])).isdisjoint(map(id,v["second"])),"DQ_REPEAT")
    coords=[id(x[0]) for k in ("first","second") for x in v[k]]
    coords.extend(id(r["position"]) for r in v["faces"].values())
    require(len(coords)==len(set(coords)),"DQ_SHARED_POSITION")
    units,disputed={},[]
    for pos,f in sorted(places.items()):
        face=v["faces"][f]
        k=face["subject"]
        load=prior["units"][k]
        role=v["loadout"]["roster"]["catalog"]["index"][load["nation"]].get(load["code"],{}).get("role")
        issues=set()
        if face["status"]!="AGREE":
            issues.add("IDENTITY")
        if load["audit"]=="HELD" or not {"DATE","REVIEW","SPLIT"}.isdisjoint(load["issues"]):
            issues.add("ENTRY_REVIEW")
        if a[pos][0]!=b[pos][0]:
            disputed.append(k)
            issues.add("CONFLICT")
            item=dict.fromkeys(("mark","stack","hq","garrison","engineer","level","grade","shell"))
        else:
            item=_grade(v["weights"],a[pos],role,issues)
        item.update(face=f,subject=k,position=list(pos),role=role,issues=sorted(issues),
                    proof=expected,loadout=digest(load))
        units[k]=item|dict(seal=digest(item))
    return dict(units=units,proof=expected,seal=digest(units),disputed=sorted(disputed),
                strict="UNRESOLVED",activated=False)


def weight(r,*,expected,shell,attached=None):
    """Return gross points of one root, before terrain, city and route exceptions."""
    require(type(r) is dict and digest(r)==expected
            and r.keys()=={"mark","stack","hq","garrison","engineer","level","grade","shell","face",
                           "subject","position","role","issues","proof","loadout","seal"}
            and type(r["hq"]) is bool and initial._hash(r["proof"]) and initial._hash(r["loadout"])
            and r.get("seal")==digest({k:x for k,x in r.items() if k!="seal"})
            and r.get("level") in ("division","brigade","battalion","company")
            and r["issues"] in ([],["ENGINEER"]) and type(shell) is bool
            and (type(attached) is bool if r["hq"] else attached is None),"UNRESOLVED_DQ_WEIGHT")
    if attached is False:
        return 0
    value=r["shell" if shell else "stack"]
    require(integer(value),"UNRESOLVED_DQ_SHELL")
    return value
