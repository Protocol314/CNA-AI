"""CS. Correct one single-reader cell and compare its complete published population."""
from fractions import Fraction
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_siting import archive
import land_raids
import land_rulings
import land_season_clock
from land import commando,engine,objectives,rulings,special
from land.kernel import canonical,digest,require

_A = "d7070b5534d4514b8332fe0dfb14a87c79c9aaf7c09754d09ca4a27353af2ab1"
_B = "29465af9d638b201b25aa274d1e393a4c78ffa7dfc24722b89cdbe125fb07116"
_AU = "e12665b31cd5d689008d37b2ae534518918550d9d1bbb357a9658832ef543b4a"
_AY = "894fafb311610f41a63680a442a614f19783cf6cf38e5d4d9f636f8086f6458c"
_OLD = "6dd485c92ded1fafd8af1ddb5b6d2ff33823d7bd290a3cbba352dab60611c73e"


def inputs():
    a,b = [_read("p2-cs/"+label,pin) for label,pin in (("first",_A),("second",_B))]
    clock = land_season_clock.raw()
    require(a["reader"]=="first" and b["reader"]=="second"
            and canonical(a["values"])==canonical(b["values"]),"CS_READERS")
    return a["values"],b["values"],clock["dates"],digest([_A,_B,clock["proof"]])


def _impact(r,second):
    old = _read("p2-au/command-a",_OLD)
    corrected = old | r
    require([k for k in old if old[k]!=corrected[k]]==["sas"]
            and sum(x!=y for x,y in zip(old["sas"],r["sas"],strict=True))==1,"CS_DIFF")
    previous = archive("AU",_AU)
    require(land_raids.run()[0]["anchor"]==_AU,"CS_PREVIOUS")
    moves,command,air = previous
    for x,y,g,value,role in command:
        require(value==objectives.effect(corrected,[x,y],guarded=g)
                and role==special.rommel([x,y],corrected,stacked=True,entire=True,combat=True),
                "CS_COMMAND")
    ay = archive("AY",_AY)
    table,rules,reading,_ = land_rulings.inputs()
    checks = []
    faces = range(1,rules["faces"]+1)
    presence = next([x,y] for x,y in product(faces,repeat=2) if x+y!=corrected["absent_sum"])
    for row,rolls in sorted(reading.items()):
        for code,_ in rolls:
            ctx = dict(available=True,stacked=True,dice=presence,rules=corrected)
            t = rulings.adjust(table,camp="AX",base=rules["max_morale"],cohesion=int(row),
                                dice=list(divmod(code,10)),rules=rules,command=ctx,preview=True)
            checks.append([row,code,t])
    require(checks==ay[6:6+len(checks)] and len(checks)==288,"CS_AY")
    results,changed = [],[]
    for (d,n),entry in zip(product(faces,range(1,101)),air,strict=True):
        expected = Fraction(second["sas"][d-1]*n,100)
        require(entry[:2]==[d,n],"CS_FRAME")
        try:
            value = objectives.planes(r,d,{"group":n})["group"]
        except ValueError as err:
            require(str(err)=="UNRESOLVED_AU_SAS_ROUNDING" and expected.denominator>1,"CS_HOLD")
            value = None
        else:
            require(value==expected,"CS_EXPECTED")
        results.append([d,n,value])
        if value!=entry[2]:
            changed.append([d,n,entry[2],value])
    new_hold = sum(x[-1] is None for x in changed)
    require(len(changed)==100 and new_hold==90 and all(x[2] is not None for x in changed),
            "CS_AFFECTED")
    impacts = dict(superseded="AU/run-"+_AU[:16],screened=len(results),changed=len(changed),
                   corrected=len(changed)-new_hold,new_hold=new_hold,
                   held=sum(x[-1] is None for x in results),previous_hold=sum(x[-1] is None for x in air),
                   unaffected=[len(moves),len(command),len(checks)])
    return impacts,[[_AU,_AY,_OLD,_A,_B],changed,results]


def _series(r,dates,proof,second):
    # Independent timetable for a stationary target. Other operations are synthetic.
    n = 3*len(dates)
    stages = [dict(target="guarded" if i%17==2 else "open",before=1,after=1,
                   supplied=i>=second["supply_duration"],escort=None,return_home=False,train=True)
              for i in range(n)]
    source = dict(proof=proof,rules=r,dates=dates,first=0,previous=None,
                  mode="sea",motor=False,distance=r["sea_block"]+1,coastal=True,stages=stages,
                  air={"x":{"a":53,"b":200},"y":{"a":28}},toe=2,maximum=4,
                  reserve=2*second["replacement_cost"],trained=0,loss=0,refit=True)
    h = engine.Engine(commando.name,commando.opening(source,expected=digest(source)),2027)
    ledgers = {k:[53,200,28] for k in ("UP","NEAREST","DOWN")}
    used,attacks = set(),[]
    for i in range(n):
        month = tuple(dates[i//3][:2])
        raid = (month not in used and i%17!=2 and
                (not attacks or i>attacks[-1]+second["raid_gap"]))
        require((["RAID",[]] in h.candidates("CW"))==raid
                and h.observe("CW")["automatic"]==(i<second["supply_duration"]),"CS_CLOCK")
        h.submit(str(i),i,"CW","RAID" if raid else "PASS",[])
        s = h.state
        cost = 2+(2*second["sea_cost"] if not i else 0)+int(raid)*second["raid_cost"]
        require(s["spent"]==cost,"CS_CP")
        if raid:
            used.add(month)
            attacks.append(i)
            for key,values in ledgers.items():
                for j,num in enumerate(values):
                    f = Fraction(num*second["sas"][s["die"]-1],100)
                    values[j] -= {"UP":-(-f//1),"NEAREST":(f+Fraction(1,2))//1,"DOWN":f//1}[key]
                x,y,z = values
                require(s["variants"][key]=={"x":{"a":x,"b":y},"y":{"a":z}},"CS_LOSSES")
    h.submit("final",n,"CW","REFIT",[2])
    cp = h.checkpoint()
    events = cp["record"]["events"]
    require([i for i,e in enumerate(events) if e["draws"]]==attacks
            and sum(d["accepted"] for e in events for d in e["draws"])==len(attacks)
            and h.state["toe"]==4 and h.state["reserve"]==0 and h.state["air"] is None
            and h.state["phase"]=="UNRESOLVED" and h.candidates("CW")==[]
            and engine.restore(cp,expected=digest(cp)).state==h.state,"CS_END")
    return [cp,attacks,h.state["held"],ledgers],dict(stages=n,raids=len(attacks),
            disputed=len(h.state["held"]),commands=h.version,draws=cp["record"]["cursor"])


def run():
    r,second,dates,proof = inputs()
    impact,rows = _impact(r,second)
    trial,metrics = _series(r,dates,proof,second)
    records = rows+trial
    return dict(anchor=digest(records),impact=impact,strict_grants=0,**metrics),records
