"""Read-only event verification without importing the movement engine."""
import runpy
from pathlib import Path

from custody import check, digest
from independent import check_accounts
from initiative import check_roll

ROOT = Path(__file__).resolve().parents[1]
CLOSE = {1:("OS2","IV"),2:("OS3","V"),3:("END_OS","VI")}


def costs(event):
    args,action,rows = event["args"],event["action"],event["costs"]
    if action=="MOVE":
        expected = [(args["unit"],args["to"],args.get("way",""))]
    elif action=="REACT":
        expected = [(args["unit"],pos,way) for pos,way in args["path"]]
    else:
        expected = []
    check(expected==[(r["unit"],r["to"],r["way"]) for r in rows],"COMMAND_CHARGES")
    if action in ("MOVE","REACT"):
        check(event["node"]==("III.G.1" if action=="MOVE" else "REACT"),"MOVE_WINDOW")
        check(event["actor"]==event["active"] if action=="MOVE" else
              event["actor"]!=event["active"],"MOVE_ACTOR")
    if action=="RAIL":
        check(event["node"]=="III.J" and event["actor"]==event["active"]=="CW","RAIL_WINDOW")
    if not event["choice"]:
        check(action in ("MOVE","REACT","RAIL") and event["target"]==event["node"],"SUBSTEP")
    if event["choice"]=="CONTACT":
        check(action=="MOVE" and event["pending"],"CONTACT")
    check(bool(event["pending"])==(event["target"]=="REACT"),"PENDING")


def verify(setup,events,rules,graph_hash,printed):
    """Verify a complete single-GT pack against the printed order and journal."""
    check(type(events) is list and events,"EMPTY")
    outline = runpy.run_path(str(ROOT/"p2-a/independent.py"))
    projected = []
    initial = dict(gt=setup["gt"],node="I",version=0,os=0,holder="",first="",active="",
                   cycle=0,organized=0,engaged=[])
    segment = dict(units=setup["units"],pending=[],stopped=[],moved=[],current="",obligations=[],
                   surrendered=[],vacated=[],advance=[],rail_start=[],trains=[],railed=[])
    prev = digest(dict(cursor=initial,segment=segment,index=0))
    opening = {u["key"]:dict(at=u["at"],side=u["side"],motor=u["motor"],voluntary=u["voluntary"],
                             breakdown=u["breakdown"],**u["account"]) for u in setup["units"]}
    check(digest(opening)==digest(events[0]["before_units"]),"OPENING_LEDGER")
    tip = digest(["DEV-LAND-MOVE",graph_hash,digest(rules),setup,prev])
    ids = set()
    index = 0
    closed = []
    for i,e in enumerate(events):
        check(e["sample"]==setup["name"] and e["gt"]==setup["gt"] and
              e["version"]==i and e["command_id"] not in ids,"COMMAND")
        ids.add(e["command_id"])
        check(e["previous"]==tip and e["before"]==prev,"CHAIN")
        tip = digest({k:v for k,v in e.items() if k!="hash"})
        check(tip==e["hash"],"TAMPER")
        prev = e["after"]
        node = e["node"]
        final = node=="HANDOFF" and e["choice"]!="SWAP"
        check(e["closed"] is final,"STAGE_CLOSED")
        if final:
            check((e["choice"],e["target"])==CLOSE.get(e["os"]),"STAGE_BOUNDARY")
            closed.append(e["os"])
        check(bool(e["rng"])==(node=="I"),"DRAW_WINDOW")
        if node=="I":
            flags = dict(leader=bool(setup["leader_hex"]),
                         german=any(u["german"] and u["combat"] and u["side"]=="AX" for u in setup["units"]),
                         preset=rules["initiative_default"] if setup["gt"]<=rules["through"] else "")
            check_roll(e["rng"],setup["seed"],index,setup["gt"],rules,**flags)
            index = e["rng"]["end"]
            check(e["action"]=="ROLL" and e["actor"]=="ENGINE" and
                  e["choice"]==("PRESET_" if flags["preset"] else "")+e["rng"]["winner"],"RESULT")
        costs(e)
        if e["choice"]:
            actors = ["AX","CW"] if e["actor"]=="JOINT" else [e["actor"]]
            projected.append(dict(e,actors=["FIXTURE"] if node=="I" else actors))
    check(closed==[1,2,3],"STAGES")
    outline["check_trace"](printed,projected)
    outline["check_windows"](projected)
    check_accounts(events,rules)
    return tip
