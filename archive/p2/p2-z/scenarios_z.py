"""Named inputs. Strategies live outside the writer and contain no die faces."""
from custody import check,digest
import escape_o
import scenarios_x
import scenarios_y
import source_z


# Source, acting-side first move, response paths, pre-assault paths, number
# of first-side cycles, route policy, convoy policy. All IDs are fixture IDs.
def case(layout,move=(),reaction=(),retreat=(),cycles=1,route="",convoy=""):
    return (layout,move,reaction,retreat,cycles,route,convoy)


CASES = {
    "react":case("closing",("a","x"),(("b","e2"),)),
    "reactCW":case("closingCW",("a","x"),(("b","e2"),)),
    "pursue":case("closing",("a","x"),(("b","e2"),)),
    "decline":case("closing",("a","x")),
    "evade":case("closing",("a","x"),retreat=(("b","e2"),)),
    "both":case("closing",("a","x"),(("b","e2"),),(("b","E"),)),
    "pair":case("pair",("a","x"),(("b","e2"),("c","e2"))),
    "split":case("pair",("a","x"),(("b","e2"),),(("c","n1"),)),
    "retire":case("front",retreat=(("b","n1"),)),
    "retireCW":case("frontCW",retreat=(("b","n1"),)),
    "vacant":case("front",retreat=(("b","n1"),),cycles=2,route="advance"),
    "replace":case("blend",retreat=(("b","x"),),route="force"),
    "alone":case("unopposed",retreat=(("b","x"),),route="force"),
    "triple":case("triple",retreat=(("b","x"),("c","x"),("d","x")),route="force"),
    "together":case("blend",retreat=(("b","x"),("c","x")),route="force"),
    "released":case("long",retreat=(("g1","rear"),),convoy="walk"),
    "caught":case("long",retreat=(("g1","rear"),),convoy="walk"),
    "walk":case("road",("a","x"),convoy="walk"),
    "walkCW":case("roadCW",("a","x"),convoy="walk"),
    "carry":case("debit",("a","x"),convoy="walk"),
    "reverse":case("home",("a","x")),
    "reverseCW":case("homeCW",("a","x")),
    "retreatHome":case("behind",retreat=(("b","n1"),)),
    "reactHome":case("near",("a","x"),(("b","e2"),)),
    "retreatCapture":case("exposed",retreat=(("b","n1"),)),
    "reactCapture":case("enemy",("a","x"),(("b","e2"),)),
    "merge":case("merge",("a","w"),(("g2","u"),),(("j","n1"),),route="lineIn"),
    "rescued":case("rescued",route="lineIn"),
    "hold":case("pair",("a","x")),
    "fresh":case("fresh",cycles=2,route="lineIn"),
    "joined":case("joined",route="guardIn"),
    "layered":case("layered",retreat=(("j","n1"),),route="lineIn"),
    "flow":case("flow",cycles=2,route="guardIn"),
    "flowCW":case("flowCW",cycles=2,route="allIn"),
    "abandon":case("flow",retreat=(("g1","n1"),("g2","e1"))),
    "cross":case("cross"),
    "stretch":case("stretch",cycles=4),
    "inherited":case("carried",("a","x")),
    "escort":case("escort",convoy="escort"),
}


def _layout(p,key):
    shape = CASES[key][0]
    actor = "CW" if shape.endswith("CW") else "AX"
    kind = shape.removesuffix("CW")
    other = "CW" if actor=="AX" else "AX"
    source = {"merge":"fresh","layered":"fresh","rescued":"freeLine"}.get(kind,shape if shape in scenarios_y.CASES else "repeat")
    receipt = scenarios_y._parent(p.y_review,source)
    head,s,q,actor = scenarios_y.opening(p,source)
    check(all(head[k]==receipt[k] for k in ("receipt","initial","active","seed")), "Z_PARENT_INPUT")
    if shape in scenarios_y.CASES:
        return s,q,head["seed"],actor,receipt
    if kind=="rescued":
        s["owners"]["p"] = actor
        return s,q,head["seed"],actor,receipt
    if kind in ("merge","layered"):
        if kind=="merge":
            q["state"]["layout"].append(["west",-2,0])
            s["units"]["a"]["at"] = "west"
        s["units"]["j"]["at"] = "n2"
        return s,q,head["seed"],actor,receipt
    actor = "CW" if shape.endswith("CW") else "AX"
    places = {"a":"w","b":"x"}
    if kind in ("closing","near","enemy","unopposed","pair","blend"):
        places["b"] = "e1"
    if kind in ("pair","blend"):
        places["c"] = "e1"
    if kind=="triple":
        places.update(b="e1",c="e1",d="e1")
    if kind=="blend":
        places["d"] = "x"
    if kind in ("road","debit","home"):
        places["b"] = "N"
    if kind=="long":
        places["b"] = "n1"
    s.update(units={},groups={},owners={},sites={},issued={},guards={},ledger={},
             initial_toe={},eligible=["a"])
    for k,h in places.items():
        n = 20 if k=="a" else 8
        s["units"][k] = scenarios_x.counter(actor if k=="a" else other,h,n,n)
        s["initial_toe"][k] = n
        s["ledger"][k] = [n,0,0]
    if kind=="long":
        # Two extra clear hexes keep the release five steps from help.
        q["state"]["layout"].extend([["far",4,0],["rear",5,0]])
        s["units"]["g1"] = scenarios_x.counter(other,"far",1,1)
        s["ledger"]["g1"] = [1,0,0]
        s["initial_toe"]["b"] += 1
        s["issued"]["g1"] = "b"
        s["guards"]["g1"] = dict(donor="b",group="p",assigned=True,voluntary=0)
        s["groups"]["p"] = dict(at="far",initial=5,held=5,phase="SECURE",guards={"b":1},spent=0)
        s["owners"]["p"] = other
        s["sites"]["far"] = dict(count=5,standing=5,guards=1,camp=False)
    if kind in ("home","road","debit","behind","near","enemy","exposed"):
        # A FREE group from a preceding escape. Its release-time contact
        # snapshot is not an instruction to teleport when contacts change.
        dest = dict(home="x",road="E",debit="E",behind="n1",near="e2",
                    enemy="e2",exposed="n1")[kind]
        paid = 4 if kind=="debit" else 0
        owner = actor if kind in ("behind","near") else other
        rate = int(p.dp.movement["terrain"]["clear"][0])
        s["groups"]["p"] = dict(at=dest,initial=5,held=0,phase="EMPTY",guards={},spent=paid)
        s["owners"]["p"] = owner
        s["escapes"].append(dict(id="p",count=5,at=dest,spent=paid))
        s["lots"].append(escape_o.start(q["state"]["layout"],rate,[],dest,5))
    return s,q,1,actor,receipt


def opening(p,key):
    check(type(key) is str and key in CASES,"Z_SAMPLE")
    s,q,seed,actor,receipt = _layout(p,key)
    kind = CASES[key][0].removesuffix("CW")
    motor = ["b","c"] if kind=="pair" else ["b"] if kind in ("closing","near","enemy") else []
    s.update(motorized=motor,reaction_bp={},responders=[],reacted=[],retired=[],
             adjacent_start=[],vacated=[],responses=[],walks=[],rescues=[])
    base = dict(id=key,origin=receipt["id"],seed=seed,active=actor,graph=p.dp.graph.hash,
                profile=source_z.PROFILE,parent=source_z.PARENT,receipt=receipt["hash"],initial=digest(s))
    return base,s,q,actor
