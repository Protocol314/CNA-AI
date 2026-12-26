"""CM. Reuse BO identities and both readers, varying relationships in test histories."""
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_grades import raw
from land_mixed import tables
from land_siting import archive
from land import grade_bounds
from land.kernel import canonical, digest, require

_BO = "15b8e821696fd0a8ca5c6e94bf7ef9a761acca1f5e4c9f0c94eac6c2f11c25cf"


def _build(src,rows,idx,single,n,slots,bands):
    root,base = deepcopy(src["full"][idx])
    base[root]["maximum"] = slots
    for head,band in zip(sorted(k for k,u in base.items() if u["level"] == "brigade"),
                         bands,strict=True):
        if band == "shell":
            for u in base.values():
                if u["assigned"] == head:
                    require(u["maximum"] > 2,"CM_STRENGTH")
                    u["current"] = 1
        if band == "out":
            base[head]["attached"] = None
    unit = src["singles"][single]
    base[single] = dict(unit,current=n,attached=root,assigned=None,at=base[root]["at"])
    base["opponent"] = dict(level="battalion",at="test-cell",side="CW",physical="test-counter",
                              assigned=None,attached=None,role="line",known=True,maximum=5,current=4)
    events = [dict(time=[1,i,1,1],unit=single,relation="attached",before=a,after=b)
              for i,a,b in [(2,root,None),(3,None,root)]]
    return dict(proof=src["proof"],events=events,units=base,pair=src["pair"],points={},
                sizes=rows,at=[1,1,1,1],parties={"AX":[root],"CW":["opponent"]},attacker="AX")


def run():
    prior = archive("BO",_BO)
    src = raw()
    require(canonical(src) == canonical(prior[0]),"CM_SOURCE")
    rows = tables()["close"]["sizes"]
    shifts = {a:n for a,b,n in rows if b == "battalion"}
    require(len(shifts) == 2 and len(set(shifts.values())) == 2,"CM_ORACLE")
    records = [dict(source=_BO,table=digest(rows))]
    count = Counter()
    for k,n,linked,label in prior[2]:
        v = _build(src,rows,0,k,n,2,("in","out"))
        v["units"][k]["known"] = linked is not None
        if not linked:
            v["units"][k]["attached"] = None
        v["events"] = []
        try:
            r = grade_bounds.compare(v,expected=digest(v))
        except ValueError as e:
            require(label == "unknown" and str(e) == "UNRESOLVED_BO_ATTACHMENT","CM_UNKNOWN")
            r = str(e)
        else:
            expected = {"pending":None,"full":shifts["division"],"detached":shifts["brigade"]}
            require(label in expected and r["agreed"] == expected[label],"CM_BO_RESULT")
        count["baseline_"+label] += 1
        records.append([k,n,linked,label,digest(v),r])
    configurations = list(product(("in","shell","out"),repeat=2))
    histories = 0
    for idx,(key,unit),slots,bands in product(range(2),sorted(src["singles"].items()),
                                               (2,3,4),configurations):
        for n in range(1,unit["maximum"]+1):
            v = _build(src,rows,idx,key,n,slots,bands)
            history = []
            for os,side in product((1,2,3),("AX","CW")):
                v.update(at=[1,os,1,1],attacker=side)
                result = grade_bounds.compare(v,expected=digest(v))
                eligible = [0] if os == 2 else [1] if n == unit["maximum"] else [0,1]
                # Enumerate lower and upper cases independently of both assess and compare.
                expected = set()
                for extra in eligible:
                    sound = bands.count("in")+extra
                    value = shifts["division" if sound > slots//2 else "brigade"]
                    expected.add(value if side == "AX" else -value)
                require(result["shifts"] == sorted(expected) and not result["missing"]
                        and result["agreed"] == (min(expected) if len(expected) == 1 else None)
                        and not result["approved"] and result["strict"] == "UNRESOLVED","CM_DELTA")
                history.append([os,side,digest(v),result])
                if n == unit["maximum"]:
                    label = "intact"
                elif os == 2:
                    label = "detached"
                else:
                    label = "stable" if len(expected) == 1 else "conditional"
                count[label] += 1
            require(history[0][3] == history[4][3] and history[1][3] == history[5][3],
                    "CM_REATTACH")
            records.append([idx,key,n,slots,list(bands),history])
            histories += 1
    return dict(anchor=digest(records),counts=dict(count),histories=histories,
                comparisons=histories*6,strict_grants=0,actual_relationships=0),records
