"""AZ. Short scenario calendar and candidate IDs only, §§59-63.

Input readings and edition checks are owned by the host. Abstract variants
have distinct identifiers. Selecting one does not run air or logistics.
"""
from copy import deepcopy
import re
from .calendar import _date
from .kernel import SIDES, canonical, digest, integer, require, token

MODES = ("LAND", "LAND_AIR", "LAND_LOGISTICS", "COMBINED")
CASES = ("60.22", "60.23", "61.2", "62.2", "63.91", "63.92")
_INPUT = ("case", "start", "ends", "calendar", "holder", "through", "mode", "select", "roll", "later")


def _offset(date):
    return (date[0]-1)*3 + date[1]-1


def window(case, start, ends, calendar, holder, through, *,
           mode="LAND", select="", roll=False, later="NORMAL"):
    """Compile inclusive limits. A conflicted reading requires a named DEV branch."""
    require(token(case) and (case in CASES or re.fullmatch("[a-z]+(-[a-z]+)*", case))
            and mode in MODES
            and type(roll) is bool and select in ("", "CALENDAR", "TEXT")
            and later in ("NORMAL", "ROLL"), "AZ_SHORT")
    require(_date(start) and type(ends) is list and ends and all(_date(d) and start <= d for d in ends)
            and len({tuple(d) for d in ends}) == len(ends), "AZ_TEXT")
    require(type(calendar) is list and len(calendar) == 2 and all(map(_date, calendar))
            and calendar[0] == start <= calendar[1], "UNRESOLVED_AZ_CALENDAR")
    conflict = ends != [calendar[1]]
    require((not conflict and not select) or (conflict and
            (select == "CALENDAR" or select == "TEXT" and len(ends) == 1)), "UNRESOLVED_AZ_END")
    stop = calendar[1] if select == "CALENDAR" else ends[0]
    require(not (start == [1,1] and stop == [111,3]), "AZ_CAMPAIGN")
    require(holder in ("AX", "CW", "AX?", "CW?") and _date(through) and start <= through <= stop
            and (not holder.endswith("?") or through == start)
            and (holder.endswith("?") or not roll), "AZ_INITIATIVE")
    row = dict(case=case, start=start, ends=ends, calendar=calendar, holder=holder,
               through=through, select=select, roll=roll, mode=mode, conflict=conflict, later=later,
               stop=stop, length=_offset(stop)-_offset(start)+1,
               profile="DEV-SHORT", ranked=False, strict=False)
    return deepcopy(row) | dict(seal=digest(row))


def validate(w):
    require(type(w) is dict and set(_INPUT) <= w.keys()
            and canonical(w) == canonical(window(**{k:w[k] for k in _INPUT})), "AZ_WINDOW")


def at(w, index):
    """This is a query. NORMAL and ROLL defer initiative to the engine."""
    validate(w)
    require(integer(index) and index < w["length"], "AZ_CLOCK")
    gt, os = divmod(_offset(w["start"])+index, 3)
    date = [gt+1, os+1]
    initiative = w["later"]
    if date <= w["through"]:
        initiative = "ROLL" if w["roll"] else w["holder"].removesuffix("?")
    return dict(date=date, initiative=initiative, final=date == w["stop"])


def check_ids(w, entries):
    """An AX first-entry date is not a deployment order or evidence of survival."""
    validate(w)
    require(type(entries) is list and entries, "AZ_IDS")
    verdict, faces = {}, set()
    for r in entries:
        require(type(r) is dict and set(r) == {"id","side","physical","hold","activated","at"}
                and token(r["id"]) and token(r["physical"]) and r["side"] in SIDES
                and r["activated"] is False and type(r["hold"]) is list and all(map(token, r["hold"]))
                and (r["at"] is None or _date(r["at"])), "AZ_ID")
        require(r["id"] not in verdict and r["physical"] not in faces, "AZ_ID_COLLISION")
        faces.add(r["physical"])
        verdict[r["id"]] = ("HOLD" if r["hold"] or not r["at"]
                            else "FUTURE" if r["at"] > w["start"] else "CANDIDATE")
    return verdict
