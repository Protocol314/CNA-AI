"""D02: printed aliases are evidence of location only. Do not synthesize a board."""
import re

from source5 import check, digest
from boundaries import positions


def read(text):
    check(type(text) is str and re.fullmatch(r"N\?\?|[Y?][CO?][LSM]",text),"CELL")
    return text


def earlier(mark):
    if mark=="?":
        return "???"
    if mark=="N":
        return "N??"
    return "Y"+("C" if mark.isupper() else "O")+mark.upper()


def evaluate(slot,now,prior):
    for field in now:
        read(field)
    all_reads={**prior,"R5-R":now[0],"R5-M":now[1]}
    numbers={tag for tag,t in all_reads.items() if t[0]=="Y"}
    check(not any(t[0]=="X" for t in all_reads.values()),"NUMBER_MISMATCH")
    blank=any(t[0]=="N" for t in all_reads.values())
    check(not (blank and numbers),"NUMBER_CONFLICT")
    if blank:
        check(now==["N??","N??"],"BLANK_CONFLICT")
    # Older readers can support a visible digit. Two abstentions today cannot certify it.
    label=("ABSENT" if blank else "BOTH" if now[0][0]==now[1][0]=="Y"
           else "CORROBORATED" if len(numbers)>=2 and any(x[0]=="Y" for x in now)
           else "MASKED")
    hull={t[1] for t in all_reads.values()}-{"?"}
    cover={t[2] for t in all_reads.values()}-{"?"}
    check(len(cover)<=1,"SURFACE")
    return dict(slot=slot,observations=all_reads,number=label,
                surface=next(iter(cover),None),
                closure=next(iter(hull)) if len(hull)==1 and now[0][1]==now[1][1] else "?")


def edges(old,raw,arch):
    seam,probes=arch[:2]
    original={r["seam"]+str(r["row"]).zfill(2):r for r in seam}
    held={r["id"]:r for r in old["edges"] if r["review"]=="UNRESOLVED"}
    root=raw["R/audit"]["maps"]
    m=raw["M/pairs"]["rows"]
    check(len(held)==len(root)==len(m)==26,"EDGE_TOTAL")
    result=[]
    for left,right in zip(root,m,strict=True):
        name=left[0]
        check(name==right[0] and len(left)==len(right)==6 and left[-1] and right[-1],"PAIR_READ")
        r4=held.pop(name)
        r2=original[name]
        cells=[]
        for i,key in enumerate(positions(r2["seam"],r2["row"])):
            previous={s:earlier(r2[s][i]) for s in "AB"}
            if key in probes:
                previous.update({f"R3-{s}":probes[key][s] for s in "RM"})
                previous["R4-ED"]=r4["probes"][key]
            cells.append(evaluate(key,[left[i+1],right[i+1]],previous))
        signals=[left[4],right[4]]
        check(set(signals)<={"FEATURE","PLAIN","UNKNOWN","NONE","DIFFERENT"},"FEATURE")
        start,overlap,end=cells
        check(start["number"]!="ABSENT" and end["number"]!="ABSENT","MISSING_EDGE")
        pair=None
        if overlap["number"]=="ABSENT":
            check(signals==["NONE","NONE"],"NO_PRINT")
            disposition="NO_NUMBER"
        elif "DIFFERENT" in signals or overlap["surface"]!=end["surface"]:
            disposition="CONFLICT"
        elif all(c["number"] in ("BOTH","CORROBORATED") for c in (overlap,end)):
            disposition="PRINT_PAIR" if all(c["number"]=="BOTH" for c in (overlap,end)) else "MULTI_READ"
            pair=[overlap["slot"],end["slot"]]
        else:
            disposition="FEATURE_ONLY" if signals==["FEATURE","FEATURE"] else "UNRESOLVED"
        # Keep incomplete numbering, an open half and an unknown cut distinct.
        decision="HOLD"
        if disposition=="NO_NUMBER":
            decision="KEEP_SEPARATE"
        elif pair:
            contours={c["closure"] for c in (overlap,end)}
            if "O" in contours:
                decision="OPEN_EDGE"
            elif "?" in contours:
                decision="CUT_PENDING"
            elif disposition=="PRINT_PAIR" and overlap["surface"]==end["surface"]=="L":
                decision="CLOSED_PAIR"
            else:
                decision="MORE_EVIDENCE"
        result.append(dict(id=name,prior_hash=digest(r4),cells=cells,review=disposition,
                           decision=decision,location_candidate=pair if decision=="CLOSED_PAIR" else None,
                           hold="H01",alias_applied=False,
                           pair=pair,basis="D02",signals=signals,notes=[left[-1],right[-1]],
                           closure_pending=any(c["closure"]=="?" and c["number"]!="ABSENT" for c in cells),
                           create_cell=False,access="UNRESOLVED",terrain="UNRESOLVED",
                           movement=False,placement=False))
    check(not held,"LOST_EDGE")
    return result
