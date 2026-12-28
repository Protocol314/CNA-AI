"""Independent proof of the two halted stationary forks."""
import check_battle_m
from custody import check,digest
from window_k import _same


def verify(p,stop,base):
    origin,goals,why = {
        "price":("late",["w","s"],"UNRESOLVED_DEFENSE_PRICE"),
        "surrender":("deep",["w"],"UNRESOLVED_SURRENDER"),
    }[stop["id"]]
    check(base["id"]==origin and base["rounds"],"STOP_ORIGIN")
    unit = base["before"]["units"]
    previous = base["commands"][:-3]
    last = previous[-1]
    offset = base["rounds"][-1]["edges"][-1]["version"]
    ax = [[k,v["at"],"CLOSE",v["toe"]] for k,v in sorted(unit.items())
          if v["side"]=="AX" and v["at"] in goals]
    cw = [[k,goals[i],"CLOSE",unit[k]["toe"]] for i,k in
          enumerate(sorted(k for k,v in unit.items() if v["at"]=="x"))]
    commands = []
    version,tip = last["version"]+1,last["hash"]
    for command,actor,args,node,delta in (("AGAIN","CW",[],"REPEAT",0),
            ("MOVE","CW",[],"III.G.1",2),("DECLARE","CW",goals,"III.G.3",4),
            ("ASSIGN","AX",ax,"III.G.3.d",9)):
        e = dict(id="m"+str(version),version=version,prev=tip,actor=actor,action=command,
                 args=args,node=node,graph_version=offset+delta)
        tip = digest(e)
        commands.append(e|dict(hash=tip))
        version += 1
    idx = base["rounds"][-1]["combats"][-1]["battle"]["index_end"]
    stamp = digest([unit,base["before"]["removed"],{"AX":ax},previous+commands,tip,idx,version])
    expect = dict(id=stop["id"],parent=origin,source=base["hash"],status="UNRESOLVED",
                  reason=why,node="III.G.3.d",index=idx,commands=commands,
                  rejected=dict(action="ASSIGN",args=cw),version=version,tip=tip,unchanged=stamp)
    check(_same(stop,expect|dict(hash=digest(expect))),"STOP_EVIDENCE")
    info = dict(origin="x",target="w",attackers=[k for k,h,*_ in cw if h=="w"],
                defenders=[k for k,h,*_ in ax if h=="w"],prepaid=[])
    seed = p.sources[base["name"]][1]
    try:
        check_battle_m.read(p,seed,idx,unit,info)
    except ValueError as exc:
        check(str(exc)==why,"STOP_REASON")
        return digest(expect)
    raise ValueError("EXPECTED_STOP")
