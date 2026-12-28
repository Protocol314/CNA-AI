"""Read-only verification of the supported traces, including exact interrupted prefixes."""
from dataclasses import asdict, replace
from fractions import Fraction
import runpy

from custody import ROOT, check, digest
import initiative
import ledger
import phase

OTHER = {"AX":"CW","CW":"AX"}
# Fixture-level expected boundary, independent of the command driver.
END = {
    "column":"VI","reaction":"VI","react-stop":"VI","exhaust":"VI","shift":"VI",
    "waiver":"VI","both":"VI","fraction":"VI",
    "contact":"COMBAT_HANDOFF","split":"COMBAT_HANDOFF","pledge":"COMBAT_HANDOFF",
    "support":"COMBAT_HANDOFF","thin":"COMBAT_HANDOFF","withdraw":"WITHDRAWAL_HANDOFF",
    "unknown":"UNRESOLVED_ELIGIBILITY","relocated":"UNRESOLVED_PRIOR_DECLARATION",
}


def initial(case,config):
    start = case["setup"]
    segment = dict(units=start["units"],pending=[],stopped=[],moved=[],current="",obligations=[],
                   surrendered=[],vacated=[],advance=[],rail_start=[],trains=[],railed=[])
    state = dict(cursor=asdict(phase.Cursor(start["gt"])),segment=segment,index=0,
                 stocks=case["stocks"],markers=[],waiting=[],wear_index=0,journey=None,stops=[],
                 checked=False,forced=[],departed=[],arrivals=[],duties=[],methods=[],orders=[],hold="")
    first = digest(state)
    tip = digest(["DEV-LAND-DUTY",config.graph.hash,digest(config.movement),digest(config.wear),
                  digest(config.endpoints),case,first])
    return first,tip


def verify_costs(e,case,rules,limits):
    """All sealed corridors are clear ground, with one optional road."""
    grid = {t["key"]:t for t in case["setup"]["tiles"]}
    links = {(l["a"],l["b"]):l["way"] for l in case["setup"]["links"]}
    before,after = e["before_units"],e["after_units"]
    for k,old in before.items():
        if k not in after:
            check(e["action"]=="CHECK" and any(x["unit"]==k and x["amount"] for x in
                  e["waiting"]+e["additions"]), "REMOVAL")
            continue
        spent,cohesion = Fraction(old["spent"]),old["cohesion"]
        own = Fraction(old["voluntary"])
        check(all(after[k][f]==old[f] and type(after[k][f]) is type(old[f])
                  for f in ("side","motor","training","cpa")), "COUNTER_FIELDS")
        at = old["at"]
        steps = [r for r in e["costs"] if r["unit"]==k]
        for step in steps:
            dest = step["to"]
            a,b = grid[at],grid[dest]
            dx,dy = a["q"]-b["q"],a["r"]-b["r"]
            check(max(abs(dx),abs(dy),abs(dx+dy))==1 and a["land"]==b["land"]=="clear"
                  and step["origin"]==at and not b["mine"] and not b["rain"],"EDGE")
            if step["way"]:
                check(step["way"]==links.get((at,dest))=="road","ROAD")
                price = rules["road"]
            else:
                price = rules["terrain"]["clear"]
            motor = old["motor"]
            cost = Fraction(price[int(motor)])
            check(Fraction(step["cp"])==cost and Fraction(step["bp"])==
                  (Fraction(price[2]) if motor else 0),"TARIFF")
            remaining = max(0,old["cpa"]-spent)
            spent += cost
            if e["action"]=="MOVE":
                own += cost
            cohesion -= max(0,cost-remaining)
            at = dest
        if e["action"]=="WITHDRAW" and steps:
            check(len(steps)==limits["retreat"] and e["args"]["path"]==[x["to"] for x in steps],
                  "RETREAT_COST")
            cohesion -= limits["dp"]
        if e["closed"]:
            if not spent and cohesion<0 and not old["training"]:
                cohesion = min(0,cohesion+rules["idle_gain"])
            spent = 0
            own = 0
        check(str(spent)==after[k]["spent"] and after[k]["cohesion"]==cohesion and
              after[k]["at"]==at and after[k]["voluntary"]==str(own),"ACCOUNTS")


def verify_duties(e,case,config):
    """Manual eligibility facts and recomputation for the tiny all-clear fixture set."""
    name = case["setup"]["name"]
    ack = e["node"]=="III.G.2" and e["action"]=="ACK"
    handoff = e["action"] in ("DECLARE","WITHDRAW")
    if not (ack or handoff):
        check(not e["duties"] and not e["orders"] and not e["methods"],"STALE_DUTY")
        return
    if name=="relocated":
        check(e["departed"]==["b"] and e["forced"]==[["a","b","h2"]] and
              not e["orders"] and not e["duties"] and not e["methods"] and
              e["hold"]==END[name],"RELOCATION")
        return
    live = e["before_units"]
    initial = {u["key"]:u for u in case["setup"]["units"]}
    ready = {u["key"]:u["ready"] for u in e["stock"]}
    side = e["active"]
    rules = config.movement
    grid = {t["key"]:(t["q"],t["r"]) for t in case["setup"]["tiles"]}

    def adjacent(x,y):
        a,b = grid[x]
        c,d = grid[y]
        return max(abs(a-c),abs(b-d),abs(a+b-c-d))==1

    # Only this set of fixtures is audited here. One potential target hex per side.
    expected = []
    methods = []
    orders = []
    targets = set()
    for at in sorted({v["at"] for v in live.values() if v["side"]!=side}):
        enemy = sorted(k for k,u in live.items() if u["at"]==at)
        affected = sorted(k for k,v in live.items() if v["side"]==side and adjacent(v["at"],at))
        strength = sum(ready.get(k,initial[k]["defense"]) for k in enemy)
        projects = (sum(initial[k]["stack"] for k in enemy)>rules["zoc_stack"]
                    and strength>=rules["zoc_strength"])
        forced = name=="pledge"
        if not affected or not (projects or forced):
            continue
        who = [k for k in affected if k not in case["guns"]]
        exempt = sorted(set(affected)-set(who))
        block = ["UNRESOLVED_ELIGIBILITY"] if name=="unknown" else []
        expected.append(dict(side=side,target=at,projectors=enemy if projects else [],
                             affected=affected,required=who,waived=exempt,
                             forced=[["a","b"]] if forced else [],blocked=block))
        if who:
            targets.update(enemy)
            if not block:
                allowed = ["WITHDRAW"] if name=="withdraw" else ["ASSAULT"]
                if name=="support":
                    allowed.append("HOLD_OFF")
                methods.append([at,allowed])
            if handoff:
                kind = {"withdraw":"WITHDRAW","support":"HOLD_OFF"}.get(name,"ASSAULT")
                if kind!="WITHDRAW":
                    check(e["args"]=={"orders":[[at,kind]]},"DECLARATION")
                orders.append(dict(side=side,target=at,kind=kind,units=["g"] if kind=="HOLD_OFF" else who))
        else:
            orders.append(dict(side=side,target=at,kind="WAIVED",units=exempt))
    check(e["duties"]==expected and e["methods"]==methods and e["orders"]==orders,"DUTY")
    check(e["obligations"]==([] if e["action"]=="WITHDRAW" else sorted(targets)),"TARGETS")


def verify(case,events,config,second,printed):
    setup = case["setup"]
    name = setup["name"]
    check(events and name in END,"SAMPLE")
    last = events[-1]
    check((last["hold"] or last["node"])==END[name],"BOUNDARY")
    expected = {"COMBAT_HANDOFF":("III.G.3","DECLARE","III.G.3"),
                "WITHDRAWAL_HANDOFF":("III.G.3","WITHDRAW","III.G.3"),
                "VI":("VI","NEXT","I")}.get(END[name],("III.G.2","ACK","III.G.3"))
    check((last["node"],last["action"],last["target"])==expected and
          last["hold"]==("" if END[name]=="VI" else END[name]),"FINAL_WINDOW")
    check(ledger.verify(case,events,second,config.movement)==last["wear_index"],"WEAR")
    prev,tip = initial(case,config)
    cursor = phase.Cursor(setup["gt"])
    opening = {u["key"]:dict(at=u["at"],side=u["side"],motor=u["motor"],voluntary=u["voluntary"],
                             breakdown=u["breakdown"],**u["account"]) for u in setup["units"]}
    projected = []
    rng = 0
    commands = set()
    forced, departed = [], []
    for i,e in enumerate(events):
        check(e["sample"]==name and e["version"]==i and e["command_id"] not in commands and
              e["previous"]==tip and e["before"]==prev and e["before_units"]==opening,"CHAIN")
        commands.add(e["command_id"])
        for k in ("node","version","gt","os","cycle","first","holder","active"):
            check(e[k]==getattr(cursor,k),"CURSOR")
        actor,choice,action,node = (e[k] for k in ("actor","choice","action","node"))
        check(bool(e["rng"])==(node=="I"),"STREAM")
        if node=="I":
            preset = config.movement["initiative_default"] if cursor.gt<=config.movement["through"] else ""
            initiative.check_roll(e["rng"],setup["seed"],rng,cursor.gt,config.movement,
                                  leader=False,german=False,preset=preset)
            rng = e["rng"]["end"]
            check(actor=="ENGINE" and action=="ROLL" and
                  choice==("PRESET_" if preset else "")+e["rng"]["winner"],"INIT")
        if choice:
            _,options = config.graph.options(cursor)
            check(choice in options,"BRANCH")
            edge = options[choice]
            check(e["target"]==edge.target and (choice==action or node=="I" or
                  (action=="MOVE" and choice=="CONTACT")),"PHASE")
            cursor = replace(phase.EFFECTS[edge.effect](cursor),node=edge.target,version=i+1)
            actors = ["AX","CW"] if actor=="JOINT" else [actor]
            projected.append(dict(e,actors=["FIXTURE"] if node=="I" else actors))
        else:
            checks = {"MOVE":("III.G.1",cursor.active),"CHECK":("III.G.2","ENGINE"),
                      "DECLARE":("III.G.3",cursor.active),"WITHDRAW":("III.G.3",cursor.active),
                      "PLACE":("III.G.2",actor)}
            check(checks.get(action)==(node,actor) and e["target"]==node,"SUBSTEP")
            cursor = replace(cursor,version=i+1)
        check(e["pending"]==(["b"] if e["target"]=="REACT" else []),"REACT")
        if action=="MOVE":
            announced = name in ("pledge","relocated")
            check(e["args"].get("assault","")==("b" if announced else ""),"PLEDGE")
            if announced:
                forced.append(["a","b","h2"])
        if action=="REACT" and forced:
            departed.append("b")
        check(e["forced"]==forced and e["departed"]==departed,"PLEDGE_HISTORY")
        verify_costs(e,case,config.movement,config.endpoints)
        verify_duties(e,case,config)
        prev,opening = e["after"],e["after_units"]
        tip = digest({k:v for k,v in e.items() if k!="hash"})
        check(tip==e["hash"],"HASH")
    independent = runpy.run_path(str(ROOT/"p2-a/independent.py"))
    independent["check_windows"](projected)
    if not last["hold"]:
        independent["check_trace"](printed,projected)
    else:
        check(last["target"]=="III.G.3" and projected[-1]["node"]=="III.G.2","PREFIX")
    return tip
