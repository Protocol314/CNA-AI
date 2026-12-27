"""BD. Continuous, unranked land development from a verified opening.

Time advances only when the second portion of an OS hands off. The stage
receipt commits to the closed balances before any next-turn election.
"""
from copy import deepcopy
from fractions import Fraction

from . import calendar, initial, operations as ops, victory, weather
from .kernel import SIDES, canonical, digest, integer, require, token

name = "BD/campaign-v1"
_PHASES = {"I":("INITIATIVE",),"III.A":("FIRST",),"III.B":("F",),"III.F":("F",),
           "III.G.1":("G",),"REACT":("G",),"III.G.3.f":("G",),"III.G.4":("G4",),
           "REPEAT":("G","G4"),"HANDOFF":("G","G4")}


def _event(s):
    require(s["terminal"] is not None and s["terminal_event"] is None, "BD_SINGLE_TERMINAL")
    s["terminal_event"] = dict(version=s["actions"],at=s["date"].copy(),node=s["node"],
                               history=s["history"],result=digest(s["terminal"]))


def _begin(s):
    s.update(actions=0,completed=0,turns=0,portions=0,last=None,
             history=digest([s["profile"],s["seal"],s["link"]]),terminal_event=None)
    if s["terminal"]:
        _event(s)
    return s


def opening(*, setup, seed, receipt, spec):
    s = ops.opening(setup=setup,seed=seed,receipt=receipt,spec=spec)
    return _full(s)


def _full(s):
    c = s["config"]["spec"]
    require(s["profile"] == "DEV-CAMPAIGN" and s["date"] == [1,1] and
            set(c["ratings"]) == {str(i) for i in range(1,112)}
            and c["outcome"] is not None,"BD_CAMPAIGN")
    log = c["outcome"]["ledger"]
    victory._keys(log,"replacements withdrawals calendar complete")
    # In this closed cohort there is no calendar action to support a withdrawal.
    require(log["complete"] is True and log["withdrawals"] == [], "UNRESOLVED_BD_SCHEDULE")
    victory._production(log["replacements"])
    victory._calendar(log["calendar"])
    _begin(s)
    validate(s)
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(**s["config"])), "BD_USE_REPLAY")


def _offset(at):
    return (at[0]-1)*3+at[1]-1


def _validate(s,start,stop,*,field=False,rail=False):
    if field:
        from . import sortie
        sortie.validate(s)
    else:
        ops.validate(s,extra_nodes=("III.J",) if rail else ())
    spec,t = s["config"]["spec"],s["turn"]
    require(integer(t["portion"]) and t["portion"] <= 1 and
            type(s["participated"]) is list and all(k in SIDES for k in s["participated"])
            and s["participated"] == sorted(set(s["participated"])) and type(s["held"]) is bool,
            "BD_PORTION")
    if s["status"] == "RUNNING":
        if field:
            tactical = {"III.G.3.c":("G",),"III.G.3.d":("G",),"III.G.3.e":("G",),
                        "III.L":("G","G4")}
            require(t["phase"] in (_PHASES | tactical)[s["node"]] and not s["pending"]
                    and (s["node"] == "III.G.3.f") ==
                    bool(s["contest"] and s["contest"]["phase"] in ("ASSAULT","ROUTES","CASUALTIES")),
                    "BZ_WINDOW")
        else:
            phases = ("G","G4") if rail and s["node"]=="III.J" else _PHASES[s["node"]]
            require(t["phase"] in phases and
                    (s["node"] == "III.G.3.f") == bool(s["pending"]), "BD_WINDOW")
    if s["held"]:
        require(spec["outcome"] is not None and
                victory.occupies(spec["outcome"]["config"],ops._picture(s)), "BD_HOLD")
    for uid,vehicle in s["vehicles"].items():
        capacity = spec["counters"][uid]["ready"]
        base = spec["transport"]["lots"][uid]
        spent = Fraction(base["allowance"])-Fraction(vehicle["allowance"])
        left = (capacity[3] if capacity else 0)-spent
        require(left >= 0 and vehicle["range"] == str(left)
                and (capacity is None or s["stats"][uid]["ready"][3] == int(left)), "BD_TRANSPORT")
    require(all(integer(s.get(k)) for k in ("completed","turns","actions","portions"))
            and calendar._date(s["date"]) and start <= s["date"] <= stop, "BD_CLOCK")
    count = s["completed"]
    elapsed = _offset(s["date"])-_offset(start)
    final_here = s["status"] != "RUNNING" and s["last"] is not None and s["last"]["at"] == s["date"]
    require(count == elapsed+int(final_here) and s["turns"] == (count+start[1]-1)//3
            and s["portions"] == count*2 + s["turn"]["portion"]
            and s["actions"] >= s["portions"], "BD_LEDGER")
    if count == 0:
        require(s["last"] is None and s["history"] == digest(
            [s["profile"],s["seal"],s["link"]]),"BD_GENESIS")
    else:
        r = s["last"]
        require(type(r) is dict and r.keys() == {"at","previous","first","holder","completed",
                "carry","held","conditions","participated"} and initial._hash(r["carry"])
                and initial._hash(r["previous"]) and integer(r["completed"],1)
                and type(r["held"]) is bool and calendar._date(r["at"]) and
                _offset(r["at"]) == _offset(start)+count-1 and r["first"] in SIDES
                and r["holder"] in SIDES and r["completed"] == count
                and s["history"] == digest(r), "BD_RECEIPT")
        seen,sky = r["participated"],r["conditions"]
        require(type(seen) is list and all(k in SIDES for k in seen) and seen == sorted(set(seen))
                and type(sky) is dict and sky.keys() == {"date","season","weather","area","mode"}
                and calendar._date(sky["date"]) and sky["date"] == r["at"]
                and sky["weather"] in weather.WEATHER and token(sky["season"])
                and token(sky["area"]) and set(sky["area"]) <= set(weather.SECTIONS)
                and sky["mode"] in ("DEV_ROW","AGREED"), "BD_CONTEXT")
        if s["profile"] == "DEV-CAMPAIGN" and r["at"][0] == s["date"][0]:
            require(r["holder"] == t["winner"],"BD_HOLDER")
        if count == 1:
            require(r["previous"] == digest([s["profile"],s["seal"],s["link"]]), "BD_PARENT")
        if s["node"] in ("I","III.A","III.B") or final_here:
            require(_carry(s) == r["carry"], "BD_CARRY")
    if s["terminal"] is not None:
        end = s["terminal"]
        require(s["profile"] == "DEV-CAMPAIGN" and end["at"] == s["date"] and end["strict"] is False
                and (end["reason"] == "AUTOMATIC" or end["reason"] == "NORMAL"
                     and s["date"] == stop and final_here) and canonical(s["terminal_event"]) ==
                canonical(dict(version=s["actions"],at=s["date"],node=s["node"],
                               history=s["history"],result=digest(end))),"BD_TERMINAL")
    else:
        require(s["terminal_event"] is None, "BD_NO_RESULT")


def validate(s):
    require(type(s) is dict and s.get("profile") == "DEV-CAMPAIGN" and
            s.get("status") in ("RUNNING","TERMINAL","BLOCKED"),"BD_PROFILE")
    _validate(s,[1,1],[111,3])


observe = ops.observe


def choices(s,actor):
    for op,args in ops.choices(s,actor):
        if op in ("MARCH","REACT") and len(args[1]) > 1 and actor == "AX":
            cfg = s["config"]["spec"]["outcome"]["config"]
            if s["date"][0] >= cfg["rules"]["first"]:
                live = ops._picture(s)
                for destination,_ in args[1][:-1]:
                    live[args[0]]["site"] = destination
                    # A route cannot pass through the first automatic ending
                    # and then reconnect to supply on a later hex.
                    if victory.check(cfg,live,s["date"],held=False,turn_end=False):
                        break
                else:
                    yield op,args
                continue
        yield op,args


def _carry(s):
    # Capture material state without embedding a replay prefix in each event.
    fields = ("positions","stats","parked","vehicles","broken","sites","engaged","pairs","losses")
    if "field_history" in s:
        fields += ("contact","stores","custody","field_history")
    if "detention" in s:
        fields += ("watch","interned","booked","camps","subsistence","meals")
    if "rail_history" in s:
        fields += ("rail_history","origins")
    return digest([s[k] for k in fields] + [s["turn"]["units"]])


def _close(s,first,holder):
    require(not s["journeys"] and not s["pending"] and not s["responsible"]
            and not s["turn"]["reserve"] and all(u["spent"] == "0" for u in s["turn"]["units"].values()),
            "BD_PENDING")
    s["completed"] += 1
    s["turns"] += int(s["date"][1]==3)
    s["last"] = dict(at=s["date"].copy(),previous=s["history"],first=first,holder=holder,
                     completed=s["completed"],carry=_carry(s),held=s["held"],
                     conditions=deepcopy(s["conditions"]),participated=sorted(s["participated"]))
    s["history"] = digest(s["last"])


def _clear(s):
    s.update(weather={},conditions=None,participated=[],battle=None,status="RUNNING")


def _next(s):
    gt,os = s["date"]
    if os == 3:
        ops.probe(s,end=True)
        if s["terminal"]:
            if s["terminal"]["reason"] == "NORMAL":
                ops._go(s,"LIMIT","LIMIT")
            return
        require(gt < 111, "UNRESOLVED_BD_FINAL")
    _clear(s)
    if os == 3:
        s["date"] = [gt+1,1]
        s["turn"] = ops._turn(s["config"]["spec"],s["turn"]["units"],gt+1,1,"")
        ops._go(s,"I","NEXT")
        ops.probe(s,reset=True)
    else:
        s["date"] = [gt,os+1]
        ops._go(s,"III.A","NEXT")
    require(_carry(s) == s["last"]["carry"], "BD_CARRY")


def _execute(s,actor,op,args,roll,between,*,settle=None):
    first,holder = s["turn"]["first"],s["turn"]["winner"]
    s["actions"] += 1
    ops.apply(s,actor,op,args,roll)
    if op == "HANDOFF":
        s["portions"] += 1
    if s["status"] == "OS_COMPLETE":
        require(op == "HANDOFF" and first != actor, "BD_HANDOFF")
        if settle is not None:
            settle(s)
        _close(s,first,holder)
        try:
            between(s)
        except ValueError as exc:
            if not str(exc).startswith("UNRESOLVED_"):
                raise
            s.update(status="BLOCKED",reason=str(exc))
    if s["terminal"] is not None:
        _event(s)


def apply(s,actor,op,args,roll):
    _execute(s,actor,op,args,roll,_next)
