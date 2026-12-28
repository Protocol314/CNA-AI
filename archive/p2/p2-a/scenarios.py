"""Deterministic branch fixtures, no gameplay RNG or real scenario inputs."""
from itertools import permutations

from custody import check, digest
import independent
import phase

ORDERS = tuple(permutations(("ONE","TWO","THREE")))
# Synthetic boundary starts are independent samples, never a simulated campaign.
SCRIPTS = ((1,"PRESET_AX"),(1,"PRESET_CW"),(1,"AX"),(2,"CW"),(110,"AX"),(111,"CW"))


def choose(s, options, number, initiative, contacts):
    if len(options)==1:
        return options[0]
    side_index = int(s.active!=s.first)
    slot = number+s.os+side_index
    match s.node:
        case "I":
            return "TIE" if number==2 and s.version<2 else initiative
        case "III.A":
            return ("FIRST","SECOND")[(number+s.os)%2]
        case "III.C":
            return next(option for option in ORDERS[(number+s.os-1)%6] if option in options)
        case "III.G.1":
            return "CONTACT" if slot%3==0 and contacts<2 else "DONE"
        case "REACT":
            return "REACT" if contacts==1 else "PASS"
        case "III.G.3.c":
            return "RETREAT" if slot%2 else "PASS"
        case "III.G.3.e":
            return ("NONE","ACTIVE","OTHER","BOTH")[slot%4] if s.cycle==1 else "NONE"
        case "III.G.3.f":
            return "ASSAULT" if slot%5==0 and s.cycle==1 else "NONE"
        case "REPEAT":
            return "AGAIN" if slot%3==0 and s.cycle<3 else "END"
        case "III.L":
            return "PASS" if number%2 else "PATROL"
    raise ValueError("UNSCRIPTED")


def play(graph, number):
    gt,initiative = SCRIPTS[number]
    sample = f"trace-{number+1:02}"
    session = phase.Session(graph, gt=gt, sample=sample)
    events = []
    contacts = 0
    while True:
        events.extend(session.auto_advance())
        if events and events[-1]["node"]=="VI":
            break
        actors,options = session.window()
        s = session.state
        choice = choose(s, options, number, initiative, contacts)
        if choice=="CONTACT":
            contacts += 1
        if choice=="DONE":
            contacts = 0
        events.append(session.submit(f"cmd-{s.version}",s.version,actors,choice))
    final = session.state
    check(final.node==("LIMIT" if gt==111 else "I") and final.gt==min(gt+1,111),"BOUNDARY")
    if final.node=="LIMIT":
        check(session.window()==((),()) and not session.auto_advance(),"HALT")
    else:
        check(not final.holder and not final.os and not final.engaged,"RESET")
    return dict(id=sample,gt=gt,events=len(events),tip=session.tip,stop=final.node),events


def replay(graph, rows):
    check(rows and rows[-1]["node"]=="VI", "INCOMPLETE")
    sim = phase.Session(graph,gt=rows[0]["gt"],sample=rows[0]["sample"])
    i = 0
    while i<len(rows):
        steps = sim.auto_advance()
        if not steps:
            cmd = rows[i]
            steps = [sim.submit(cmd["command_id"],cmd["version"],tuple(cmd["actors"]),cmd["choice"])]
        check(digest(steps)==digest(rows[i:i+len(steps)]),"REPLAY")
        i += len(steps)
        check(i==len(rows) or steps[-1]["node"]!="VI", "MULTIPLE_TURNS")
    return sim.tip


def exercise(graph, printed):
    samples,trace = [],[]
    for n in range(len(SCRIPTS)):
        sample,events = play(graph,n)
        independent.check_trace(printed,events)
        independent.check_windows(events)
        check(replay(graph,events)==sample["tip"],"TIP")
        trace.extend(events)
        samples.append(sample)
    covered = {(e["node"],e["choice"],e["target"]) for e in trace}
    check(covered=={(k,e.choice,e.target) for k,edges in graph.edges.items() for e in edges},"COVERAGE")
    return dict(samples=samples,trace=trace)
