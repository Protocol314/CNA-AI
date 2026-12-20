"""BG. Four public command sequences that exercise gaps in the BF cohort.

These are one-OS synthetic samples with a second engine pass, a separate
clock audit and an independent event/dice audit. They do not expand BF's
independent tactical after-state verifier.
"""
from dataclasses import asdict
from types import MappingProxyType

from land import campaign, clock_audit, engine, initial, replay_audit
from land.kernel import Session, digest, require
from tests_land.test_campaign import setup
from tests_land.test_operations import send, walk

CASES = MappingProxyType({
    "alternate":"9fc6d8d12a5563b6258620d95a04328afc54e598983047b320198e43b30efa06",
    "react":"c876f3f7db94fec142a93a01bee82d1207860de4a876d1ecb4355295eaa6b6db",
    "pass":"31478b315014a0070ba03cdd31855410f16e223291afea071425c3b916456992",
    "again":"3d9bb749fa81445cc98a87c50bf05b1f553f9b6384e0753dcc445bf42c92b06d",
})


def _opening(case):
    if case == "alternate":
        data = setup()
        base = data["setup"]["config"].copy()
        w = base.pop("window")
        start = initial.opening(**base,initiative="CW",provenance=w["provenance"])
        deployment = Session(initial,start,data["seed"])
        for side in ("CW","AX"):
            send(deployment,side,"PLACE","start")
        data.update(setup=start,receipt=deployment.record())
    elif case == "again":
        data = setup(ax="b",cw="c")
        for row in data["spec"]["combat"]["tables"]["close"]["columns"]:
            row["engage"] = list(range(2,13))
    else:
        data = setup(cw="d",motor="r")
        if case == "pass":
            data["spec"]["terrain"]["zoc_stack"] = 1
    return campaign.opening(**data)


def _commands(case,owner):
    yield owner,"FIRST","AX"
    yield owner,"DETERMINE"
    yield "AX","START"
    if case in ("react","pass"):
        yield "AX","MARCH","l",walk("b","c")
        yield ("CW","PASS") if case == "pass" else ("CW","REACT","r",walk("e"))
    elif case == "again":
        yield "AX","FINISH_MOVES"
        yield "AX","ASSAULT","l","r"
        yield "AX","LOCK"
        yield "AX","AGAIN"
        yield "AX","MARCH","l",walk("a")
    for side in ("AX","CW"):
        if side == "CW":
            yield side,"START"
        for op in ("FINISH_MOVES","END","HANDOFF"):
            yield side,op


def probe(key):
    require(type(key) is str and key in CASES,"BG_PROBE")
    start = _opening(key)
    game = engine.Engine(campaign.name,start,19 if key == "again" else 0)
    path,commands = start["via"].copy(),[]
    for side,op,*args in _commands(key,start["turn"]["winner"]):
        old = game.state
        t = old["turn"]
        send(game,side,op,*args)
        current = game.state
        path.extend(current["via"])
        commands.append(dict(before=old["date"],after=current["date"],active=t["active"],
                             first=t["first"],holder=t["winner"],actor=side,action=op,
                             args=args,status=current["status"]))
    clock = clock_audit.audit(commands)
    require(clock == dict(stages=1,portions=2,turns=0,at=[1,2],status="RUNNING"),"BG_PROBE_CLOCK")
    package = game.checkpoint()
    receipt = replay_audit.audit(package,expected=CASES[key])
    replay = engine.restore(package,expected=CASES[key])
    require(digest(replay.state) == receipt["final"] == digest(game.state)
            and replay.disposition() == game.disposition() and not game.disposition().ranked,"BG_PROBE_END")
    scope = asdict(game.disposition())
    scope["variants"] = list(scope["variants"])
    return dict(case=key,path=path,clock=clock,receipt=receipt,bundle=package,disposition=scope)
