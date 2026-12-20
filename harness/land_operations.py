"""BC. Replay linked samples and compare their choices with the sealed P2-A graph."""
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import LOCAL, _raw
from land_initial import inventory, sample
from land_mixed import _read, tables
from land_terrain import _tables
from land_victory import settings as objectives
from land_weather import settings as climate
from land import ac_bridge, battle_link, engine, initial, operations, orders, recommission, weather
from land.kernel import SIDES, canonical, digest, require
from tests_land.test_operations import prepare, send, settings


@lru_cache(maxsize=1)
def graph():
    root = LOCAL/"p2-a/review-001"
    nodes,edges = [list(map(json.loads,_raw(root/(k+"-001.jsonl"),pin).splitlines())) for k,pin in (
        ("nodes","09efc0b1e54adb27f658a4963d1a5db4c61bdd5e697c5bd4643dcdec375652fa"),
        ("edges","c3cd9d6c097c23bc1f5d7fcdbe0bb1cafd6845f27dbff633639d6bcd929f1463"))]
    phase = battle_link._legacy("p2-a/phase.py",
            "da696f02ec282db7a0e6422c5074f89d9f2b8cb044fbd5bb3d910d9ab394087e",
            custody=SimpleNamespace(check=require,digest=digest))
    audit = battle_link._legacy("p2-a/independent.py",
            "f90144912899c68fcd46a631c2ef60eaf1f0e0ba9c0e3e906cc2f856a81f6ed6")
    outline = sorted(n["id"] for n in nodes if n["kind"] == "PRINTED")
    return phase,phase.Graph(nodes,edges),audit,outline


def trace(choices,gt=1,*,whole=False):
    phase,model,audit,outline = graph()
    cursor,events = phase.Cursor(gt),[]
    for choice in choices:
        actors,options = model.options(cursor)
        require(choice in options,"BC_GRAPH_"+cursor.node+"_"+choice)
        edge = options[choice]
        events.append(dict(node=cursor.node,gt=cursor.gt,os=cursor.os,holder=cursor.holder,
                           first=cursor.first,active=cursor.active,cycle=cursor.cycle,choice=choice,
                           target=edge.target,actors=list(actors)))
        cursor = phase.replace(phase.EFFECTS[edge.effect](cursor),node=edge.target,
                               version=cursor.version+1)
    audit.check_windows(events)
    if whole:
        audit.check_trace(outline,events)
    return events


def spec_for(start,first=1,last=1):
    """Private compiled rules with artificial counter and depot capabilities."""
    spec = settings(start)
    rates = _tables()[0]
    spec["terrain"] = rates
    spec["ratings"] = {str(gt):orders.ratings(rates,gt,leader=False,german=False)
                       for gt in range(first,last+1)}
    combat = spec["combat"]
    combat["tables"] = tables()
    base = _read("p2-e/close-A","42e61eabb362464af9595d13fc9a3fa8370932a7a54038f25382fd256f88c897")
    combat["tables"]["close"]["overrun_start"] = len(base["columns"])
    combat["rates"] = _read("p2-d/cost-A","66a54674c1708610a478f6ffed5e29979d79b31cecca35eaaeedf2dd63607fed")
    c,_,regions = climate()
    local = spec["weather"]
    local.update(rules=c,calendar=regions["calendar"])
    for k,site in local["sites"].items():
        site["section"] = start["config"]["board"]["cells"][k]["sheet"]
    # Explicitly use the map's season candidate only in labeled DEV trials.
    local["dev_rows"] = {str(gt):weather._season(regions["calendar"],gt)
                          for gt in range(first,last+1)}
    spec["outcome"]["config"] = objectives()
    net = spec["outcome"]["config"]["network"]
    for key in start["config"]["board"]["cells"]:
        if key not in net["sites"]:
            net["sites"].append(key)
            net["truck"].append([key,"dump",1])
    return spec


def group(*, last=1, seed=0):
    joined,review,_ = inventory()
    start = sample(joined,review)
    h = engine.Engine(initial.name,start,seed)
    for side in SIDES:
        send(h,side,"PLACE","default")
    spec = spec_for(start,last=last)
    spec["transport"]["park"] = sorted(k for k,u in h.state["placed"].items() if u["trucks"])
    return dict(setup=start,seed=seed,receipt=h.record(),spec=spec)


def _run(c, seed, first, attack=False):
    open_os = operations.opening(**c)
    h = engine.Engine(operations.name,open_os,seed)
    choices = h.state["via"]
    steps = []
    def submit(who,action,*args):
        send(h,who,action,*args)
        state = h.state
        choices.extend(state["via"])
        steps.append([state["node"],len(choices)])
        if state["status"] == "BLOCKED":
            require(attack and action == "ASSAULT" and state["reason"] == "UNRESOLVED_BC_RETREAT"
                    and not any(state["losses"].values()) and not any(h.candidates(k) for k in SIDES),
                    "BC_HOLD_"+state["reason"])

    holder = h.state["turn"]["winner"]
    submit(holder,"FIRST",first)
    submit(holder,"DETERMINE")
    for side in (first,orders._other(first)):
        submit(side,"START")
        if attack and side == first:
            pair, = [args for op,args in h.candidates(side) if op=="ATTACK"]
            submit(side,"ATTACK",*pair)
            submit(side,"ASSAULT",*pair)
            if h.state["status"] == "BLOCKED":
                break
            submit(side,"LOCK")
        else:
            moves = [args for op,args in h.candidates(side) if op=="MARCH"]
            if side == "AX" and not attack:
                require(moves,"BC_MISSING_MOVE")
                submit(side,"MARCH",*moves[0])
            submit(side,"FINISH_MOVES")
        submit(side,"END")
        submit(side,"HANDOFF")
    require(h.state["status"] in ("OS_COMPLETE","BLOCKED"),"BC_END")
    events = trace(choices)
    require(all(events[n-1]["target"] == node for node,n in steps), "BC_CHECKPOINT")
    bundle = h.checkpoint()
    require(engine.restore(bundle,expected=digest(bundle)).state == h.state,"BC_REPLAY")
    return dict(bundle=bundle,steps=steps,trace=events,status=h.state["status"],reason=h.state["reason"])


def _returns():
    chart = _read("p2-c/wear-A","9859ccf1320457a45d92985a2d9f911962835121c544099208286c16d473bb6e")
    rows = ac_bridge.repairs(Path(__file__).resolve().parents[1])
    results = []
    for i,(key,row) in enumerate(sorted(rows.items())):
        start = recommission.opening(row=row,fuel=row["returned"],mount=2,allowance=13,
                chart=chart,nation="trial",model="trial",legs=[[row["at"],"next",4,16,"normal"]])
        h = engine.Engine(recommission.name,start,i)
        n = min(row["required"]-row["ready"],row["returned"])
        mobile = row["ready"]+n >= row["required"]
        side = row["side"]
        if n:
            send(h,side,"ASSIGN",n)
            send(h,side,"ISSUE")
        if mobile:
            send(h,side,"MOUNT")
        send(h,side,"END_ORG")
        if mobile:
            send(h,side,"MOVE","next")
            send(h,side,"CHECK")
        else:
            send(h,side,"HOLD")
        bundle = h.checkpoint()
        require(h.state["status"] == "CLOSED" and h.state["return"]["parent"] == row["parent"]
                and engine.restore(bundle,expected=digest(bundle)).state == h.state,
                "BC_DEPOT_REPLAY")
        results.append([key,mobile,bundle])
    return results


def run():
    c = group()
    check = deepcopy(c)
    check["spec"]["weather"].pop("dev_rows")
    try:
        operations.opening(**check)
    except ValueError as exc:
        require(str(exc) == "UNRESOLVED_AV_CONFLICT","BC_WEATHER")
    else:
        raise AssertionError("BC_MISSING_CONFLICT")
    cases = [_run(c,seed,side) for seed,side in enumerate(SIDES)]
    for seed in range(8):
        side = SIDES[seed%2]
        attack = prepare(ax="c",cw="d")
        attack["spec"]["combat"] = c["spec"]["combat"]
        attack["spec"]["terrain"]["zoc_stack"] = 1
        cases.append(_run(attack,seed,side,True))
    events = [e for r in cases for e in r["trace"]]
    blocked = sum(r["status"] == "BLOCKED" for r in cases)
    receipts = _returns()
    records = cases+receipts
    return dict(registered=sum(name[:2] <= "BC" for name in engine.packages()),linked=len(cases),sampled=len(SIDES),
                complete=len(cases)-blocked,blocked=blocked,
                receipts=len(receipts),remounted=sum(x[1] for x in receipts),
                orders=sum(len(r["bundle"]["record"]["events"]) for r in cases),
                transitions=len(events),nodes=len({e["node"] for e in events}),
                anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
