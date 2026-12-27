"""CZ. Take over a signed naval window and reconcile crew, stock and damage."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import LOCAL,index,_raw
from land_mixed import _read
from land_siting import archive
from land_commando import inputs as commandos
from land_naval import inputs as fleet_reading
from land import engine,landing as m,naval
from land.kernel import canonical,digest,require
from tests_land.test_landing import job

_A = "49b09d7c73b8d3615967ec26753a09d18904a4757f14062224c86d14fdce2c6e"
_B = "016f7f5646014f6ef10c6dff351fccca65de463ee2ca31e2ff4b243883d0df4d"
_CY = "49555bfd0ae473d23e8bb17adf4b8c09cbd979cd561eba0ae98f2686d797c261"
_CS = "17185a32861b7d960e76bae4b9f3eb9169eaf45b00b7c55cf37a516f7b487589"
_LINKS = "19e3e4fc529a4427380864a4a2106e11f4c7c07cfe370e4d773e8d3776d89bb9"


def inputs():
    x,y = [_read("p2-cz/"+k,p) for k,p in (("first",_A),("second",_B))]
    require(x["reader"]=="first" and y["reader"]=="second"
            and canonical(x["values"])==canonical(y["values"]),"CZ_READING")
    links = {q["id"]:q for q in map(json.loads,
             _raw(LOCAL/"p2-a/review-001/links-001.jsonl",_LINKS).splitlines())}
    status = index("register",13)["ADD-21"]
    note = links["ADD-21"]
    require(not status["applied"] and status["status"]==note["status"]=="SUPPORTED"
            and note["source"]=="land-rules:45" and note["index_case"]=="30.36"
            and not note["applied_private"],"CZ_ADDENDUM")
    v,_ = fleet_reading()
    carried = archive("CY",_CY)[3][1]
    require(carried["domain"]==naval.name and json.loads(carried["start"]["source"])==v,
            "CZ_NAVAL")
    r,b,dates,clock = commandos()
    require(archive("CS",_CS) and all(r[k]==x["values"][k] for k in x["values"].keys()&r.keys()),
            "CZ_CS")
    proof = digest([_A,_B,_CY,_CS,_LINKS,clock])
    require(y["values"]["stay"]==1 and y["values"]["severe"] and y["values"]["forced"]
            and y["values"]["sas_up"] and y["values"]["lay_fraction"] is None
            and y["values"]["home_instant"] and not y["values"]["sea_motor"]
            and not y["values"]["lay_truck"],"CZ_POLICY")
    return v,r,dates,proof,b|y["values"]


def _parent(source,k,distance,loss,seed):
    # A fresh exposure variant with the same dated ships, not a historical sortie.
    v = json.loads(canonical(source))
    v["sea"]["bay"]["distance"] = distance
    v["hits"] = [dict(stage=4,at="bay",ship=k,kind="air",damage=loss)] if loss else []
    h = engine.Engine(naval.name,naval.opening(v,expected=digest(v)),seed)

    def act(side,op,*args):
        h.submit(str(h.version),h.version,side,op,list(args))

    act("CW","BASE",[])
    for _ in range(3):
        act("AX","WAIT")
        act("CW","RECALL")
        act("CW","END_FLEET")
    act("AX","WAIT")
    return h.checkpoint()


def _exercise(config,parent,k,distance,loss,kind,effect,returning,stats):
    source,r,dates,proof,x = config
    power = source["roster"][k]["gun"]
    options = job(kind,rules=r,proof=proof,effect=effect,mp=distance,cpa=r["base"],
                  loss=1,trained=r["training_period"],forced=kind=="LAY" and returning)
    if kind=="SAS":
        options["mission"].update(dates=dates,air={"type":{"sample":10}})
    h = m.from_fleet(parent,options,expected=digest([parent,options]))

    def act(op,*args):
        h.submit(str(h.version),h.version,"CW",op,list(args))

    chunk = x["sea_block"]
    blocked = kind=="LAY" and distance%chunk
    before = digest([h.observe("CW"),h.observe("AX"),h.candidates("CW")])
    if blocked:
        require(h.candidates("CW")==[["CANCEL",[]]] and
                h.state["held"]=="UNRESOLVED_AU_LAY_SEA_ROUNDING","CZ_ROUND")
        act("CANCEL")
    else:
        act("EMBARK",k)
        if loss>=power:
            if effect=="COMMON":
                require(h.state["phase"]=="UNRESOLVED" and h.state["toe"] is None,"CZ_HELD")
            else:
                require(h.state["phase"]=="SUNK" and h.state["toe"]==0,"CZ_LOST")
        else:
            paid = ((distance+chunk-1)//chunk)*x["sea_cost"]+options["terrain"]
            require(h.state["spent"]==paid and h.state["supplied"]==list(
                    range(4,4+x["supply_duration"])),"CZ_CHARGE")
            reserve = options["reserve"]
            result = options["toe"]-options["loss"]
            if kind=="LAY":
                if returning:
                    act("RETURN")
                    act("REFIT",1)
                    result += 1
                    reserve -= x["replacement_cost"]
                else:
                    act("STAY")
            else:
                act("RAID" if returning else "PASS")
                if returning:
                    d = h.state["raid"]["die"]
                    faces = x["faces"]
                    tape = []
                    for i in range(256):
                        raw = sha256(f'land/v1/{h.checkpoint()["seed"]}/{i}'.encode()).digest()[0]
                        ok = raw+256%faces<256
                        tape.append(dict(index=i,raw=raw,faces=faces,accepted=ok))
                        if ok:
                            break
                    require(d==raw%faces+1 and tape==h.record()["events"][-1]["draws"],"CZ_RANDOM")
                    paid += x["raid_cost"]
                    amount = Fraction(10*x["sas"][d-1],100)
                    require((amount.denominator!=1)==(h.state["phase"]=="UNRESOLVED"),"CZ_LOSS")
                    if amount.denominator==1:
                        require(h.state["raid"]["air"]["type"]["sample"]==10-amount,"CZ_AIR")
            require((h.state["toe"],h.state["reserve"],h.state["spent"])==(result,reserve,paid),
                    "CZ_STOCK")
    cp = h.checkpoint()
    phase = h.state["phase"]
    if phase in ("UNRESOLVED","CANCELLED"):
        try:
            m.release(cp,expected=digest(cp))
        except ValueError as e:
            require(str(e)=="CZ_PENDING","CZ_DENIAL")
        else:
            raise ValueError("CZ_ESCAPED")
    else:
        output = m.release(cp,expected=digest(cp))
        hull = output["board"]["ships"][k]
        require(hull["at"]==("HOME" if phase=="HOME" else "bay")
                and hull["gun"]==max(0,power-loss) and hull["debt"]==source["rules"]["recovery"]
                and output["retreated"]==(phase=="HOME"),"CZ_HULL")
    require(engine.restore(cp,expected=digest(cp)).state==h.state and
            not h.candidates("AX") and not h.candidates("CW"),"CZ_FINAL")
    stats.update(windows=1,commands=h.version,draws=h.record()["cursor"])
    return before,phase,cp


def run():
    config = inputs()
    v,r,_,_,_ = config
    k = max((k for k,x in v["roster"].items() if x["due"]==1),key=lambda k:v["roster"][k]["gun"])
    stats,counts = Counter(),Counter()
    cases,views = [],{}
    distances = sorted({1,v["rules"]["range"],*(r["sea_block"]+i for i in (-1,0,1)),
                        v["rules"]["range"]-1})
    # Same seed for an exposure trio. Select one witness per possible first die.
    seeds = {}
    for n in range(256):
        byte = sha256(f"land/v1/{n}/0".encode()).digest()[0]
        if byte+256%r["faces"]<256:
            seeds.setdefault(1+byte%r["faces"],n)
    require(len(seeds)==r["faces"]==len(distances),"CZ_WITNESSES")
    for (face,d),loss in product(enumerate(distances,1),(0,1,v["roster"][k]["gun"])):
        parent = _parent(v,k,d,loss,seeds[face])
        for kind,edition,back in product(("LAY","SAS"),("COMMON","ADDENDUM"),(False,True)):
            view,phase,cp = _exercise(config,parent,k,d,loss,kind,edition,back,stats)
            if kind=="SAS" and back and loss<v["roster"][k]["gun"]:
                require(cp["record"]["events"][-1]["draws"][-1]["raw"]%r["faces"]+1==face,"CZ_FACE")
            group = d,kind,edition,back
            require(views.setdefault(group,view)==view,"CZ_VISIBLE")
            counts[phase] += 1
            cases.append([d,loss,kind,edition,back,cp])
    return dict(anchor=digest(cases),results=dict(counts),visibility=len(views),faces=len(seeds),
                strict_grants=0,**stats),cases
