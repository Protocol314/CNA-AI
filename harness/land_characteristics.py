"""DN. National unit rows, independent readings and the authenticated opening."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_axis_pool import _LINKS,_lines,index
from land_arrival_strength import _inputs as dm_inputs,_PINS as dm_pins
from land_mixed import _read
from land_modernization import inputs as earlier
from land_siting import archive
from land import characteristics as m
from land.kernel import digest,canonical,require

_DM = "fa0758f6bf0d6f9be4ef995756f468b61d3fdeb50d03f876f395affeec022a90"
_PINS = {
    "firstvariant":"0fbbb7cb5d0ba95de03be5dc43d410932888a9519fc294bf490572a65c54f629",
    "secondvariant":"d36adef0173be067d3b6392d7dd2ed4e0c181c90099114a3e9d93095f53381f7",
    "confirm":"903e32f5b39dfb5a0f5780bbbfdd3e53c55e879e2660567d0dc0743e832c0df1",
    "extra":"141d3259a9402e5280feea12cb78bf7b452790a40448a9bf969d22cc2992fece",
    "first":"5cb5c0caae7727c11787d5bb2f482a72c9ea238ea9fbcd8eb9f3a40f99ec33e9",
    "second":"fcc0326f8c441f85a32fce9ba119e9f5fad1c299ff8f68dc8cf111557092110d",
}


def readings():
    values = {}
    for name,pin in _PINS.items():
        value = _read("p2-dn/"+name,pin)
        require(value["reader"]==name,"DN_READER")
        values[name] = value["values"]
    a,b,x = values["first"],values["second"],values["extra"]
    require(values["firstvariant"]==values["secondvariant"],"DN_BOOKLETS")
    x["editions"] = values["firstvariant"]
    edits = [(k,i) for k,rows in a.items() for i,(p,q) in enumerate(zip(rows,b[k],strict=True))
             if p!=q]
    repair = {(k,i):v for k,pairs in values["confirm"].items() for i,v in pairs}
    require(len(edits)==len(repair)==4 and repair.keys()==set(edits),"DN_EDITS")
    corrections = []
    for (k,i),row in repair.items():
        require(row in (a[k][i],b[k][i]),"DN_THIRD")
        corrections.append([k,i,a[k][i],b[k][i],row])
        a[k][i],b[k][i] = row.copy(),row.copy()
    readers = [digest([_PINS[k],_PINS["confirm"]]) for k in ("first","second")]
    v = dict(readers=readers,first=a,second=b)
    return v,x,corrections


def chart():
    v,x,corrections = readings()
    table = m.catalog(v,expected=digest(v))
    require({n:len(rows) for n,rows in table["index"].items()}=={"CW":43,"IT":50,"DE":31},
            "DN_COUNT")
    return table,x,corrections


def _prior(table):
    previous = earlier()[0]["rules"]["classes"]
    samples = []
    for nation,units in previous.items():
        for code,row in units.items():
            current = table["index"][nation][code]
            ratings = current["ratings"]
            require(row[1:]==[ratings["anti"] or 0,ratings["attack"],ratings["defense"],
                    current["maximum"]],"DN_BOUNDARY")
            samples.append([nation,code,row])
    proofs = {l["id"]:l for l in _lines("p2-a/review-001/links-001",_LINKS)}
    cases = []
    current = index("register",13)
    for i,case in ((2,"3.36"),(3,"3.4"),(10,"4.46")):
        k = f"SEP-{i:03d}-1"
        p = proofs[k]
        require(p["index_case"]==case and p["status"]==current[k]["status"] and
                not (p["applied_private"] or p["project_effect"] or current[k]["applied"])
                and current[k]["strict"]=="UNRESOLVED","DN_ERR")
        cases.append([p,current[k]])
    return samples,cases


def inputs():
    table,x,changes = chart()
    report = archive("DM",_DM)[1]
    source,reread = dm_inputs()
    source["by_row"].update(reread)
    source["readers"][0] = digest([dm_pins["row"],dm_pins["reread"]])
    require(digest(source)==report["evidence"],"DN_DM")
    nations = {}
    for k,r in report["units"].items():
        s = r["source"]
        book,page,_,_ = s["locator"]
        if s["side"]=="AX":
            require(book=="charts-axis" and page<=18 or book=="errata-1979-09" and page==4,"DN_IT")
            nations[k]="IT"
        else:
            require(s["side"]=="CW" and book=="charts-cw","DN_CW")
            nations[k]="CW"
    v = dict(source=source,report=report,catalog=table,nations=nations,alternatives=x["aliases"])
    result = m.assess(v,expected=digest(v))
    return v,result,x,changes


def _versions(table,variant):
    idx = table["index"]
    it,speed,limit = variant["IT"]
    require(idx["IT"][it]["cpa"]==speed and idx["IT"][it]["maximum"]==limit
            and len(idx["DE"])==variant["count"],"DN_BOOKS")
    other = {}
    for code,old,new in variant["DE"]:
        sample = idx["DE"][code]
        printed = sample["printed"].copy()
        require(printed[2]==old and old!=new and code not in other,"DN_PRINTED")
        printed[2]=new
        other[code] = m._profile("DE",printed)
    evidence = []
    for code,a in idx["DE"].items():
        b = other.get(code,a)
        for n in range(0,a["cpa"]+2):
            expected = sorted({a["cpa"],n}) if code in other and n<a["cpa"] else [
                       a["cpa"] if a["fixed"] else min(a["cpa"],n)]
            actual = m.pace(a,b,[n])
            require(actual==dict(outcomes=expected,common=expected[0] if len(expected)==1 else None,
                                 edition=code in other),"DN_PACE")
            evidence.append([code,n,actual])
    return evidence


def run():
    v,result,x,changes = inputs()
    table,report = v["catalog"],v["report"]
    samples,cases = _prior(table)
    total = Counter()
    checks = []
    for key,link in result["units"].items():
        u = report["units"][key]
        toe,r = u["toe"],link["comparison"]
        total.update(link["issues"])
        if r is None:
            require(toe==link["toe"] and link["issues"],"DN_LOCAL")
            continue
        row = table["index"][link["nation"]][link["candidate"]]
        observed = row["printed"][-2].strip("()")
        ceiling = sum(int(a) for a in observed.split("+"))
        rating = u["printing"]["strength"]
        amount = ceiling if rating=="N" else (int(rating[1:]) if rating[0] in "UO"
                 else sum(int(i.split("x")[0].split("(")[0]) for i in rating.split("+")))
        require(r==dict(toe=amount,room=max(0,ceiling-amount),excess=max(0,amount-ceiling))
                and link["toe"]==amount,"DN_COMPARE")
        checks.append([key,ceiling,amount])
    units = list(result["units"].values())
    profiles = [r for rows in table["index"].values() for r in rows.values()]
    pace = _versions(table,x["editions"])
    rows = [table,result,dict(changes=changes,samples=samples,cases=cases,extra=x),checks,pace]
    require(len(profiles)==124 and len(samples)==24 and len(units)==285,"DN_ALL")
    return dict(anchor=digest(rows),profiles=len(profiles),marks=sum(p["ambiguous"] for p in profiles),
                pace=len(pace),disputed=sum(r["common"] is None for _,_,r in pace),
                old=len(samples),rechecked=len(changes),issues=dict(total),matched=sum(u["matched"] for u in units),
                compared=len(checks),excess=sum(a>b for _,b,a in checks),below=sum(a<b for _,b,a in checks),
                counts=sum(u["toe"] is not None for u in units),activated=0,strict_grants=0),rows
