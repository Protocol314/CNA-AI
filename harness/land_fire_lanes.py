"""CU. Replay the CQ shots and compare them with the column-by-power reading."""
from collections import Counter
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_garrison import chart_sources
from land_mixed import _read,tables
from land_siting import archive
from land_strongpoints import _source,_site,_TABLES
from land import fire_lanes as f
from land.kernel import canonical,digest,require

_A = "d54c2525ea8e437c23d8f625e6ca9ff4c233debebb28ebe654f5ae518f8ff463"
_B = "653b7f48f3bcdda81f14e00f2db5a32be5448d63cc34abc9804d6a8016e7b1ee"
_CQ = "8f8ca2b5e4168200d73446e6d6213fc1a458e3d6f60a9564bae90bb4698b3de5"


def inputs():
    a,b = [_read("p2-cu/"+k,pin) for k,pin in (("first",_A),("second",_B))]
    require(a["reader"]=="first" and b["reader"]=="second"
            and canonical(a["values"])==canonical(b["values"]),"CU_READINGS")
    config = _source()
    raw = tables()["anti"]
    require(raw.keys()=={"refs","faces","divisor","zero_raw_max","phasing_shift","return_divisor",
                         "rows","example_1443","example_25"},"CU_META")
    t = {k:raw[k] for k in ("faces","divisor","zero_raw_max","phasing_shift","rows")}
    reading = _read("p2-e/reading-B",_TABLES)["anti_by_power"]
    note = b["values"]
    r = config[0]
    require(t["zero_raw_max"]==note["zero"] and t["phasing_shift"]==note["row"]
            and [r["fort"][str(i)]["anti"] for i in range(1,r["pin_level"]+1)]==note["fort"]
            and all(r["land"][k][1]==note[k] for k in ("rough","mountain","vegetation"))
            and r["edges"]["up"][1]==r["edges"]["down"][1]==note["slope"]
            and r["edges"]["ridge"][1]==note["ridge"]
            and r["edges"]["cliff_down"][1]==note["cliff"]
            and len(t["rows"][0][2])==len(reading),"CU_FOOTNOTE")
    e = _site(config,"CW","clear",0)
    e["proof"] = digest([config[2],chart_sources(),_A,_B])
    v = dict(scene=e,table=t,scope="COMMON",reply="COMMON",cap="COMMON",floor="COMMON")
    return v,note,reading


def _old(v,note,ref):
    saved = archive("CQ",_CQ)[5]
    records = []
    issued = set()
    for kind,n,idx,x,y,prior in saved:
        if kind!="anti":
            continue
        key = n,idx,x,y
        require(key not in issued,"CU_DUPLICATE")
        issued.add(key)
        shift = note["fort"][n-1] if n else 0
        scale = v["table"]["divisor"]
        raw = idx*scale or note["zero"]
        q = f._shot(v,raw,[shift],[x,y],True)
        row = max(0,(x-1)*3+(y-1)//2+note["row"])
        cell = ref[max(0,idx+shift)][row]
        low = idx>0 and idx+shift<=0
        require(cell==prior and q["floor"]==low and
                q["options"]==sorted({cell,0} if low else {cell}),"CU_CQ")
        records.append([n,idx,x,y,prior,low,q["damage"]])
    require(len(issued)==2448 and sum(r[-2] for r in records)==180
            and sum(r[-1] is None for r in records)==50,"CU_POPULATION")
    return records


def _numbers(v,note,ref):
    t = v["table"]
    counts = Counter()
    rows = []
    maximum = len(ref)-1
    values = set(range(1,t["divisor"]+1)) | {i*t["divisor"] for i in range(2,maximum+4)}
    for raw,offset,active in product(sorted(values),range(-4,1),(False,True)):
        n = (raw+t["divisor"]//2)//t["divisor"]
        conventional = max(0,min(maximum,n)+offset)
        alternative = min(maximum,max(0,n+offset))
        outcomes = []
        for index,(x,y) in enumerate(product(range(1,t["faces"]+1),repeat=2)):
            j = max(0,index//2+(note["row"] if active else 0))
            lo = ref[conventional][j]
            hi = ref[alternative][j]
            options = {lo,hi}
            if not conventional and raw>note["zero"]:
                options.add(0)
            q = f._shot(v,raw,[offset],[x,y],active)
            require(q["options"]==sorted(options) and
                    q["damage"]==(min(options) if len(options)==1 else None),"CU_DAMAGE")
            counts["verified" if len(options)==1 else "held"] += 1
            outcomes.append(q["damage"])
        rows.append([raw,offset,active,outcomes])
    return rows,dict(counts)


def _lanes(v,note):
    e = v["scene"]
    cases = [None,"up","down","ridge","cliff_down"]
    records = []
    totals = Counter()
    for a,b,shooters in product(cases,cases,(["b"],["b","c"])):
        e = e | dict(origins=[e["origins"][0],e["origins"][0]|{"at":"c"}],
                     assault={"u":"b","v":"c"},
                     ways={k:[[item],"track"] for k,item in (("b",a),("c",b)) if item})
        ctx = v|dict(scene=e)
        answer = f.lanes(ctx,shooters,expected=digest([ctx,shooters]))
        immune = [key for key,feature in (("b",a),("c",b)) if feature=="cliff_down"]
        require(answer["immune"]==immune,"CU_PROTECTED")
        if len(immune)==1:
            require(answer["outgoing"] is None and answer["incoming"] is None,"CU_MIXED")
            totals["mixed"] += 1
        else:
            values = {None:0,"up":note["slope"],"down":note["slope"],
                      "ridge":note["ridge"],"cliff_down":note["cliff"]}
            force = values[a] if a==b or {a,b}=={"up","down"} else 0
            choices = {force,values[a]} if len(shooters)==1 else {force}
            require(answer["outgoing"]==sorted(choices)
                    and answer["incoming"]==([] if immune else sorted(choices|{0})),"CU_TERRAIN")
            totals["different" if len(choices)>1 else "same"] += 1
        records.append([a,b,shooters,answer])
    return records,dict(totals)


def run():
    v,note,ref = inputs()
    replay = _old(v,note,ref)
    numbers,checked = _numbers(v,note,ref)
    lanes,geometry = _lanes(v,note)
    records = [[v["scene"]["proof"],_CQ],replay,numbers,lanes]
    return dict(anchor=digest(records),rechecked=len(replay),floor=sum(x[-2] for x in replay),
                disputed=sum(x[-1] is None for x in replay),comparison=checked,
                geometry=geometry,strict_grants=0),records
