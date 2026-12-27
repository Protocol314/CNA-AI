"""CQ. Recalculate terrain and column changes from both readings of the map."""
from collections import Counter
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_corrected import certificate
from land_fronts import _independent
from land_mixed import _read, tables
from land_siting import sources
from land_terrain import EDGES, LAND
from land import strongpoints
from land.kernel import canonical, digest, require
from tests_land.test_strongpoints import engagement, ground, helper

_PINS = ("5455f21d9f8a4711b9aed97a68000477bf7a3c6bd2b69084ea1546d5a4fca3e9",
         "616f44121f5b395012bcf59a9d74a98e3860e08a1d752d2905fab5dcaf26ce17")
_AT = "7beba2c27b3e926268d45eedffd34857be6339c3dba420ee1cafc58f18cc1cef"
_GUN = "a89aadfb46a2712d35a2286c80f45bae752db6a24c54150aa4c73a74528da219"
_TABLES = "10c5975009f9b0b55d8157164807d6f424fd0f78fa2b20405dbb3d418f11abf3"


def _source():
    pair = [_read("p2-cq/"+k,p) for k,p in zip(("first","second"),_PINS,strict=True)]
    require([r["reader"] for r in pair]==["first","second"] and
            canonical(pair[0]["values"])==canonical(pair[1]["values"]),"CQ_READINGS")
    a,b = [r["values"] for r in pair]
    r = _read("p2-at/reader-a",_AT)
    n,close = a["text"]
    require(a["pin_level"]==r["pin_level"] and a["limit"]==r["fort_limit"]
            and a["bonus"]==r["engineer"] and a["penalty"]==r["mine"]
            and [n]==r.pop("unknown_close") and r["fort"][str(n)]["close"]!=close
            and a["fort"]==[[r["fort"][str(i)][key] for key in ("barrage","anti","close")]
                           for i in range(1,r["pin_level"]+1)],"CQ_FORT")
    del r["hit"]
    r.update(land=dict(zip(LAND,a["land"],strict=True)),edges=dict(zip(EDGES,a["edges"],strict=True)),
             text_close={str(n):close})
    require(r["land"]["city"] is None,"CQ_CITY")
    r["land"]["city"] = [0,0,0]
    return r,b,digest([sources(),list(_PINS),_AT,_GUN,_TABLES])


def _site(config,side,category,level):
    r,b,proof = config
    return engagement(side,level,category=="city")|dict(rules=r,proof=proof,land=category)


def _sites(config):
    _,b,_ = config
    log = []
    for index,kind in enumerate(LAND):
        limits = (b["pin_level"] if kind=="city" else
                  0 if kind in ("mountain","salt","desert","delta") else b["limit"])
        for side,n,armor,profile in product(("CW","AX"),range(limits+1),(True,False),
                                           ("TEXT","COMMON","CHART")):
            v = _site(config,side,kind,n)
            v["profile"] = profile
            v["target"]["armor"] = armor
            v["support"] = {"e":helper(side=side)}
            level = b["fort"][n-1] if n else [0,0,0]
            base = b["land"][index] or [0,0,0]
            want = level[2]+base[2]
            if n==b["text"][0] and profile!="CHART":
                want = None if profile=="COMMON" else b["text"][1]+base[2]
            assist = want+b["bonus"] if n and kind!="city" and want is not None else None
            shell = base[0] if armor and kind!="city" else min(level[0],base[0])
            s = strongpoints.compare(v,expected=digest(v))
            require(s["shift"]==dict(close=want,anti=min(base[1],level[1]),barrage=shell)
                    and s["assisted"]==assist and not s["approved"]
                    and s["ignore_pin"]==(n==b["pin_level"]),"CQ_HEX")
            log.append([side,index,n,armor,profile,s])
    return log


def _ways(config):
    out = []
    _,b,_ = config
    for kind,via in product(EDGES,("","track","road","rail")):
        v = _site(config,"AX","clear",0)
        v["ways"] = {"b":[[kind],via]}
        s = strongpoints.compare(v,expected=digest(v))
        _,anti,close = b["edges"][EDGES.index(kind)]
        ok = {"cliff_up":(),"cliff_down":("track",),"ridge":("road","track"),
              "down":("road","track")}.get(kind)
        open_ = ok is None or via in ok
        require(s["shift"]==dict(barrage=0,anti=anti if open_ else None,close=close)
                and s["fire"]==("OPEN" if open_ else "FORBIDDEN"),"CQ_CROSSING")
        out.append([kind,via,s])
    # Worked cases. The same assault in two profiles, plus the opposite slopes.
    ex = _site(config,"CW","rough",b["text"][0])
    ex["ways"] = {"b":[["ridge"],""]}
    values = {}
    for mode in ("TEXT","COMMON","CHART"):
        ex["profile"] = mode
        values[mode] = strongpoints.compare(ex,expected=digest(ex))["shift"]["close"]
    change = b["land"][LAND.index("rough")][2]+b["edges"][EDGES.index("ridge")][2]
    require(values==dict(TEXT=change+b["text"][1],COMMON=None,
                         CHART=change+b["fort"][b["text"][0]-1][2]),"CQ_EXAMPLE")
    ex = _site(config,"CW","clear",0)
    ex["origins"].append(ground("c"))
    ex["assault"]["other"] = "c"
    ex["ways"] = {"b":[["cliff_up"],""],"c":[["down"],""]}
    opposite = strongpoints.compare(ex,expected=digest(ex))
    require(opposite["shift"]["close"]==sum(b["edges"][EDGES.index(k)][2]
                                            for k in ("cliff_up","down")),"CQ_OPPOSITE")
    return out,[values,opposite]


def _markers(config):
    _,b,_ = config
    records = []
    for side,n,target,a,c in product(("AX","CW"),(0,1),range(3),range(3),range(3)):
        owner = "CW" if side=="AX" else "AX"
        def cell(place,i):
            return ground(place,owner if i else None,known=i!=2)
        v = _site(config,side,"clear",n)
        v.update(target=dict(cell("a",target),fort=n),origins=[cell("b",a),cell("c",c)])
        v["assault"]["other"] = "c"
        test = strongpoints.compare(v,expected=digest(v))
        possible = set()
        # Enumerate truths, origin inclusion and both readings of anti stacking.
        for m,x,y in product(*[((False,True) if q==2 else (bool(q),)) for q in (target,a,c)]):
            for covered in {x,y}:
                shield = b["fort"][0][1] if n else 0
                close = b["fort"][0][2] if n else 0
                for lower in {covered,covered or m}:
                    bonus = -b["penalty"] if lower else 0
                    for aa in {shield+bonus,min(shield,bonus)}:
                        possible.add((aa,close-(b["penalty"] if m or covered else 0)))
        for i,k in enumerate(("anti","close")):
            options = {p[i] for p in possible}
            require(test["shift"][k]==(options.pop() if len(options)==1 else None),"CQ_UNKNOWNS")
        for marker in [v["target"],*v["origins"]]:
            if not marker["known"]:
                marker["decoy"] = True
                require(strongpoints.compare(v,expected=digest(v))==test,"CQ_EXPOSURE")
        records.append([side,n,target,a,c,test["shift"]])
    return records


def _shots(config,tables_,b,shots):
    a = tables_["anti"]
    f = tables_["barrage"]
    receipts = []
    for kind,table,ref in (("anti",a,b["anti_by_power"]),("barrage",f,shots["none_last_by_points"])):
        for lvl in range(config[1]["pin_level"]+1):
            site = _site(config,"CW","city",lvl)
            shift = config[1]["fort"][lvl-1][int(kind=="anti")] if lvl else 0
            for idx in range(len(ref)):
                points = (idx if kind=="anti" else idx+1)*table["divisor"]
                pairs = product(range(1,table["faces"]+1),repeat=2)
                for pos,(x,y) in enumerate(pairs):
                    packet = dict(engagement=site,kind=kind,power=points or table["zero_raw_max"],
                                  table=table,dice=[x,y])
                    result = strongpoints.resolve(packet,expected=digest(packet))
                    if kind=="anti":
                        actual = ref[max(0,idx+shift)][max(0,pos//2-1)]
                    else:
                        adjusted = idx+shift*2
                        pinned = adjusted>=0 and 10*x+y>ref[adjusted] and lvl!=config[1]["pin_level"]
                        actual = "PIN" if pinned else "NONE"
                    require(result["outcome"]==actual and result["shift"]==shift
                            and result["dice"]==[x,y],"CQ_FIRE")
                    receipts.append([kind,lvl,idx,x,y,actual])
    return receipts


def _close(config,t,b):
    over = _read("p2-e/overrun-B","7d905c562134bd0487efb584ef1a8b6de865f84d38e41b249a64df21cb8ec7c1")
    cert,_ = certificate()
    authority = digest(cert)
    bands = b["bands"]+over["bands"]
    n,d = config[1]["text"]
    both = config[1]
    checks = []
    ceiling = max(abs(x) for x in bands if x is not None)+1
    offset = ceiling*3
    pairs = list(product(range(1,len(t["prisoners"])+1),repeat=2))
    for policy,assisted in product(("TEXT","CHART"),(False,True)):
        v = _site(config,"AX","rough",n)
        v.update(profile=policy,support={"helper":helper()},ways={"b":[["ridge"],"road"]})
        fort = d if policy=="TEXT" else both["fort"][n-1][2]
        shift = (fort+both["land"][LAND.index("rough")][2]+both["edges"][EDGES.index("ridge")][2]
                 +int(assisted)*both["bonus"])
        for i,cap in enumerate(bands):
            base = cap if cap is not None else ceiling
            if i==0:
                base -= 1
            # Equal sizes, no ratio shift. Vary morale independently before clipping.
            morale = i%3-1
            stats = dict(attacker=(base+offset)*t["divisor"],defender=offset*t["divisor"],
                         a_size="battalion",d_size="battalion",morale=morale,helped=assisted)
            col = min(len(bands)-1,max(0,i+shift+morale))
            for index,y in enumerate(pairs):
                x = pairs[-index-1]
                dice = [*x,*y]
                packet = dict(engagement=v,kind="close",power=stats,dice=dice,table=t)
                expected = _independent(b,over,col,x,y)
                fix = b["erratum"]
                conflict = bands[col]==fix["band"] and fix["from"]<=10*y[0]+y[1]<fix["to"]
                status = "PRINTED"
                try:
                    result = strongpoints.resolve(packet,expected=digest(packet))
                except ValueError as exc:
                    if conflict:
                        require(str(exc)=="UNRESOLVED_CRT_OVERLAP","CQ_OVERLAP")
                        packet["certificate"] = cert
                        result = strongpoints.resolve(packet,expected=digest(packet),authority=authority)
                        status = "CORRECTED"
                    else:
                        require(expected is None and str(exc)=="UNRESOLVED_CRT_GAP","CQ_GAP")
                        status = "GAP"
                else:
                    require(not conflict and expected is not None,"CQ_PRINTED")
                if status!="GAP":
                    require(result["outcome"]==expected and result["column"]==col and
                            result["shift"]==shift and result["dice"]==dice,"CQ_ASSAULT_RESULT")
                checks.append([policy,assisted,i,base,morale,col,shift,dice,status,expected])
    return checks


def run():
    config = _source()
    sites = _sites(config)
    boundaries,examples = _ways(config)
    markers = _markers(config)
    data = tables()
    r = _read("p2-e/reading-B",_TABLES)
    fire = _shots(config,data,r,_read("p2-d/second",_GUN)["line"])
    close = _close(config,data["close"],r)
    outcomes = Counter(r[-2] for r in close)
    require(set(outcomes)=={"PRINTED","CORRECTED","GAP"},"CQ_COVERAGE")
    records = [config[2],sites,boundaries,examples,markers,fire,close]
    return dict(anchor=digest(records),sites=len(sites),
                disputed_close=sum(x[-1]["shift"]["close"] is None for x in sites),
                edges=len(boundaries),forbidden=sum(x[-1]["fire"]=="FORBIDDEN" for x in boundaries),
                marker_combinations=len(markers),fire=dict(Counter(r[0] for r in fire)),
                assaults=dict(outcomes),columns=len({row[2] for row in close}),
                extra_draws=0,strict_grants=0),records
