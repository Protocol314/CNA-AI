"""AP. Commonwealth morale training and both sides' replacement instruction.

The host calls advance once per Operations Stage, after CP are known and
presence for that stage is confirmed. Capacity and later absorption remain
external. DEV rulings preserve credit across interruptions, treat instructor
activity as interrupting, and allow uncrating gun points without a teacher.
"""
from copy import deepcopy
from math import gcd
import re

from .kernel import SIDES, integer, require, token


_POINTS = ("infantry", "tank", "gun", "recon")
_KINDS = _POINTS + ("hq", "engineer")
_LEVELS = ("division", "brigade", "battalion", "company")


def _record(key, row):
    require(token(key) and type(row) is dict and row.get("side") in SIDES
            and token(row.get("at")) and integer(row.get("progress")), "AP_RECORD")
    spent = row.get("spent")
    require(token(spent) and re.fullmatch(r"(0|[1-9][0-9]*)(/[1-9][0-9]*)?", spent),
            "AP_SPENT")
    if "/" in spent:
        num, den = map(int, spent.split("/"))
        require(den > 1 and gcd(num, den) == 1, "AP_SPENT")


def validate(units, points, rules):
    """Check unambiguous IDs, exact CP records and distinct progress domains."""
    require(type(rules) is dict and integer(rules.get("morale_period"), 1), "AP_PERIOD")
    schools, periods = rules.get("schools"), rules.get("periods")
    require(type(schools) is dict and set(schools) == set(SIDES), "AP_SCHOOLS")
    for places in schools.values():
        require(type(places) is list and all(token(h) for h in places)
                and len(places) == len(set(places)), "AP_SCHOOLS")
    require(type(periods) is dict and set(periods) == set(_POINTS)
            and all(integer(n, 1) for n in periods.values()), "AP_PERIODS")
    ratio = rules.get("instructor_ratio")
    require(type(ratio) is list and len(ratio) == 2 and all(integer(n, 1) for n in ratio)
            and ratio[0] <= ratio[1], "AP_RATIO")
    require(type(units) is dict and type(points) is dict
            and units.keys().isdisjoint(points), "AP_ROSTER")
    for key, u in units.items():
        _record(key, u)
        require(u.get("kind") in _KINDS and u.get("level") in _LEVELS
                and integer(u.get("steps")) and integer(u.get("maximum"), 1)
                and u["steps"] <= u["maximum"]
                and all(type(u.get(k, False)) is bool for k in ("combat", "has_tanks")),
                "AP_UNIT")
        require(type(u.get("base")) is int and type(u.get("ceiling")) is int
                and u["base"] <= u["ceiling"] and u["progress"] < rules["morale_period"]
                and (u["base"] < u["ceiling"] or not u["progress"]), "AP_MORALE")
    for key, p in points.items():
        _record(key, p)
        require(p.get("kind") in _POINTS and integer(p.get("count"), 1)
                and type(p.get("trained")) is bool, "AP_POOL")
        period = periods[p["kind"]]
        require(p["progress"] <= period and p["trained"] == (p["progress"] == period),
                "AP_PROGRESS")


def _teacher(student, replacement, teacher, rules):
    if teacher is None:
        require(replacement and student["kind"] == "gun", "AP_INSTRUCTOR_REQUIRED")
        return
    require(teacher["at"] == student["at"] and teacher["side"] == student["side"]
            and teacher["level"] == "battalion" and teacher["kind"] != "hq"
            and teacher.get("combat", teacher["kind"] in ("infantry", "tank", "recon"))
            and teacher["base"] == teacher["ceiling"], "AP_INSTRUCTOR")
    num, den = rules["instructor_ratio"]
    require(teacher["steps"] * den >= teacher["maximum"] * num, "AP_STRENGTH")
    if student["kind"] == "tank" or (not replacement and student.get("has_tanks")):
        require(teacher["kind"] == "tank", "AP_TANK_INSTRUCTOR")
    elif (not replacement and student["kind"] == "infantry"
          and student["level"] in ("division", "brigade")):
        require(teacher["kind"] == "infantry", "AP_INFANTRY_INSTRUCTOR")


def advance(units, points, rules, enrollment):
    """Apply one simultaneous stage, keeping instructors out of the student set."""
    validate(units, points, rules)
    require(type(enrollment) is dict and all(token(k) and (k in units or k in points)
            for k in enrollment), "AP_STUDENT")
    roster = {k: deepcopy(v) for k, v in units.items()}
    pools = {k: deepcopy(v) for k, v in points.items()}
    log = []
    for key in sorted(enrollment):
        replacement = key in pools
        student = pools[key] if replacement else roster[key]
        require(student["at"] in rules["schools"][student["side"]], "AP_LOCATION")
        if replacement:
            require(not student["trained"], "AP_ALREADY_TRAINED")
        else:
            require(student["side"] == "CW" and student["steps"] > 0
                    and student["base"] < student["ceiling"], "AP_STUDENT")
        uid = enrollment[key]
        require(uid == "" or (token(uid) and uid in units and uid not in enrollment),
                "AP_INSTRUCTOR_ID")
        teacher = units.get(uid)
        _teacher(student, replacement, teacher, rules)
        if student["spent"] != "0" or (teacher and teacher["spent"] != "0"):
            status = "INTERRUPTED"
        else:
            student["progress"] += 1
            status = "PROGRESS"
            if replacement:
                if student["progress"] == rules["periods"][student["kind"]]:
                    student["trained"] = True
                    status = "TRAINED"
            elif student["progress"] == rules["morale_period"]:
                student["base"] += 1
                student["progress"] = 0
                status = "IMPROVED"
        log.append(dict(student=key, instructor=uid, progress=student["progress"],
                        category="REPLACEMENT" if replacement else "MORALE", status=status,
                        base=None if replacement else student["base"],
                        trained=student["trained"] if replacement else None))
    validate(roster, pools, rules)
    return roster, pools, log
