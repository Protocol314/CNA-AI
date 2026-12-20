"""BH. Two private reviews of the missing opening links, keyed in opposite directions."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from harness.land_catalog import LOCAL, _raw, index, rows
from land import siting
from land.kernel import canonical, digest, require


_A = "e2d7d8b092d7681c46252192d01c8e6e7e7cdfc6075ef34e6d2f34b33bd82211"
_B = "4e277949c72be78b9c8a894d5f7a4fcd02428b5f0006281ba1cc4fbea41ff58f"
_CITY = "cea58c145e5b2ba154b5ffce6e513c29c151151dbb1afd6258f0c2e820167770"
_LINKS = "1fcaf26a6ea7f56c28702f73ff920c61df632c71de5be090e21190caf39eef8d"
_BA = "07d34eaed30804e39c83f40673f81f00e8f6c32d8c66ee65f085949f0f3c386d"
_BB = "dd08903b79932fc4f616c30d70aca33922decfb64a1c8f785992e0c96e27697c"


def archive(step,pin):
    """The publication of the earlier step supplies the external commitment."""
    name = LOCAL/("p2-"+step.lower())/("run-"+pin[:16])/"replay.jsonl"
    batch = list(map(json.loads,name.read_bytes().splitlines()))
    require(digest(batch) == pin,"BH_ARCHIVE_"+step)
    return batch


def sources():
    catalogue = index("sources",13)
    proof = {}
    for key,label in (("charts-axis","ChartsAxis"),("charts-cw","ChartsCW"),("counters","Counters"),
                      ("air-logistics-rules","AirGameRules"),("land-rules","LandGameRules"),
                      ("errata-1979-09","ERR"),("maps","Maps")):
        file, = (LOCAL/"originals").rglob("*"+label+"*.pdf")
        pin = catalogue[key]["sha256"]
        _raw(file,pin)
        proof[key] = pin
    return proof


def _readings():
    a,b = [json.loads(_raw(LOCAL/"p2-bh"/name,pin)) for name,pin in (
        ("by-counter.json",_A),("by-location.json",_B))]
    second = [[side,page,table,x,col,row,kind,parent]
              for side,col,row,page,table,group,kind,parent in b["groups"] for x in group]
    require(canonical(a["claims"]) == canonical(sorted(second)) and len(second) == 23
            and b["detachment"] == a["split"][3:]+a["split"][:3]
            and a["notation"][1:] == b["notation"],"BH_READINGS")
    return a


def raw():
    evidence = sources()
    review = _readings()
    _,roster,setup,*_ = archive("BA",_BA)
    sites = archive("BB",_BB)[0]["points"]
    people,rows_by_id = roster["people"],roster["rows"]
    table,faces,locations = map(index,("oa","faces","contexts"))
    coordinates = {tuple(locations[k]["locator"][2:]):k for k in rows_by_id}
    by_oa = {(p["side"],*table[p["oa"]]["locator"][1:]):k for k,p in people.items()}
    require(len(by_oa) == len(people) == 285 and len(coordinates) == len(rows_by_id) == 41
            and all(locations[k]["locator"][:2] == ["air-logistics-rules",31] for k in rows_by_id),
            "BH_KEYS")
    flags = rows("exceptions")
    require(all(r["applied"] is False and r["at"] == [1,1] and r["kind"] == "ASSIGNMENT"
                and r["rule"] == "D07" and r["source"] == "OA-2" and r["until"] is None
                and r["hold"] == "H03" for r in flags),"BH_RULING")
    exceptions = {r["subject"]:r["parent"] for r in flags}
    require(len(exceptions) == len(flags) == 2 and
            index("register",13)["OA-2"]["status"] == "SPLIT","BH_EXCEPTION_COUNT")
    split = review["split"]
    claims,locators = {},{}
    for side,page,tab,line,col,slot,role,anchor in review["claims"]:
        uid = by_oa[side,page,tab,line]
        rid = coordinates[col,slot]
        r,p = rows_by_id[rid],people[uid]
        face = faces[p["physical"]]
        source = table[p["oa"]]
        require(uid not in claims and source["subject"] == uid and source["at"] == [1,1]
                and source["role"] == "PRIMARY" and source["printed"] == "D"
                and face["primary"] and face["a"] == face["b"] == uid,"BH_FACE")
        if anchor:
            host = by_oa[side,page,tab,anchor]
            require(host in r["direct"] and line > anchor,"BH_MEMBERSHIP")
        elif role == "ATTACHED" and p["aliases"]:
            alias, = p["aliases"]
            host = table[alias]["table"]
            require(table[alias]["subject"] == uid and host in r["groups"],"BH_ATTACHMENT_ROW")
        else:
            host, = r["special"]
        part = None
        if role == "SPLIT":
            require([page,tab,line] == split[:3],"BH_PART")
            part = coordinates[tuple(split[3:])]
        locators[uid] = dict(source=source["locator"],setup=locations[rid]["locator"],
                             physical=face["position"],parent=host)
        claims[uid] = dict(kind=role,row=rid,host=host,part=part)
    *locator,printed = review["notation"]
    key = by_oa[tuple(locator)]
    require(key in claims and printed != printed.upper() and
            table[people[key]["oa"]]["printed"] == printed.upper(),"BH_CASE")
    locators[key]["printed_variant"] = printed
    col,slot,a,b = review["city"]
    rid = coordinates[col,slot]
    city = json.loads(_raw(LOCAL/"p2-bh/city-review.json",_CITY))
    require(sites[city["point"]] == [b] and [a] not in sites and setup["first_line"][rid]["sites"] == [a]
            and city["source"] == locations[rid]["locator"][1:] and city["official"] is False
            and (city["named"],city["printed"]) == (b,a) and city["surface"] in ("LAND","COAST")
            and city["maps"] == [ord(k[0])-64 for k in (b,a)]
            and setup["surface"][a] == "HOLD" and b not in setup["surface"],"BH_MAP_LOCATOR")
    surface = setup["surface"] | {b:city["surface"]}
    data = dict(roster=roster,links=claims,exceptions=exceptions,surface=surface,
                cities=[k for group in sites for k in group],
                corrections=[dict(row=rid,printed=a,mapped=b)])
    proof = dict(sources=evidence,inputs=[_A,_B,_CITY,_BA,_BB],locators=locators,
                 withheld=[r["id"] for r in flags],original=setup["review"])
    return data,proof


def run():
    data,proof = raw()
    result = siting.resolve(data,expected=_LINKS)
    units = result["units"]
    require(len(set(p["physical"] for p in units.values())) == len(units) == 285
            and result["links"] == dict(MEMBER=10,SPLIT=1,ATTACHED=8,GARRISON=2,CORRECTION=2)
            and result["modes"] == dict(SINGLE=19,CHOICE=3,SPLIT=1),"BH_RESULT")
    require(all(row["primary"] and row["row"] in result["rows"] and row["mode"] != "HOLD"
                for row in units.values())
            and all(k in result["rows"][row["row"]] for k,row in units.items()),"BH_ALL_LINKS")
    for k,v in proof["locators"].items():
        r = units[k]
        require(r["host"] == v["parent"] and r["role"] != "PRIOR"
                and r["row"] not in data["roster"]["people"][k]["exclusions"],"BH_LOCATION")
    records = [proof,result]
    return dict(linked=len(units),previous=262,added=len(proof["locators"]),links=result["links"],
                modes=result["modes"],all_modes=dict(Counter(p["mode"] for p in units.values())),
                map_candidates=len(result["corrected"]),case_notes=1,new_arrivals=0,
                activated=0,strict="UNRESOLVED",anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
