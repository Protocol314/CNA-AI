"""BT. Verify the original cohort, then branch the stopped prefix three ways."""
from fractions import Fraction
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_operations import trace
from land_siting import archive
from land import engine, fallback, operations, replay_duel
from land.kernel import digest, require


_BC = "a3ccc5aa5ae92490d7dfbde0cd607b89b4f2b276bcb93c95508d8d1d11aed72e"


def _side(s,uid):
    return s["positions"][uid]["side"]


def _verify(before,after,event,path):
    """Arithmetic for the old one-step synthetic corridor, independent of BT."""
    a,d = before["pending"]
    dice = [1+x["raw"]%x["faces"] for x in event["draws"] if x["accepted"]]
    r = replay_duel.resolve(before,a,d,dice,steps=len(path))
    require(not r["reason"] and r["report"] == after["battle"] and
            r["report"]["result"]["retreat"] == 1 and r["losses"] == after["losses"],
            "BT_FIGURES")
    old = before["turn"]["units"]
    t = after["turn"]
    origin = before["positions"][d]["at"]
    rules = before["config"]["spec"]["terrain"]
    cells = before["config"]["setup"]["config"]["board"]["cells"]
    require(len(cells) == 8 and all(c["r"] == 0 and c["land"] == "clear" for c in cells.values())
            and len(before["positions"]) == 2 and path in ([],["e"])
            and after["positions"][d]["at"] == (path or [origin])[-1]
            and cells[origin]["q"]-cells[before["positions"][a]["at"]]["q"] == 1
            and cells["e"]["q"] == cells[origin]["q"]+1 < cells["h"]["q"],"BT_GEOMETRY")
    for k in (a,d):
        charge = r["charges"][k]
        if k == d:
            charge += len(path)*Fraction(rules["terrain"]["clear"][0])
        spent = Fraction(old[k]["spent"])+charge
        require(spent <= old[k]["cpa"],"BT_VOLUME")
        level = old[k]["cohesion"]-r["report"]["penalty"][k]
        if k == a and path:
            level = min(level+rules["vacate_gain"],rules["bonus_limit"])
        require(t["units"][k] == old[k] | dict(spent=str(spent),cohesion=level) and
                before["stats"][k]["toe"]-after["stats"][k]["toe"] == r["losses"][k]
                and after["stats"][k]["ready"][2]+1 == before["stats"][k]["ready"][2],
                "BT_CHARGES")
    require(after["vacated"] == ([origin] if path else []) and not after["engaged"],"BT_RECOVERY")
    return r


def _case(case,mode):
    cp = case["bundle"]
    baseline = engine.restore(cp,expected=digest(cp))
    old = baseline.state
    require(cp["domain"] == operations.name and old["reason"] == case["reason"],"BT_COHORT")
    sinks = {"AX":["a"],"CW":["h"]} if mode in ("full","refuse") else {}
    start = fallback.opening(config=cp["start"]["config"],sinks=sinks)
    h = engine.Engine(fallback.name,start,cp["seed"])
    choices = h.state["via"]
    checkpoints = []

    def submit(key,side,op,args):
        h.submit(key,h.version,side,op,args)
        new = h.state
        choices.extend(new["via"])
        checkpoints.append([new["node"],len(choices)])

    for event in cp["record"]["events"]:
        before = h.state
        submit(event["id"],event["actor"],event["action"],event["args"])
        require(event["draws"] == h.record()["events"][-1]["draws"],"BT_PREFIX_RNG")
    require(h.record()["cursor"] == cp["record"]["cursor"],"BT_SEED")
    check = None
    if mode == "baseline":
        require(all(h.state[k] == v for k,v in old.items()) and old["status"] == "OS_COMPLETE",
                "BT_COMPATIBILITY")
    else:
        require(old["reason"] == "UNRESOLVED_BC_RETREAT" and event["action"] == "ASSAULT",
                "BT_RECORDED_HOLD")
        if not sinks:
            require(h.state["reason"] == "UNRESOLVED_BT_SUPPLY" and
                    not any(h.state["losses"].values()),"BT_CONTROL")
        else:
            a,d = before["pending"]
            active,other = _side(before,a),_side(before,d)
            path = ["e"] if mode == "full" else []
            submit("route",other,"FALL_BACK",[path])
            check = _verify(before,h.state,event,path)
            for i,op in enumerate(("LOCK","END","HANDOFF","START","FINISH_MOVES","END","HANDOFF")):
                submit("post"+str(i),active if i < 3 else other,op,[])
            require(h.state["status"] == "OS_COMPLETE" and h.record()["cursor"] == cp["record"]["cursor"]
                    and all(u["spent"] == "0" for u in h.state["turn"]["units"].values()),"BT_COMPLETE")
    transitions = trace(choices)
    require(all(transitions[n-1]["target"] == node for node,n in checkpoints),"BT_PHASES")
    trial = h.checkpoint()
    require(h.state == engine.restore(trial,expected=digest(trial)).state,"BT_REPLAY")
    return dict(previous=digest(cp),mode=mode,bundle=trial,trace=transitions,
                steps=checkpoints,status=h.state["status"],reason=h.state["reason"],check=check)


def run():
    cases = archive("BC",_BC)[:10]
    records = []
    for case in cases:
        for mode in (("control","full","refuse") if case["reason"] else ("baseline",)):
            records.append(_case(case,mode))
    require(sum(r["mode"] == "baseline" for r in records) == 9 and len(records) == 12,"BT_COUNT")
    return dict(prior=len(cases),unchanged=9,branches=3,
                complete=sum(r["status"] == "OS_COMPLETE" for r in records),
                blocked=sum(r["status"] == "BLOCKED" for r in records),
                independently_priced=sum(r["check"] is not None for r in records),
                commands=sum(len(r["bundle"]["record"]["events"]) for r in records),
                strict_grants=0,anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
