"""DL. Cross-check live rail windows against the privately pinned phase graph."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_rail_service import inputs
from land_operations import trace
from land import engine
from land.kernel import SIDES,digest,require
from tests_land.test_operations import send,walk
from tests_land.test_rail_operation import conf,outages,start


def _trial(v,mode,stages,*,battle=False):
    d = conf()
    d["spec"]["terrain"].update(v["rules"])
    service = d["service"]
    service.update(cap=v["cap"],recovery=mode,dates=v["dates"],water=outages(v["dates"]),
                   proof=v["proof"])
    h = start(d)
    via,windows = h.state["via"],[]
    def post(who,op,*args):
        send(h,who,op,*args)
        via.extend(h.state["via"])
    at = "f"
    cohort = {"r":-2,"l":-2}
    for i in range(stages):
        date = [1+i//3,i%3+1]
        first = SIDES[(i+1)%2]
        if h.state["node"]=="I":
            post("AX","INITIATIVE")
        holder = h.state["turn"]["winner"]
        post(holder,"FIRST",first)
        post(holder,"DETERMINE")
        for actor in (first,"CW" if first=="AX" else "AX"):
            post(actor,"START")
            if battle and actor=="AX":
                post(actor,"MARCH","l",walk("b","c"))
                post("CW","PASS")
            post(actor,"FINISH_MOVES")
            if battle and actor=="AX":
                post(actor,"ASSAULT","l","r")
                require(h.state["turn"]["units"]["r"]["spent"]!="0","DL_LATER")
                post(actor,"LOCK")
            post(actor,"END")
            if actor=="CW":
                idx = len(via)
                menu = h.observe(actor)["trains"]
                require(h.state["node"]=="III.J" and not h.candidates("AX")
                        and h.state["date"]==date and h.state["origins"]["r"]==at,"DL_TIMING")
                if date in service["water"]:
                    require(not menu,"DL_BLACKOUT")
                    post(actor,"PASS_RAIL")
                    aboard = False
                else:
                    target = "d" if battle or at=="h" else "h"
                    key = "west" if target=="d" else "east"
                    require(menu[key]=={"r":target},"DL_TICKET")
                    post(actor,"LOAD",key)
                    aboard = True
                    at = target
                require(h.state["positions"]["r"]["at"]==at and
                        h.state["turn"]["units"]["r"]["spent"]=="0","DL_POST")
                windows.append([date,first,idx,at,aboard])
            post(actor,"HANDOFF")
        s = h.state
        if mode=="COMMON" or battle:
            reason = "UNRESOLVED_DJ_LATER" if battle else "UNRESOLVED_DJ_RECOVERY"
            require(s["status"]=="BLOCKED" and s["reason"]==reason and s["completed"]==i
                    and s["portions"]==2*i+1 and not any(h.candidates(k) for k in SIDES),
                    "DL_INTERLOCK")
            break
        for k,before in cohort.items():
            if before<0 and (k=="l" or not aboard or mode=="BODY"):
                cohort[k] = min(0,before+v["rules"]["idle_gain"])
            require(s["turn"]["units"][k]["cohesion"]==cohort[k],"DL_COHESION")
        require(s["completed"]==i+1 and s["portions"]==2*i+2 and s["rail_last"]["at"]==date
                and s["origins"]["r"]==at and s["rail_last"]["trips"]==({"r":at} if aboard else {}),
                "DL_CLOSURE")
    events = trace(via)
    require(len(windows)==len([e for e in events if e["node"]=="III.J"]),"DL_ONCE")
    for date,first,idx,_,_ in windows:
        e = events[idx]
        require([e["gt"],e["os"]]==date and e["first"]==first and e["active"]=="CW"
                and e["node"]=="III.J" and e["target"]=="III.K","DL_WINDOW")
    cp = h.checkpoint()
    require(engine.restore(cp,expected=digest(cp)).state==s,"DL_REBUILD")
    record = h.record()
    dice = [e["draws"] for e in record["events"]]
    return dict(mode=mode,windows=windows,completed=s["completed"],reason=s["reason"],
                path=digest(events),edges=len(events),rng=digest(dice),history=s["rail_history"],
                cp=cp)


def run():
    _,v,_ = inputs()
    rows = [_trial(v,k,24) for k in ("BODY","SEP")]
    a,b = rows
    require(all(a[k]==b[k] for k in ("path","windows","rng")) and a["history"]!=b["history"],
            "DL_COMPARISON")
    rows.extend([_trial(v,"COMMON",1),_trial(v,"SEP",1,battle=True)])
    windows = [w for r in rows for w in r["windows"]]
    return dict(anchor=digest(rows),runs=len(rows),commands=sum(len(r["cp"]["record"]["events"])
                for r in rows),edges=sum(r["edges"] for r in rows),windows=len(windows),
                blackouts=sum(not w[-1] for w in windows),rides=sum(w[-1] for w in windows),
                closed=sum(r["completed"] for r in rows),held=[r["reason"] for r in rows if r["reason"]],
                real_units=0,strict_grants=0),rows
