"""DL. A single CW rail window between the movement loop and joint closure."""
from copy import deepcopy

from . import atlas,axis_pool,campaign,column,initial,maneuver,operations as ops
from . import rail_service as train,schedule
from .kernel import canonical,digest,integer,require,token

name = "DL/rail-operation-v1"


def _east(cell):
    if cell["sheet"] in tuple("ABCDE"):
        row,col = int(cell["number"][:2]),int(cell["number"][2:])
        return 2*col-row%2
    return 2*cell["q"]+cell["r"]


def _plan(s,v):
    require(axis_pool._keys(v,"proof dates water line track cap capacity recovery offers")
            and initial._hash(v["proof"]) and integer(v["cap"],1)
            and v["capacity"] in ("TOTAL","PEAK","COMMON")
            and v["recovery"] in ("BODY","SEP","COMMON"),"DL_PLAN")
    axis_pool._dates(v["dates"])
    calendar = s["config"]["spec"]["outcome"]["ledger"]["calendar"]
    require(not calendar or calendar==[[12*y+m,w] for y,m,w in v["dates"]],"DL_DATES")
    months = list(dict.fromkeys(tuple(d[:2]) for d in v["dates"]))
    require(type(v["water"]) is list and len(v["water"])==len(months),"DL_MONTHS")
    for when,month in zip(v["water"],months,strict=True):
        schedule._date(when)
        require(tuple(v["dates"][when[0]-1][:2])==month,"DL_MONTH")
    board = s["config"]["setup"]["config"]["board"]
    stops = schedule._ids(v["line"])
    links = {(a,b) for a,b,_,kind in board["edges"] if kind=="rail"}
    route = set(zip(v["line"],v["line"][1:]))
    require(len(stops)>=2 and type(v["track"]) is dict and v["track"].keys()==stops
            and all(k in ("intact","damaged","gap") for k in v["track"].values())
            and links==route|{(b,a) for a,b in route},
            "DL_ROUTE")
    cells = board["cells"]
    require(len({cells[h]["sheet"] for h in stops})==1
            and _east(cells[v["line"][0]])<_east(cells[v["line"][-1]]),"DL_DIRECTION")
    own = {k for k,p in s["positions"].items() if p["side"]=="CW"}
    require(type(v["offers"]) is dict and all(token(k) and type(items) is dict
            and items and items.keys()<=own and all(token(h) and h in stops for h in items.values())
            for k,items in v["offers"].items()),"DL_ORDERS")


def _locations(s):
    return {k:p["at"] for k,p in s["positions"].items()}


def _mark(s):
    return digest([s["rail_history"],s["origins"],s["boarding"]])


def opening(*,setup,seed,receipt,spec,service,expected):
    require(digest(service)==expected,"DL_SERVICE")
    s = campaign._full(ops.opening(setup=setup,seed=seed,receipt=receipt,spec=spec,enabled=("RAIL",)))
    _plan(s,service)
    s.update(service=deepcopy(service),service_pin=expected,origins=_locations(s),boarding=None,
             rail_last=None,rail_history=digest([expected,s["history"]]))
    s["rail_mark"] = _mark(s)
    validate(s)
    return s


def validate_initial(s):
    v = opening(**s["config"],service=s["service"],expected=s["service_pin"])
    require(canonical(v)==canonical(s),"DL_REPLAY_ONLY")


def validate(s):
    campaign._validate(s,[1,1],[111,3],rail=True)
    require(s["profile"]=="DEV-CAMPAIGN" and s["status"] in ("RUNNING","TERMINAL","BLOCKED")
            and digest(s["service"])==s["service_pin"] and s["origins"].keys()==s["positions"].keys()
            and s["rail_mark"]==_mark(s),"DL_SEAL")
    t,b,r = s["turn"],s["boarding"],s["rail_last"]
    if not s["completed"]:
        require(r is None and s["rail_history"]==digest([s["service_pin"],s["history"]]),"DL_ROOT")
    else:
        require(r and r["at"]==s["last"]["at"] and digest(r)==s["rail_history"]
                and r["cohesion"].keys()==r["trips"].keys() and r["locations"]==s["origins"],
                "DL_HISTORY")
    if s["node"]=="III.J":
        require(t["active"]=="CW" and b is None,"DL_WINDOW")
    if b is not None:
        require(b["at"]==s["date"] and (b["trips"]==s["service"]["offers"].get(b["key"],{})
                and (b["key"] is None)==(not b["trips"]))
                and all(s["positions"][k]["at"]==h for k,h in b["trips"].items()),"DL_RIDERS")
    if s["status"]=="RUNNING":
        decided = (t["active"]=="CW" and s["node"]=="HANDOFF"
                   or t["first"]=="CW" and t["portion"]==1)
        require(decided==(b is not None),"DL_DECISION")


def _person(s,k):
    p = s["positions"][k]
    u = s["turn"]["units"][k]
    return dict(side=p["side"],start=s["origins"][k],at=p["at"],sp=p["stack"],working=False,
                pin=k in s["engaged"],**{a:u[a] for a in ("cpa","spent","training","cohesion")})


def _live(s):
    v = s["service"]
    line = v["line"]
    month = v["dates"][s["date"][0]-1][:2]
    outage = next(d for d in v["water"] if v["dates"][d[0]-1][:2]==month)
    grid = maneuver._grid(s)
    enemy = [p for p in s["positions"].values() if p["side"]=="AX" and p["at"] in line]
    eligible = {k:_person(s,k) for k,p in s["positions"].items() if p["side"]=="CW"
                and p["at"] in line and p["kind"]=="line" and p["combat"] and not p["motor"]
                and not p["trucks"] and p["stack"]>0 and maneuver._single(s,k)
                and k not in s["turn"]["reserve"] and k not in s["moved"] and k not in s["fought"]}
    board = s["config"]["setup"]["config"]["board"]
    zones,uncertain = [],{}
    for i,h in enumerate(line):
        try:
            if column.zones(grid,"CW",h,covered=False):
                zones.append(h)
        except ValueError as exc:
            if not str(exc).startswith("UNRESOLVED_"):
                raise
            uncertain[i] = str(exc)
    return v|dict(date=s["date"],outage=outage,route="ACTIVE",rules=s["turn"]["rules"],
                  hostile=sorted({p["at"] for p in enemy}),
                  combat=sorted({p["at"] for p in enemy if p["combat"]}),riders=eligible,
                  limits={h:[0,board["cells"][h]["limit"]] for h in line},
                  zones=zones,uncertain=uncertain)


def _proposal(s,v,items):
    require(items.keys()<=v["riders"].keys(),"DL_ELIGIBLE")
    _,loads,issues = train._book(v,[],items)
    setup = s["config"]["setup"]["config"]
    # A through train must also traverse any empty legs between its loads.
    for edges in loads.values():
        used = [i for i,n in enumerate(edges) if n]
        if used:
            path = v["line"][used[0]:used[-1]+2]
            require(not any(setup["board"]["cells"][h]["west"] for h in path),"ILLEGAL_WEST")
            issues.extend(c for i,c in v["uncertain"].items() if used[0]<=i<=used[-1]+1)
    limits = setup["limits"]
    placed = s["positions"] | {k:s["positions"][k]|dict(at=h,on_route=False) for k,h in items.items()}
    # The complete stack, including pieces that cannot board, must fit.
    atlas.placement(setup["board"],placed,limits["route"],limits["companies"])
    return placed,loads,issues


def _orders(s):
    v = _live(s)
    for k,items in sorted(v["offers"].items()):
        try:
            _proposal(s,v,items)
        except ValueError:
            continue
        yield k,items


def choices(s,actor):
    if s["node"]!="III.J":
        yield from campaign.choices(s,actor)
    elif s["status"]=="RUNNING" and actor=="CW":
        for k,_ in _orders(s):
            yield "LOAD",[k]
        yield "PASS_RAIL",[]


def observe(s,actor):
    view = ops.observe(s,actor)
    if actor=="CW" and s["status"]=="RUNNING" and s["node"]=="III.J":
        view["trains"] = deepcopy(dict(_orders(s)))
    return view


def _load(s,k):
    s.update(actions=s["actions"]+1,via=[])
    trips,loads = {},{}
    if k is not None:
        trips = s["service"]["offers"][k].copy()
        placed,loads,issues = _proposal(s,_live(s),trips)
        if issues:
            s.update(status="BLOCKED",reason=issues[0])
            return
        s["positions"] = placed
    s["boarding"] = dict(at=s["date"].copy(),key=k,trips=trips,loads=loads)
    s["rail_mark"] = _mark(s)
    ops.probe(s)
    ops._go(s,"III.K","ACK")
    if s["terminal"]:
        campaign._event(s)
    else:
        ops._go(s,"HANDOFF","NEXT","ACK","ACK","SKIP" if "CW" in s["participated"] else "PASS")


def _settlement(s):
    trips = s["boarding"]["trips"]
    riders = {k:_person(s,k) for k in trips}
    v = dict(rules=s["turn"]["rules"],recovery=s["service"]["recovery"],riders=riders,
             after={k:r["spent"] for k,r in riders.items()})
    issues,values = train._review(v,trips)
    if issues:
        s.update(status="BLOCKED",reason=issues[0],actions=s["actions"]+1,via=[])
        return None

    def settle(state):
        closed = state["turn"]["units"]
        for k,level in values.items():
            if v["recovery"]!="SEP":
                require(closed[k]["cohesion"]==level,"DL_IDLE")
            closed[k]["cohesion"] = level
        locations = _locations(state)
        receipt = state["boarding"] | dict(previous=state["rail_history"],cohesion=values,
                                           locations=locations.copy())
        state.update(rail_last=receipt,rail_history=digest(receipt),origins=locations,boarding=None)
        state["rail_mark"] = _mark(state)
    return settle


def apply(s,actor,op,args,roll):
    if op=="END" and actor=="CW":
        s.update(actions=s["actions"]+1,via=[])
        ops._go(s,"III.J","END","ACK")
        return
    if s["node"]=="III.J":
        require(actor=="CW" and op in ("LOAD","PASS_RAIL"),"DL_TRAIN")
        _load(s,args[0] if op=="LOAD" else None)
        return
    settle = None
    if op=="HANDOFF" and s["turn"]["portion"]==1:
        settle = _settlement(s)
        if settle is None:
            return
    campaign._execute(s,actor,op,args,roll,campaign._next,settle=settle)
