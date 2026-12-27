"""DD. Compare starting locations and independent training outcomes."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import LOCAL,_raw,index
from land_commando import inputs as special_rules
from land_garrison import chart_sources
from land_mixed import _read
from land_siting import archive
from land_terrain import _tables
from land_training import _read as prior
from land import academy as m,engine,refit
from land.kernel import canonical,digest,require
from tests_land.test_academy import act,commando,scene,start,stock,unit

_A = "eb6b5dcdabe77da13fd1d6a401ecc14c79d638a6e59c5d9076b901ce651abaca"
_B = "bd9c504551194500793fb9308198468058e230b50116c25f091cc43f24a7fefa"
_LINKS = "19e3e4fc529a4427380864a4a2106e11f4c7c07cfe370e4d773e8d3776d89bb9"
_BK = "5ecf86902a8781933ab09b899d50df949041642eca005cf0149da410e89be714"
_AP = ("7f459fbc82591e292f827f605934b3a4267035c8a00ffbf0b1335dadef9c0395",
       "f29e0c924f0bdbcae94cbd7a66a2a10dd870b13843c1acd6af94c6b4fe5be241")
_C = "b861c48dda8ab0827068be6014f7ba8d51eb8b891fd33cf02dd3c90e6818b78d"
_D = "dc016ff42cd6100d6c61b048f21e9cc86c81a91d9439dbb8c487e0baaf38cd2f"


def _read_pair(keys,pins):
    a,b = [_read("p2-dd/"+k,p) for k,p in zip(keys,pins,strict=True)]
    if keys==("staff-a","staff-b"):
        # Neither reader found a general strength grant in the setup
        # instructions. Keep both raw readings. Only explicit OA marks count.
        require(a["values"].pop("full") is None and b["values"].pop("full") is False,"DD_SCOPE")
    require((a["reader"],b["reader"])==keys and canonical(a["values"])==canonical(b["values"]),
            "DD_READINGS")
    return a["values"],b["values"]


def _register():
    link, = (r for r in map(json.loads,_raw(
        LOCAL/"p2-a/review-001/links-001.jsonl",_LINKS).splitlines()) if r["id"]=="SEP-038-1")
    k = link["id"]
    ref = index("register",13)[k]
    require(link["index_case"]=="17.3" and link["source"]=="errata-1979-09:2"
            and link["base"]=="land-rules:27" and link["status"]==ref["status"]=="SUPPORTED"
            and not link["applied_private"] and not ref["applied"] and ref["strict"]=="UNRESOLVED"
            and index("dispositions",13)[k]["population"]=="UNAPPROVED","DD_CORRECTION")


def inputs():
    _register()
    x,y = _read_pair(("first","second"),(_A,_B))
    t,z = _read_pair(("staff-a","staff-b"),(_C,_D))
    a,b = [prior(k,p) for k,p in zip("ab",_AP,strict=True)]
    grid = _tables()[0]
    r,_,_,cs = special_rules()
    require(canonical(a)==canonical(b) and a["instructor_ratio"]==x["teacher"]
            and a["morale_period"]==x["morale_period"] and grid["collapse"]==x["collapse"]
            and a["periods"]|{"commando":r["training_period"]}==x["periods"]
            and x["unlimited"] and x["exempt"] and x["arrival"] and x["commando_owner"]
            and not x["axis_morale"] and t["exchange"]==[r["replacement_cost"]]*2,"DD_EARLIER")
    require(t["attached"] and x["start"][1:]==x["hex"] and len(x["cw"])==6
            and t["site"]==x["cw"][0] and "MAJOR" in x["axis"]
            and t["arrival"]==t["deployed"] and t["row_flags"]==t["normal"]*(len(x["codes"])+1)
            and set(x["stats"])==set(x["codes"]) and t["stats"][2]>0,"DD_FORMATION")
    rates = a|{k:grid[k] for k in ("collapse","idle_gain","vacate_gain","static_cpa","bonus_limit",
                                     "company_max","route_stack")}
    rates.update(training_period=r["training_period"],replacement_cost=r["replacement_cost"],
                 battalion=x["battalion"],unabsorbed=x["unabsorbed"],hq_strength=1)
    proof = digest([chart_sources(),_A,_B,_C,_D,_LINKS,_BK,list(_AP),cs,grid])
    return rates,proof,grid,y,z


def _roster(x,t):
    groups = archive("BK",_BK)
    labels = json.loads(groups[0]["checkpoint"]["start"]["source"])["names"]
    require(len(groups)==2 and labels[x["cw"][1]]==[x["start"]],"DD_LOCATION")
    people,faces,oa = map(index,("subjects","faces","oa"))
    printed = {r["locator"][3]:r for r in oa.values() if r["locator"][:3]==["charts-cw",13,2]
               and r["printed"]==t["deployed"] and r["role"]=="PRIMARY"}
    teacher, = (r for r in oa.values() if r["locator"]==["charts-cw",11,2,4])
    require(sorted(printed)==x["deployed"] and len(printed)==len(x["codes"])==10,"DD_OPENING")
    students = [printed[i]["subject"] for i in x["deployed"]]
    tutor = teacher["subject"]
    group, = {g["proposed"][k]["row"] for g in groups for k in students}
    c = index("contexts")[group]
    event, = c["events"]
    owner = index("events")[event]
    require(c["locator"]==["air-logistics-rules",31,3,12] and owner["row"]==group
            and c["location"]==[t["site"],x["start"]] and owner["kind"]=="initial"
            and owner["at"]==c["at"]==[1,1] and not owner["applied"]
            and all(d["table"]==owner["subject"] for d in printed.values())
            and not set(students).intersection(owner["row_exclusions"])
            and sorted(people[k]["locator"][3] for k in owner["row_exclusions"])==[10,15,16],
            "DD_TABLE_EVENT")
    proof = []
    for key in [*students,tutor]:
        who = people[key]
        f = faces[who["entry"]["face"]]
        doc = oa[who["entry"]["oa"]]
        expected = "CORROBORATED" if key==tutor else "OA_DEPLOYED"
        require(who["entry"]["basis"]==expected and who["entry"]["at"]==doc["at"]==[1,1]
                and (who["entry"]["start"] is None)==(key!=tutor)
                and f["primary"] and f["status"]=="AGREE" and f["subject"]==f["a"]==f["b"]==key
                and doc["printed"]==t["deployed"] and doc["subject"]==key and doc["side"]=="CW"
                and not doc["uncertain"] and doc["role"]=="PRIMARY"
                and all(g["proposed"][key]["physical"]==f["id"] for g in groups),"DD_COUNTER")
        proof.append([who,f,doc])
    require(len(set(students+[tutor]))==len({f["id"] for _,f,_ in proof})==11,"DD_UNIQUE")
    rooms = []
    for g in groups:
        cards = g["proposed"]
        require({k for k,c in cards.items() if c["training"]}==set(students),"DD_COHORT")
        room, = {cards[k]["main"] for k in students}
        other = cards[tutor]["main"]
        require(room in labels[t["site"]]+[x["start"]] and other in labels[t["site"]],"DD_PICK")
        rooms.append((room,other))
    return labels,rooms,students,tutor,digest([c,owner,proof])


def _check(h):
    cp = h.checkpoint()
    require(not cp["record"]["cursor"],"DD_DRAWS")
    if h.state["phase"]=="DONE":
        q = m.release(cp,expected=digest(cp))
        require(not q["strict"] and not q["ranked"],"DD_PROFILE")
    else:
        require(h.state["phase"]=="UNRESOLVED"
                and engine.restore(cp,expected=digest(cp)).state==h.state,"DD_BLOCK")
        q = {}
    return cp,q


def _opening(rates,proof,grid,x,t):
    labels,rooms,group,teacher,seal = _roster(x,t)
    first,last = x["initial"]
    span = (last-first)*x["morale_period"]
    head = group[0]
    sizes = [x["stats"][c][1] for c in x["codes"]]
    require(len(sizes)==len(group) and sizes[0] is None and all(n>0 for n in sizes[1:]),"DD_HEAD")
    # A single enrollment. The aggregate count is a presence witness,
    # never an HQ combat strength or a pool of interchangeable losses.
    amount = sum(sizes[1:])
    schools = {"CW":labels[x["cw"][0]]+labels[x["cw"][1]]+labels[x["cw"][2]],
               "AX":labels[x["axis"][0]]}
    rates = rates|dict(schools=schools,home=labels[x["cw"][2]])
    base = digest([proof,seal,group,x["codes"],sizes,t["code"]])
    outcomes,records,marked = Counter(),[],[]
    cp,max_steps,*_ = t["stats"]
    for room,other in rooms:
        # The city limit is known. The isolated second location uses a
        # host reservation equal to the formation's cost, not a map claim.
        student = unit(level="division",at=room,steps=amount,maximum=amount,base=first,ceiling=last,
                       stack=x["stack"][0],cohesion=0,cpa=min(x["stats"][c][0] for c in x["codes"]))
        capacity = grid["terrain"]["city"][3]
        for strength,bg in product(range(1,max_steps+1),range(capacity+1)):
            instructor = unit(at=other,steps=strength,maximum=max_steps,cpa=cp,cohesion=0,
                              base=t["morale"],ceiling=t["morale"])
            same = room==other
            enough = strength*x["teacher"][1]>=max_steps*x["teacher"][0]
            fits = bg+x["stack"][0]<=capacity
            schools_at = {other:[capacity,bg,True]}
            if not same:
                schools_at[room]=[x["stack"][0],0,False]
            length = span if strength==max_steps and bg==0 else 1
            v = scene(length,first=[1,1],rules=rates,proof=base,plans={"course":{head:teacher}},
                      pools={},units={head:student,teacher:instructor},sites=schools_at)
            h = start(v)
            eligible = same and enough and fits
            wait = bg+1+(x["stack"][0] if same else 0)<=capacity
            for i in range(length):
                menu = h.candidates("CW")
                require((["STUDY",["course"]] in menu)==eligible and (["WAIT",[]] in menu)==wait,
                        "DD_STRENGTH")
                if eligible or wait:
                    act(h,"course" if eligible else None)
                    gain,rem = divmod((i+1)*int(eligible),x["morale_period"])
                    a = h.state["units"][head]
                    require((a["base"],a["progress"])==(first+gain,rem),"DD_GRADE")
                else:
                    h.submit("halt",0,"CW","STOP",[])
            status = "TRAIN" if eligible else "IDLE" if wait else "BLOCKED"
            outcomes[status]+=1
            check,packet = _check(h)
            if length>1:
                require(packet["units"][head]["base"]==(last if same else first),"DD_LOCATION_TEST")
                marked.append(sum(len(q["log"]) for q in packet["reports"]))
            records.append(check)
    return records,dict(identified=len(group)+1,windows=len(rooms),elapsed=span,
                        attended=marked,thresholds=dict(outcomes))


def _replacement(rates,proof,grid,x):
    reports,sums = [],Counter()
    rates = rates|dict(schools={"CW":["a"],"AX":["z"]},home=["a"])
    for side,kind,lag in product(("AX","CW"),sorted(rates["periods"]),(0,1,2)):
        length = x["periods"][kind]
        place = rates["schools"][side][0]
        trainer = unit(side=side,at=place,kind="tank" if kind=="tank" else "infantry")
        recipient = unit(side=side,kind=kind,at=place)
        pool = stock(side=side,kind=kind,at=place,count=x["battalion"])
        v = scene(length+lag,rules=rates,proof=proof,side=side,first=[2,1],
                  arrivals={"p":[2,1+lag]},plans={"rp":{"p":"t"}},units={"t":trainer,"s":recipient},
                  pools={"p":pool},sites={place:[grid["terrain"]["city"][3],0,True]})
        h = start(v)
        for i in range(length+lag):
            act(h,"rp" if i>=lag else None,side)
            row = h.state["pools"]["p"]
            require(row["progress"]==max(0,i+1-lag)
                    and row["trained"]==(i==length+lag-1),"DD_CREDIT")
        checkpoint,out = _check(h)
        final = engine.Engine(refit.name,out["refit"],1)
        final.submit("next",0,side,"REFIT",["p",rates["block"]])
        end = final.checkpoint()
        q = engine.restore(end,expected=digest(end)).state
        require(q["points"]["p"]["count"]==x["battalion"]-rates["block"]
                and q["units"]["s"]["steps"]==recipient["steps"]+rates["block"]
                and q["units"]["s"]["spent"]==str(rates["cost"]),"DD_NEXT")
        reports.extend([checkpoint,end])
        sums["ordinary"]+=1
    for role in ("SAS","LAY"):
        v = commando(role,rates["training_period"])
        v.update(rules=rates,proof=proof)
        v["pools"]["p"]["count"]=2*x["battalion"]
        h = start(v)
        for i in range(x["periods"]["commando"]):
            require(["STUDY",["other"]] not in h.candidates("CW"),"DD_OTHER")
            act(h,"owner")
            require(h.state["pools"]["p"]["trained"]==(i+1==x["periods"]["commando"]),"DD_DELAY")
        checkpoint,out = _check(h)
        due = rates["replacement_cost"]
        require(out["special"]["s"]["count"]==2*x["battalion"]//due
                and out["refit"] is None,"DD_RECIPIENT")
        reports.append(checkpoint)
        sums["assigned"]+=1
    return reports,dict(sums)


def _differences(rates,proof,x):
    records,reasons = [],Counter()
    rates = rates|dict(schools={"CW":["a"],"AX":["z"]},home=["a"])
    options = {"activity":["IDLE","PRESENT"],"open":["TEACH","OPEN"],
               "infantry":["TYPE","ANY"],"interrupt":["RESET","KEEP"]}
    for key,alternatives in options.items():
        for choice in ["COMMON",*alternatives]:
            v = scene(1,rules=rates,proof=proof,sites={"a":[6,0,True]})
            v["policy"][key]=choice
            v["pools"]["p"]["count"]=x["battalion"]
            plan = "rp"
            if key=="activity":
                v["costs"]=[{"t":"1/2"}]
            elif key=="open":
                v["units"]["s"]["kind"]="gun"
                v["pools"]["p"]["kind"]="gun"
                v["plans"]["rp"]["p"]=""
            elif key=="infantry":
                plan = "one"
                v["units"]["t"]["kind"]="tank"
            else:
                v["pools"]["p"]["progress"]=1
                v["costs"]=[{"p":"1/2"}]
            h = start(v)
            ok = ["STUDY",[plan]] in h.candidates("CW")
            require(ok==(choice not in ("TEACH","TYPE")),"DD_ALTERNATE")
            act(h,plan if ok else None)
            cp,out = _check(h)
            if choice=="COMMON":
                require(h.state["reason"]=="UNRESOLVED_DD_"+key.upper(),"DD_HOLD")
                reasons[key]+=1
            else:
                value = out["units"]["s"] if key=="infantry" else out["pools"]["p"]
                require(value["progress"]==int(choice==alternatives[1]),"DD_DIVERGENCE")
            records.append(cp)
    return records,dict(reasons)


def _pauses(rates,proof,x):
    rates = rates|dict(schools={"CW":["a"],"AX":["z"]},home=["a"])
    records,sums = [],Counter()
    for kind in ("infantry","tank","recon","commando"):
        length = x["periods"][kind]
        for registered,policy,index in product((True,False),("COMMON","KEEP","RESET"),(1,length-1)):
            if kind=="commando":
                v = commando("LAY",index+2)
                plan = "owner"
            else:
                v = scene(index+2)
                v["units"]["s"]["kind"]=kind
                v["units"]["t"]["kind"]="tank" if kind=="tank" else "infantry"
                v["pools"]["p"]["kind"]=kind
                plan = "rp"
            v["pools"]["p"]["count"]=x["battalion"]
            v.update(rules=rates,proof=proof,sites={"a":[6,0,True]})
            v["policy"]["interrupt"]=policy
            v["costs"][index]={"p":"1/2"}
            h = start(v)
            for _ in range(index):
                act(h,plan)
            act(h,plan if registered else None)
            if policy!="COMMON":
                act(h,plan)
            cp,q = _check(h)
            if policy=="COMMON":
                require(h.state["reason"]=="UNRESOLVED_DD_INTERRUPT"
                        and len(h.state["reports"])==index,"DD_PAUSE")
                sums["held"]+=1
            else:
                credit = (index if policy=="KEEP" else 0)+1
                require(q["pools"]["p"]["progress"]==credit
                        and q["pools"]["p"]["trained"]==(credit==length),"DD_CARRY")
                sums["completed" if credit==length else "incomplete"]+=1
            records.append(cp)
    return records,dict(sums)


def run():
    r,proof,grid,x,t = inputs()
    one,checks = _opening(r,proof,grid,x,t)
    two,cohorts = _replacement(r,proof,grid,x)
    three,reasons = _differences(r,proof,x)
    four,pauses = _pauses(r,proof,x)
    records = one+two+three+four
    return dict(opening=checks,cohorts=cohorts,variants=len(three),holds=reasons,pauses=pauses,
                commands=sum(len(c["record"]["events"]) for c in records),
                strict_grants=0,anchor=digest(records)),records
