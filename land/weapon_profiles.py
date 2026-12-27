"""DO. Compare two impressions without installing an unapproved correction."""
from copy import deepcopy
import re

from . import characteristics as dn,initial
from .kernel import canonical,digest,integer,require,token


def _objects(node):
    if type(node) in (dict,list):
        yield id(node)
        for value in node.values() if type(node) is dict else node:
            yield from _objects(value)


def _fields(a):
    require(type(a) is list and len(a)==9 and all(token(x) for x in a),"DO_FIELDS")


def _parse(row,a):
    _fields(a)
    cpa,*values,fuel,bar=a
    role,nation=row["role"],row["nation"]
    carrier = cpa=="0+"
    require(carrier and nation=="IT" and role in ("LA","HA") or re.fullmatch("[1-9][0-9]*",cpa),
            "DO_CPA")
    require(re.fullmatch("0|[1-9][0-9]*",fuel) and re.fullmatch("-|0|[1-9][0-9]*[RL]",bar),"DO_RATE")
    require((bar!="-")==(role=="TK" or "SP" in row["flags"]),"DO_TRACKS")
    shift = None if bar=="-" else 0 if bar=="0" else int(bar[:-1])*(1 if bar[-1]=="R" else -1)
    later = values[2].endswith("**")
    if later:
        require(nation in ("IT","DE") and role=="AR" and re.fullmatch("[1-9][0-9]*[*][*]",values[2]),
                "DO_LATER")
        values[2] = values[2][:-2]
    require(all(x!="*" for x in values),"DO_MARK")
    if re.fullmatch("[0-9]+½[0-9]+",values[5]):
        values[5]="?"
    ratings,conditional,unknown=dn._ratings(values)
    return dict(model=row["model"],nation=nation,role=role,flags=row["flags"].copy(),
                cpa=int(cpa.rstrip("+")),carrier=carrier,bar=shift,fuel=int(fuel),
                ratings=ratings,conditional=conditional,unknown=unknown,later=later)


def _flags(r):
    s,n,t=r["flags"],r["nation"],r["role"]
    require(type(s) is list and all(token(k) for k in s) and len(set(s))==len(s)<=1,"DO_FLAG")
    if s:
        require(s[0] in ("MINE","US") and n=="CW" and t=="TK"
                or s[0]=="SP" and t in ("AR","AT")
                or s[0]=="LIFT" and (n=="IT" and t=="AR" or n=="DE" and t in ("AR","AT")),
                "DO_SPECIAL")


def _entry(r):
    require(type(r) is dict and r.keys()=={"nation","model","role","flags","cw","ax","note"}
            and r["nation"] in ("CW","IT","DE") and token(r["model"])
            and r["role"] in ("TK","AR","AT","LA","HA"),"DO_ROW")
    _flags(r)
    cw,ax,n = r["cw"],r["ax"],r["note"]
    _fields(cw)
    _fields(ax)
    diff = [i for i in range(9) if cw[i]!=ax[i]]
    base = preview = literal = None
    if n is None:
        a,b = _parse(r,cw),_parse(r,ax)
        if diff==[4] and {cw[4],ax[4]}=={"?","-"}:
            if set(a["unknown"]+b["unknown"])=={"vulnerability"}:
                base = b if b["unknown"] else a
                issue = "PARTIAL"
            else:
                issue = "UNREADABLE"
        elif diff:
            issue = "CONFLICT"
        elif a["unknown"]:
            issue = "UNREADABLE"
        else:
            issue,base="AGREE",a
    else:
        require(type(n) is list and n,"DO_NOTE")
        if n[0]=="ARMOR":
            require(diff==[5] and r["nation"]=="CW" and r["role"]=="TK" and ax[5]=="-"
                    and n==["ARMOR",ax[5],cw[5]] and re.fullmatch("[0-9]+",cw[5]),"DO_ARMOR")
            base=_parse(r,cw)
            issue="CORROBORATED"
        elif n[0]=="ROW":
            require(len(n)==2 and not diff and r["nation"]=="DE" and r["role"]=="TK"
                    and type(n[1]) is list and cw!=n[1] and n[1][:4]==cw[:4],"DO_REPLACE")
            require(all(re.fullmatch("[0-9]+",cw[i]) for i in (4,6,8))
                    and all(re.fullmatch("[0-9]+/[0-9]+",cw[i]) for i in (5,7)),"DO_ORIGINAL")
            preview=_parse(r,n[1])
            issue="ROW_REVIEW"
        else:
            require(len(n)==3 and n[:2]==["CPA","-"] and not diff and r["nation"]=="DE"
                    and r["role"]=="AT" and cw[0]=="-" and cw[-1]=="?" and token(n[2]),"DO_CPA_NOTE")
            literal=[n[2],*cw[1:]]
            preview=_parse(r,[n[2],*cw[:-1]])
            issue="SHIFT_REVIEW"
        require(not (base or preview)["unknown"],"DO_PREVIEW")
    item=dict(printed=deepcopy(r),difference=diff,issue=issue,base=base,preview=preview,
              literal=literal,applied=False)
    return item|dict(seal=digest(item))


def catalog(v,*,expected):
    require(digest(v)==expected and type(v) is dict and v.keys()=={"readers","first","second"}
            and type(v["readers"]) is list and len(v["readers"])==2
            and all(initial._hash(x) for x in v["readers"]) and v["readers"][0]!=v["readers"][1]
            and type(v["first"]) is list and v["first"]
            and canonical(v["first"])==canonical(v["second"])
            and set(_objects(v["first"])).isdisjoint(_objects(v["second"])),"DO_MANIFEST")
    for key in ("first","second"):
        require(all(type(r) is dict and r.get("cw") is not r.get("ax") for r in v[key]),"DO_EDITIONS")
    index={}
    for r in v["first"]:
        item=_entry(r)
        dst=index.setdefault(r["nation"],{})
        require(r["model"] not in dst,"DO_DUPLICATE")
        dst[r["model"]]=item
    return dict(index=index,proof=expected,seal=digest(index),strict="UNRESOLVED")


def at(record,gt,os):
    require(integer(gt,1) and gt<=111 and integer(os,1) and os<=3,"DO_CLOCK")
    require(type(record) is dict and "printed" in record and
            canonical(record)==canonical(_entry(record["printed"])),"DO_RECORD")
    r=deepcopy(record["base"])
    if r is None:
        return None
    if r["nation"]=="DE" and r["role"]=="TK" and gt<31:
        r["bar"]=1
    if r["later"] and gt<63:
        r["ratings"]["anti"]=0
    return r
