"""BZ. Carry the live field group through subsequent portions and game turns."""
from copy import deepcopy

from . import campaign, sortie, victory
from .kernel import SIDES, canonical, digest, integer, require

name = "BZ/field-clock-v1"
_LOGS = ("retirements","arrival_log","exchanges","patrol_log")


def _root(s):
    return digest([name,s["link"],s["patrol_pin"]])


def opening(**params):
    s = sortie.opening(**params)
    c = s["config"]["spec"]
    require(s["profile"] == "DEV-CAMPAIGN" and s["date"] == [1,1] and c["outcome"]
            and set(c["ratings"]) == {str(i) for i in range(1,112)}
            and not s["scouts"]["bombed"],"BZ_CAMPAIGN")
    log = c["outcome"]["ledger"]
    victory._keys(log,"replacements withdrawals calendar complete")
    require(log["complete"] is True and log["withdrawals"] == [],"UNRESOLVED_BZ_SCHEDULE")
    victory._production(log["replacements"])
    victory._calendar(log["calendar"])
    s.update(depot_start=deepcopy(s["stores"]),field_history=_root(s),field_last=None,
             previous_reports={side:[] for side in SIDES})
    campaign._begin(s)
    validate(s)
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(config=s["config"],sinks=s["sinks"],
                weapons=s["weapons"],scouts=s["scouts"],**s["retreat_rules"])),"BZ_INITIAL")


def validate(s):
    require(s["profile"] == "DEV-CAMPAIGN" and s["status"] in ("RUNNING","TERMINAL","BLOCKED"),
            "BZ_PROFILE")
    campaign._validate(s,[1,1],[111,3],field=True)
    n,f = s["completed"],s["field_last"]
    if n:
        require(f and s["field_history"] == digest(f) and f["at"] == s["last"]["at"]
                and f["completed"] == n and f["reports"] == digest(s["previous_reports"])
                and f["closing"] == digest(s["depot_start"])
                and (n != 1 or f["previous"] == _root(s)),"BZ_RECEIPT")
    else:
        require(f is None and s["depot_start"] == s["scouts"]["stores"] and
                s["field_history"] == _root(s),"BZ_GENESIS")
    require(s["depot_start"].keys() == s["stores"].keys() == s["scouts"]["stores"].keys() and
            all(integer(m) and m <= base for k,stock in s["depot_start"].items()
                for m,base in zip(stock,s["scouts"]["stores"][k],strict=True)),"BZ_DEPOTS")


def observe(s,actor):
    return sortie.observe(s,actor) | dict(previous_reports=s["previous_reports"][actor])


choices = sortie.choices


def _digest(s):
    prior = s["field_history"]
    s["field_last"] = dict(at=s["date"].copy(),previous=prior,completed=s["completed"]+1,
                           opening=digest(s["depot_start"]),closing=digest(s["stores"]),
                           reports=digest(s["intel"]),actions=s["actions"],
                           effects={key:digest(s[key]) for key in _LOGS})
    s["field_history"] = digest(s["field_last"])
    s["previous_reports"] = s["intel"]
    s["depot_start"] = deepcopy(s["stores"])
    s["intel"] = {side:[] for side in SIDES}
    for key in _LOGS:
        s[key] = []
    s.update(repeat_eligible=[],response_vacated=[],vacated=[])


def apply(s,actor,op,args,roll):
    first,holder = s["turn"]["first"],s["turn"]["winner"]
    s["actions"] += 1
    if op == "HANDOFF" and s["custody"] and "detention" not in s:
        s.update(via=[],status="BLOCKED",reason="UNRESOLVED_BZ_CUSTODY")
        return
    sortie.apply(s,actor,op,args,roll)
    if op == "HANDOFF" and s["status"] != "BLOCKED":
        s["portions"] += 1
    if s["status"] == "OS_COMPLETE":
        require(op == "HANDOFF" and first != actor and not s["contest"] and not s["patrolling"]
                and not s["allocation"] and not s["retiring"] and not s["withdrawal"],"BZ_PENDING")
        if "detention" in s:
            from .patrol_posts import close_posts
            close_posts(s)
        _digest(s)
        campaign._close(s,first,holder)
        try:
            campaign._next(s)
        except ValueError as exc:
            if not str(exc).startswith("UNRESOLVED_"):
                raise
            s.update(status="BLOCKED",reason=str(exc))
    if s["terminal"] is not None:
        campaign._event(s)
