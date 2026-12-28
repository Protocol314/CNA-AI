"""DY. Assign the listed first-line truck points after a checked deployment."""
from collections import defaultdict,deque
from copy import deepcopy
from hashlib import sha256
import json

from . import initial,opening_stacks
from .kernel import SIDES,canonical,digest,integer,require,token

name="DY/first-line-v1"
_SIZES=("light","medium","heavy")


def _compile(v):
    require(type(v) is dict and v.keys()=={"proof","start","stop","by","historical","lines"}
            and initial._hash(v["proof"]) and all(type(v[k]) is dict for k in
            ("by","historical","lines")) and v["lines"],"DY_INPUT")
    w=v["start"]
    status=opening_stacks.review(w,expected=digest(w))
    require(v["stop"]==status["seal"] and all(r["status"] in ("FIT","BOX")
            for r in status["sites"].values()),"DY_OCCUPANCY")
    units=w["army"]["units"]
    lines,by,marks=v["lines"],v["by"],v["historical"]
    require(marks.keys()==units.keys() and by.keys()==units.keys()-w["special"].keys()
            and all(map(token,by.values())) and lines.keys()==set(by.values()),"DY_LINKS")
    places=defaultdict(set)
    teams=defaultdict(dict)
    for key,u in sorted(units.items()):
        if key in by:
            i=by[key]
            require(type(lines[i]) is dict and lines[i].get("side")==u["side"],"DY_TEAM")
            places[i].add(u["at"])
        if marks[key] is None:
            continue
        require(marks[key]==u["physical"],"DY_DESIGNATION")
        root=key
        while units[root]["attached"] is not None:
            root=units[root]["attached"]
        teams[u["side"],u["at"]][key]=[u["at"],root]
    cards={}
    for i,r in sorted(lines.items()):
        require(r.keys()=={"side","counts"},"DY_LINE")
        counts=r["counts"]
        require(counts is None or type(counts) is list and len(counts)==3
                and all(integer(n) for n in counts),"DY_COUNTS")
        cells=sorted(places[i])
        targets={k:x for at in cells for k,x in teams[r["side"],at].items()}
        cards[i]=dict(side=r["side"],counts=deepcopy(counts),sites=cells,targets=targets)
    return cards


def _queue(s,side):
    pending=deque([key,kind,n] for key,c in sorted(s["cards"].items())
                  if c["side"]==side and c["counts"] is not None
                  for kind,n in zip(_SIZES,c["counts"],strict=True) if n)
    require(type(s["orders"][side]) is list,"DY_ORDERS")
    for order in s["orders"][side]:
        require(pending and type(order) is list and len(order)==4
                and order[:2]==pending[0][:2] and token(order[2])
                and order[2] in s["cards"][order[0]]["targets"]
                and integer(order[3],1) and order[3] in _amounts(pending[0][2]),"DY_QUANTITY")
        pending[0][2]-=order[3]
        if pending[0][2]==0:
            pending.popleft()
    return pending


def _blocked(s,side):
    return any(c["side"]==side and not c["targets"] and any(c["counts"] or [])
               for c in s["cards"].values())


def _phase(s):
    held=[side for side in SIDES if _blocked(s,side)]
    require(not any(s["orders"][side] for side in held),"DY_MISSING_TARGET")
    queues=[_queue(s,side) for side in SIDES]
    return "HELD" if held else "OPEN" if any(queues) else "ASSIGNED"


def opening(v,*,expected):
    require(digest(v)==expected,"DY_PIN")
    cards=_compile(v)
    s=dict(cards=cards,manifest=expected,source=canonical(v).decode("ascii"),
           seal=digest([expected,cards]),orders={k:[] for k in SIDES})
    s["status"]=_phase(s)
    return s


def validate(s):
    require(type(s) is dict and s.keys()=={"cards","manifest","source","seal","orders","status"}
            and type(s["source"]) is str and s["source"].isascii()
            and sha256(s["source"].encode()).hexdigest()==s["manifest"]
            and type(s["cards"]) is dict and s["seal"]==digest([s["manifest"],s["cards"]])
            and type(s["orders"]) is dict and s["orders"].keys()==set(SIDES)
            and all(type(x) is list for x in s["orders"].values()),"DY_STATE")
    for k,c in s["cards"].items():
        require(token(k) and type(c) is dict and c.keys()=={"side","counts","sites","targets"}
                and c["side"] in SIDES and type(c["sites"]) is list and c["sites"]
                and all(map(token,c["sites"])) and c["sites"]==sorted(set(c["sites"]))
                and (c["counts"] is None or type(c["counts"]) is list and len(c["counts"])==3
                     and all(integer(n) for n in c["counts"]))
                and type(c["targets"]) is dict and all(token(u) and type(t) is list and len(t)==2
                    and t[0] in c["sites"] and token(t[1]) for u,t in c["targets"].items()),"DY_CARD")
    require(s["status"]==_phase(s),"DY_PHASE")


def _verify(s):
    v=json.loads(s["source"])
    require(digest(v)==s["manifest"] and canonical(_compile(v))==canonical(s["cards"]),
            "DY_COMPILE")


def validate_initial(s):
    require(not any(s["orders"].values()),"DY_REPLAY_ONLY")
    _verify(s)


def _amounts(left):
    # Full menus for original quantities. Larger host-provided lots can
    # still reach every split through repeated positive sub-allocations.
    return range(1,left+1) if left<=64 else (1,left//2,left)


def choices(s,actor):
    if _blocked(s,actor):
        return
    queue=_queue(s,actor)
    if queue:
        key,kind,left=queue[0]
        for k in sorted(s["cards"][key]["targets"]):
            for n in _amounts(left):
                yield "attach",[key,kind,k,n]


def apply(s,actor,op,args,dice):
    require(actor in SIDES and op=="attach" and type(args) is list and len(args)==4
            and token(args[2]) and integer(args[3],1) and not _blocked(s,actor),"DY_ASSIGN")
    queue=_queue(s,actor)
    require(queue and args[:2]==queue[0][:2] and args[2] in s["cards"][args[0]]["targets"]
            and args[3] in _amounts(queue[0][2]),"DY_AMOUNT")
    s["orders"][actor].append(args.copy())
    s["status"]=_phase(s)


def observe(s,actor):
    queue=_queue(s,actor)
    return dict(next=queue[0] if queue else None,orders=deepcopy(s["orders"][actor]),
                cards={key:deepcopy(c) for key,c in s["cards"].items() if c["side"]==actor})


def summary(checkpoint,*,expected):
    """Only a pinned replay can be handed off. The two views are not additive."""
    from . import engine
    require(type(checkpoint) is dict and checkpoint.get("domain")==name,"DY_DOMAIN")
    s=engine.restore(checkpoint,expected=expected).state
    validate(s)
    require(s["status"]=="ASSIGNED","DY_INCOMPLETE")
    _verify(s)
    recipients,controllers={},{}
    for side in SIDES:
        for key,kind,k,n in s["orders"][side]:
            at,root=s["cards"][key]["targets"][k]
            for view,u in ((recipients,k),(controllers,root)):
                view.setdefault(u,[0,0,0])[_SIZES.index(kind)]+=n
    unmarked=sorted(k for k,c in s["cards"].items() if c["counts"] is None)
    result=dict(recipients=recipients,controllers=controllers,unmarked=unmarked,
                proof=digest(s),strict="UNRESOLVED",activated=False)
    return result|dict(seal=digest(result))
