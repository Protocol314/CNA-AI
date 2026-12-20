"""BO. Validate a physical cohort against a loss and detachment truth table."""
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import index
from land_mixed import _read, tables
from land_muster import _settings
from land_siting import archive, sources
from land import eligibility, encounter, grades
from land.kernel import canonical, digest, require

_BK = "5ecf86902a8781933ab09b899d50df949041642eca005cf0149da410e89be714"
_AX = "15448a99eb653d150122951e9418c5e96ad431bb6a9d0e58e9a45204d681dcf9"
_A = "c5d06ebbff2076b80273b772518d420f2dd3660c2b7da693e47e2e21ea6f711a"
_B = "ea2954201605e26c924f8d3ae924bf6f709b5644ab5e5f0ba45da7faf658da32"


def raw():
    proof = sources()
    a,b = [_read("p2-bo/shell-"+k,p) for k,p in zip("ab",(_A,_B),strict=True)]
    require(canonical(a) == canonical(b) and a["integratedThreshold"] is None
            and a["ratio"] == [[1,2],[1,4],[2,3],[1,2]],"BO_READ")
    rows,faces = index("oa"),index("faces")
    index_by_coord = {tuple(r["locator"][1:]):r["subject"] for r in rows.values()
                      if r["locator"][0] == "charts-axis" and r["role"] == "PRIMARY"}
    opening = archive("BK",_BK)
    view = archive("AX",_AX)[0]
    pair = _settings()["pair"]
    require(set(pair) == {index_by_coord[tuple(x)] for x in a["integrated"]}
            and not index("findings",13)["H06"]["released"],"BO_PAIR")
    maximum,m = a["maximum"]

    def data(k,level,parent,slots,role):
        unit = opening[0]["proposed"][k]
        f = view[k]["physical"]
        require(unit["physical"] == f and unit["side"] == "AX" and faces[f]["status"] == "AGREE"
                and all(x["proposed"][k] == unit for x in opening)
                and faces[f]["a"] == faces[f]["b"] == k and not view[k]["hold"]
                and view[k]["at"] == [1,1],"BO_PHYSICAL")
        return dict(physical=f,level=level,at=unit["main"],side="AX",assigned=parent,
                    attached=parent,role=role,known=True,maximum=slots,
                    current=None if role == "hq" else slots)

    full = []
    for page,table,d,*branches in a["formations"]:
        lookup = lambda line: index_by_coord[page,table,line]
        root = lookup(d)
        people = {root:data(root,"division",None,len(branches),"hq")}
        for h,start,end in branches:
            parent = lookup(h)
            people[parent] = data(parent,"brigade",root,end-start+1,"hq")
            for n in range(start,end+1):
                key = lookup(n)
                people[key] = data(key,"battalion",parent,maximum,"line")
        require(len({p["at"] for p in people.values()}) == 1 and len(people) == 9,"BO_COHORT")
        full.append([root,people])
    singles = {k:data(k,"brigade",None,m,"single") for k in pair}
    require(all(u["physical"] == pair[k] for k,u in singles.items()),"BO_FACE")
    return dict(proof=digest([proof,_AX,_BK,_A,_B]),full=full,singles=singles,pair=pair)


def _probe(src,units):
    v = dict(proof=src["proof"],pair=src["pair"],units=units)
    result = grades.assess(v,expected=digest(v))
    require(not result["approved"],"BO_PROMOTION")
    return result["grades"]


def _ordinary(src,close):
    receipt = []
    for root,initial in src["full"]:
        hqs = sorted(k for k,u in initial.items() if u["level"] == "brigade")
        leaves = [sorted(k for k,u in initial.items() if u["assigned"] == h) for h in hqs]
        for mask in product((False,True),repeat=8):
            units = deepcopy(initial)
            expected = []
            for j,key in enumerate(hqs):
                if not mask[j]:
                    units[key]["attached"] = None
                hits = mask[2+j*3:5+j*3]
                for k,low in zip(leaves[j],hits,strict=True):
                    if low:
                        units[k]["current"] = 1
                if mask[j] and sum(hits) <= 1:
                    expected.append(key)
            grade = _probe(src,units)
            require(grade[root]["counted"] == expected and grade[root]["shell"] == (len(expected)<2),
                    "BO_ORACLE")
            size = grade[root]["effective"]
            shift = encounter.clash["_size"](size,"battalion",close)
            require(shift == -encounter.clash["_size"]("battalion",size,close) > 0,"BO_SIZE")
            # AX's earlier gate accepts only fully qualified combinations.
            if len(expected) == 2:
                for k,u in units.items():
                    u.update(hq=u["role"] == "hq",shell=grade[k]["shell"])
                require(eligibility.qualify(units,root)["brigades"] == expected,"BO_AX")
            receipt.append([root,list(mask),expected,size,shift,digest(grade)])
    return receipt


def _special(src):
    receipt = []
    for k,u in src["singles"].items():
        for n,linked in product(range(1,u["maximum"]+1),[True,False,None]):
            # Synthetic parent at this position. No claims about historical attachment.
            head = dict(level="division",at=u["at"],side="AX",assigned=None,attached=None,
                        role="hq",known=True,maximum=1,current=None,physical="test-head")
            roster = {"head":head,k:dict(u,current=n,attached="head" if linked else None,
                                         known=linked is not None)}
            try:
                answer = _probe(src,roster)
            except ValueError as exc:
                require(linked is None and str(exc) == "UNRESOLVED_BO_ATTACHMENT","BO_LINK")
                result = "unknown"
            else:
                require(linked is not None and answer[k]["shell"] is
                        (False if n == u["maximum"] else None),"BO_INDIRECT")
                r = answer["head"]
                if not linked:
                    require(r["shell"] is True and not r["counted"],"BO_NO_PARENT")
                    result = "detached"
                elif n == u["maximum"]:
                    require(r["shell"] is False and r["counted"] == [k],"BO_DIRECT")
                    result = "full"
                else:
                    require(r["shell"] is None and r["pending"] == [k],"BO_REDUCED")
                    result = "pending"
            receipt.append([k,n,linked,result])
    return receipt


def run():
    src = raw()
    normal = _ordinary(src,tables()["close"])
    special = _special(src)
    records = [src,normal,special]
    return dict(anchor=digest(records),ordinary=len(normal),grades=dict(Counter(q[3] for q in normal)),
                shifts=len(normal)*2,integrated=dict(Counter(q[3] for q in special)),
                historical_attachments_granted=0,approved=0),records
