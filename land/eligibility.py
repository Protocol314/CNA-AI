"""AX. Bounded DEV checks for assignment dates and assault qualifications.

The host authenticates the two historical assignment records, time-specific
capacity tables, actual attachment evidence and exact special counter IDs.
These projections cannot authorize a source change, a relationship ending,
a division downgrade, or promotion to the strict profile.
"""
from . import hierarchy, organization
from .kernel import integer, require, token


def _stamp(value, *, probe=False):
    require(type(value) is list and len(value) in ((2, 3) if probe else (2,))
            and all(integer(n, 1) for n in value) and value[0] <= 111 and value[1] <= 3,
            "AX_DATE")
    return tuple(value[:2])


def _live(units):
    """This view takes a current roster. Unknown attachments are not vacancies."""
    hierarchy.validate(units)
    for u in units.values():
        require(u.get("alive", True) is True and integer(u.get("steps", 1), 1)
                and all(u.get(k, False) is False for k in
                        ("withdrawn", "lost", "eliminated", "attached_unknown")),
                "UNRESOLVED_AX_ROSTER")


def _exceptions(units, rows, now):
    require(type(rows) is list and len(rows) == 2, "UNRESOLVED_H03_PAIR")
    subjects, parents, ids, starts = set(), set(), set(), set()
    for row in rows:
        require(type(row) is dict and row.get("rule") == "D07" and row.get("hold") == "H03"
                and row.get("kind") == "ASSIGNMENT" and row.get("applied") is False
                and "until" in row and row["until"] is None
                and all(token(row.get(k)) for k in ("id", "subject", "parent")),
                "UNRESOLVED_H03_RECORD")
        start = _stamp(row.get("at"))
        child, parent = row["subject"], row["parent"]
        require(start <= now and child in units and parent in units
                and units[child]["side"] == "CW" and units[child]["assigned"] == parent,
                "UNRESOLVED_H03_CONTINUITY")
        subjects.add(child)
        parents.add(parent)
        starts.add(start)
        ids.add(row["id"])
    require(len(subjects) == len(ids) == 2 and len(parents) == len(starts) == 1,
            "UNRESOLVED_H03_PAIR")


def capacity(units, caps_before, caps_after, at, boundary, exceptions, *,
             assumption=None, substitutes=None):
    """Check one actual roster, requiring a named hypothesis inside the window."""
    _live(units)
    now = _stamp(at, probe=True)
    require(type(boundary) is list and len(boundary) == 2, "AX_BOUNDARY")
    start, end = map(_stamp, boundary)
    require(start <= end and assumption in (None, "BEFORE", "AFTER"), "AX_PERIOD")
    _exceptions(units, exceptions, now)
    if start <= now <= end:
        require(assumption is not None, "UNRESOLVED_H03_TRANSITION")
        period = assumption
    else:
        period = "BEFORE" if now < start else "AFTER"
        require(assumption in (None, period), "UNRESOLVED_H03_OVERRIDE")
    caps = caps_before if period == "BEFORE" else caps_after
    require(type(caps) is dict and caps.keys() == units.keys()
            and all(type(c) is dict and {"slots","total","extra"} <= c.keys()
                    for c in caps.values()) and all(token(u.get("kind")) for u in units.values()),
            "AX_CAPACITY")
    counts = organization.capacity(units, caps, [] if substitutes is None else substitutes)
    return dict(period=period, counts=counts, assumption=assumption, approved=False,
                holds=["H03"], strict="UNRESOLVED")


def qualify(units, division, *, exception=None, assumption=None):
    """Return direct brigade identities only. Neither assignment nor a symbol suffices."""
    _live(units)
    require(token(division) and division in units and units[division]["level"] == "division",
            "AX_DIVISION")
    require(units[division].get("shell", False) is False, "UNRESOLVED_H06_DIVISION")
    require(assumption in (None, "D20"), "UNRESOLVED_H06_ASSUMPTION")
    if exception is not None:
        require(type(exception) is dict and len(exception) == 2
                and all(token(k) and token(v) for k,v in exception.items()),
                "UNRESOLVED_H06_PAIR")
    assigned = sorted(uid for uid,u in units.items() if u["assigned"] == division)
    attached = sorted(uid for uid,u in units.items() if u["attached"] == division)
    brigades = []
    for uid in attached:
        u = units[uid]
        special = u.get("special", "")
        if u["level"] != "brigade":
            require(special == "", "UNRESOLVED_H06_LEVEL")
            continue
        require(type(u.get("hq")) is bool and u.get("shell") is False,
                "UNRESOLVED_H06_COUNTER")
        if special != "" or (exception is not None and uid in exception):
            require(assumption == "D20" and exception is not None and token(special)
                    and exception.get(uid) == special and u["side"] == "AX" and not u["hq"],
                    "UNRESOLVED_H06_SPECIAL")
        else:
            require(u["hq"], "UNRESOLVED_H06_NO_HQ")
        brigades.append(uid)
    return dict(assigned=assigned, attached=attached, brigades=brigades,
                assumption=assumption, approved=False, holds=["H06"], strict="UNRESOLVED")


def morale_source(units, key):
    """§17.1. Return the identity whose current basic morale the host must read."""
    _live(units)
    require(token(key) and key in units, "AX_MORALE_UNIT")
    while units[key]["level"] in ("battalion", "brigade"):
        u = units[key]
        independent = u.get("independent", False)
        require(type(independent) is bool and not (independent and u["attached"] is not None),
                "UNRESOLVED_H06_MORALE")
        parent = u["attached"] or u["assigned"]
        if independent or parent is None:
            break
        # hierarchy.validate requires a strictly higher rank at every step.
        key = parent
    return key
