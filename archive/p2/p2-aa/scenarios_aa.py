"""Sealed Z starts with named, synthetic motor and support overlays."""
from custody import check,digest
import scenarios_y
import scenarios_z
import source_aa


def case(parent,motor=(),*,moves=(),react=(),retire=(),fire=(),seed=None,
         route="stand",repeat=1,reply=1,attack=False):
    return dict(parent=parent,motor=tuple(motor),moves=moves,react=react,retire=retire,
                fire=fire,seed=seed,route=route,repeat=repeat,reply=reply,attack=attack)


# Each action path starts at the authenticated counter. The optional
# third MOVE field identifies a particular enemy, not a destination.
GO = (("a","x"),)
TAG = (("a","x","b"),)
DUAL = (("sa","b"),("sd","a"))
ONE = (("sa","b"),)
HIT = (("sd","a"),)
RUN = (("b","e2"),)
CASES = {
    "drive":case("react","a",moves=GO),
    "driveCW":case("reactCW","a",moves=GO),
    "column":case("walk","a",moves=GO+(("a","e1"),("a","e2"))),
    "heavy":case("react","a",moves=GO,seed=15),
    "respond":case("react","ab",moves=GO,react=RUN),
    "respondCW":case("reactCW","ab",moves=GO,react=RUN),
    "twoStops":case("pair","abc",moves=GO,react=(("b","e2"),("c","e2"))),
    "continue":case("pursue","ab",moves=GO+(("a","e1"),),react=(("b","e2"),("b","E"))),
    "cycles":case("pursue","ab",moves=GO,react=RUN,repeat=3),
    "withdraw":case("retire","b",retire=(("b","n1"),)),
    "withdrawCW":case("retireCW","b",retire=(("b","n1"),)),
    "twice":case("both","ab",moves=GO,react=RUN,retire=(("b","E"),)),
    "forced":case("fresh","b",route="lineIn"),
    "follow":case("fresh","bj",route="lineIn",repeat=2),
    "layered":case("layered","bj",retire=(("j","n1"),),route="lineIn"),
    "captured":case("flow","b",route="lineIn"),
    "escape":case("reactCapture","ab",moves=GO,react=RUN),
    "rescue":case("retreatHome","b",retire=(("b","n1"),)),
    "pledge":case("react","ab",moves=TAG),
    "pledgeCW":case("reactCW","ab",moves=TAG),
    "released":case("react","ab",moves=TAG,react=RUN),
    "releaseBefore":case("react","ab",moves=TAG,retire=RUN),
    "identity":case("pair","ab",moves=TAG,react=RUN),
    "priority":case("merge","a",moves=(("a","w","g1"),),route="lineIn"),
    "leaveGuard":case("merge","a",moves=(("a","w","g1"),),retire=(("g1","u"),)),
    "guardReact":case("merge","ab",moves=(("a","w","g1"),),react=(("g2","u"),),route="lineIn"),
    "pinnedRoute":case("hold","a",moves=TAG,fire=ONE,seed=16,route="pinOut"),
    "pin":case("hold","a",moves=GO,fire=ONE,seed=10),
    "noPin":case("hold","a",moves=GO,fire=ONE,seed=0),
    "pinActive":case("hold",moves=GO,fire=HIT,seed=10),
    "simultaneous":case("hold",moves=GO,fire=DUAL,seed=0),
    "returnFire":case("hold",moves=GO,fire=HIT,seed=0),
    "pinAndPledge":case("hold","a",moves=TAG,fire=ONE,seed=10),
    "handoff":case("hold","ac",moves=TAG,fire=ONE,seed=16,route="motorOut"),
    "repeatFire":case("hold",moves=GO,fire=HIT,seed=10,repeat=2),
    "cross":case("cross","ab"),
    "chain":case("flow","ab",route="guardIn",repeat=2,reply=2),
    "chainCW":case("flowCW","ab",route="allIn",repeat=2,reply=2),
    "inherited":case("inherited","a",moves=GO),
    "empty":case("alone","b",retire=(("b","x"),),attack=True),
}
HOLDS = {
    "allPinned":case("react","a",moves=TAG,fire=ONE,seed=10),
    "pinnedPledge":case("hold",moves=TAG,fire=HIT,seed=10),
}


def opening(p,key,initialize):
    check(type(key) is str and (key in CASES or key in HOLDS),"AA_CASE")
    spec = CASES.get(key) or HOLDS[key]
    origin = spec["parent"]
    row = scenarios_y._parent(p.z_review,origin)
    header,s,q,actor = scenarios_z.opening(p,origin)
    check(all(header[name]==row[name] for name in ("active","initial","receipt","seed")),"AA_PARENT")
    cards = {}
    if spec["fire"]:
        other = "CW" if actor=="AX" else "AX"
        cards = {"sa":dict(side=actor,at="x",points=2),"sd":dict(side=other,at="e1",points=2)}
    seed = header["seed"] if spec["seed"] is None else spec["seed"]
    s.update(motorized=sorted(spec["motor"]),support=cards,pinned=[],barrage_orders={},
             barrage_index=0,barrages=[],fire_cost={},pledges=[],lapsed=[])
    terrain = p.dp.movement["terrain"]["clear"]
    check(terrain[0]==terrain[1],"UNRESOLVED_MOTOR_RATE")
    initialize(s)
    base = dict(id=key,origin=origin,seed=seed,active=actor,graph=p.dp.graph.hash,
                profile=source_aa.PROFILE,parent=source_aa.PARENT,receipt=row["hash"],initial=digest(s))
    return base,s,q,actor
