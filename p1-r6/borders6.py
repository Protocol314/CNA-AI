"""Bounded readings from native JPEG scans. Inner contrast is not a closure test."""
from source6 import check, digest


def geometry(name,west,east):
    check(len(name)==4 and name[:2] in ("AB","BC","CD","DE")
          and name[2:].isdigit() and 1<=int(name[2:])<=60,"ROW")
    def pos(label):
        check(label[0] in name[:2] and label[1:3]==name[2:] and len(label)==5
              and label[3:] in ("33","34","01","02"),"AXIS")
        return "ABCDE".index(label[0])*33+int(label[3:])
    return pos(east)-pos(west)


def contrast(profile):
    pos,lo,near=profile[:3]
    check(type(pos) is int and 170<=pos<=340 and all(type(n) is int and 0<=n<=255
          for n in (lo,near)),"PROFILE")
    return near-lo


def compare(prev,raw):
    held={r["id"]:r for r in prev["edges"] if r["decision"] not in ("CLOSED_PAIR","KEEP_SEPARATE")}
    r=raw["R/map"]
    other=raw["M/map"]["rows"]
    profiles=r["profiles"]
    check(len(held)==len(r["rows"])==len(other)==len(profiles)==20 and
          held.keys()==profiles.keys(),"EDGE_COVERAGE")
    result=[]
    for us,them in zip(r["rows"],other,strict=True):
        key,digits,rim=us
        src=held.pop(key)
        check(key==them[0] and len(them)==5 and them[-1] and len(digits)==4
              and set(digits)<={"Y","?"} and rim in ("?","C","O"),"PAIR")
        a,b=key[:2]
        row=key[2:]
        slots=[a+row+"33",a+row+"34",b+row+"01",b+row+"02"]
        check(slots[:3]==[c["slot"] for c in src["cells"]] and
              geometry(key,slots[0],slots[2])==1 and geometry(key,slots[2],slots[0])==-1
              and geometry(key,slots[1],slots[2])==0 and geometry(key,slots[2],slots[3])==1,"D02")
        flags=them[1:4]
        for i,(marker,prior) in enumerate(zip(flags,src["cells"],strict=True)):
            check(len(marker)==3 and marker[0] in "Y?" and marker[1] in "CO?"
                  and marker[2]==prior["surface"],"CELL")
        scan=profiles[key]
        left,right=scan["west"],scan["east"]
        check(len(left)==3 and len(right)==4 and len(right[-1])==13 and all(
              type(n) is int and 0<=n<=255 for n in right[-1]),"PIXEL_PROFILE")
        inner=[contrast(left),contrast(right)]
        # Private inspection threshold. A busy background can mask a line.
        legible=all(m[0]=="Y" and d=="Y" for m,d in zip(flags[1:],digits[1:3],strict=True))
        outer=flags[-1][1] if flags[-1][1]==rim else "?"
        printed=legible and all(c["number"]=="BOTH" for c in src["cells"][1:])
        if printed:
            status="PAIR_ONLY"
        elif outer=="C":
            status="OUTLINE_ONLY"
        elif outer=="O":
            status="OPEN_SCAN"
        else:
            status="OBSCURED"
        check(not (printed and outer=="C"),"NEW_PAIR_REVIEW")
        result.append(dict(id=key,prior=digest(src),slots=slots,review=status,
                           reader=flags,root=digits,root_rim=rim,outer=outer,
                           adjacent_labels=digits[0]+digits[3],contrast=inner,
                           low_contrast=min(inner)<40,profiles=scan,prior_decision=src["decision"],
                           prior_open=src["cells"][-1]["closure"]=="O",printed_pair=printed,
                           projected_delta=[1,0],source="maps",ref="GEO",note=them[-1],
                           movement=False,placement=False,create_cell=False,alias_applied=False,
                           terrain="UNRESOLVED",strict="UNRESOLVED",hold="H01"))
    check(not held,"OMISSION")
    return result
