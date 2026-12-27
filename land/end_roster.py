"""CN. Reconcile the closed development cohort before normal scoring (§64.7).

The supplied ground roster is a separate host claim. This audit assumes no
unmodelled removals, pre-existing automatic victory or additional CW units.
Cohort completeness is not a finding about historical unit positions.
"""
from copy import deepcopy
import re

from . import absence, availability, victory
from .kernel import digest, require, token

_FIELDS = {"book","changes","proof","calendar","config","held","orders","production","units"}
_END = [111,3]


def _intervals(windows,policy,events):
    returns = {e["id"]:e["prior"] for e in events if e["kind"]=="return"}
    rows = []
    for k,window in sorted(windows.items()):
        history = window.schedule if policy == "SCHEDULE" else window.note
        opened = None
        for tick,status,source in history[1:]:
            when = [tick//3+1,tick%3+1]
            if status == "PRESENT":
                # The window carries the return event's identity. CK has already
                # verified its per-counter receipt against the compiled plan.
                require(opened is not None and opened["event"] in returns.get(source,())
                        and not opened["lost"],
                        "CN_LINK")
                opened["back"] = when
                opened = None
            else:
                require(status in ("AWAY","LOST") and opened is None,"UNRESOLVED_CN_TIMING")
                opened = dict(id=k,event=source,start=when,back=None,lost=status == "LOST")
                rows.append(opened)
    if policy == "NOTE":
        # One subgroup may leave on another day under the note. Distinguish
        # hypothetical batches, preserving the real identifiers in the input.
        for row in rows:
            row["event"] = digest([row["event"],row["start"]])
    return rows


def _roster(v,windows):
    groups = {key:[] for key in ("PRESENT","AWAY","LOST","HELD")}
    for k,window in sorted(windows.items()):
        status = window.at(_END)
        require(status in groups,"UNRESOLVED_CN_STATE")
        groups[status].append(k)
    volunteers = set()
    for order in v["orders"]:
        require(type(order) is dict and token(order.get("id")) and "scheduled" not in order
                and "back" in order,"CN_ORDER")
        k = order["id"]
        require(k in windows and k not in groups["HELD"],"CN_SUBJECT")
        if order["back"] is None:
            volunteers.add(k)
    expected = set(groups["PRESENT"])-volunteers
    require({k for k,u in v["units"].items() if u["side"]=="CW"} == expected and
            all(u["kind"] in ("combat","support") and (u["side"]=="CW" or k not in windows)
                for k,u in v["units"].items()),"CN_ROSTER")
    return dict(present=sorted(expected),remaining=groups["AWAY"],lost=groups["LOST"],
                excluded=groups["HELD"],volunteers=sorted(volunteers))


def _case(v,windows,policy,roster,automatic):
    mandatory = _intervals(windows,policy,v["book"]["events"])
    data = dict(roster=roster,mandatory=mandatory,complete=True,
                **{k:v[k] for k in ("proof","orders","calendar","config","units")})
    try:
        absence._join(data,v["orders"])
    except ValueError as exc:
        if str(exc) not in ("BR_OVERLAP","UNRESOLVED_BR_COOLDOWN"):
            raise
        return dict(blocked=str(exc))
    if automatic is not None:
        return dict(automatic=deepcopy(automatic))
    if "production" not in v:
        return dict(checked=True)
    data["production"] = v["production"]
    result = absence.project(data,expected=digest(data),policy="COMMON")
    return {k:result[k] for k in ("elapsed","whole","common")}


def _prepare(v,expected,fields):
    require(digest(v) == expected,"CN_MANIFEST")
    require(type(v) is dict and set(v) == fields and token(v["proof"])
            and re.fullmatch("[0-9a-f]{64}",v["proof"]) and type(v["orders"]) is list,"CN_INPUT")
    dates = v["calendar"]
    victory._calendar(dates)
    require(dates and all(w<=4 for _,w in dates),"CN_CALENDAR")
    source = dict(book=v["book"],changes=v["changes"])
    windows = availability.compare(source,expected=digest(source))
    occupied,_ = victory._roster(v["config"],v["units"])
    require(type(v["held"]) is bool and (not v["held"] or occupied),"CN_LATCH")
    result = _roster(v,windows)
    roster = {k:dict(first=u["first"],physical=u["faces"])
              for k,u in v["book"]["units"].items() if not u["hold"]}
    # Validate the voluntary records even when a location triggers an automatic win.
    claims = [dict(o,scheduled=False) for o in v["orders"]]
    victory._withdraw(v["config"],dict(calendar=dates,withdrawals=claims),v["units"])
    return result,windows,roster


def census(v, *, expected):
    """Check terminal identities and absence intervals even without accounts."""
    result,windows,roster = _prepare(v,expected,_FIELDS-{"production"})
    for policy in ("SCHEDULE","NOTE"):
        result[policy] = _case(v,windows,policy,roster,None)
    return dict(result,common=None,approved=False,manifest=expected)


def compare(v, *, expected):
    result,windows,roster = _prepare(v,expected,_FIELDS)
    automatic = victory.automatic(v["config"],v["units"],_END,held=v["held"],turn_end=True)
    for policy in ("SCHEDULE","NOTE"):
        result[policy] = _case(v,windows,policy,roster,automatic)
    a,b = result["SCHEDULE"],result["NOTE"]
    field = "automatic" if automatic is not None else "common"
    common = a.get(field) if not result["excluded"] and a.get(field)==b.get(field) else None
    return dict(result,common=deepcopy(common),approved=False,manifest=expected)
