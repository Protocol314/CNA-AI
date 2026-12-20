"""AS. Crew and anchor-site checks for Land §§23-24.

The host identifies qualified engineering HQs and specialist counters. A
footprint is a maximum including the anchor. The host verifies neighboring
hexes, project conflicts, site caps, activity, time, weather and supplies.
"""
from .kernel import SIDES, integer, require, token


_PROJECTS = ("mine", "dummy", "fort", "road", "rail", "facility", "dismantle", "dump")
_TERRAIN = ("clear", "gravel", "sand", "salt", "vegetation", "rough", "mountain",
            "delta", "desert", "city", "swamp", "village", "town")
_SEGMENT = ("none", "gap", "damaged", "intact")
_ENGINEERS = ("engineer", "hq")


def _validate(site, rules):
    require(type(rules) is dict and all(integer(rules.get(k), 1)
            for k in ("infantry", "road_span", "rail_span", "rail_team", "fort_limit"))
            and rules["rail_team"] > 1 and type(rules.get("durations")) is dict
            and all(token(k) and integer(v, 1) for k, v in rules["durations"].items()),
            "AS_RULES")
    require(type(site) is dict and token(site.get("at")) and site.get("terrain") in _TERRAIN
            and "control" in site and site["control"] in (None, *SIDES)
            and site.get("occupied") in (None, *SIDES)
            and all(type(site.get(k)) is bool for k in ("mine", "railhead", "facility", "dump"))
            and all(type(site.get(k, False)) is bool for k in
                    ("village", "facility_major", "facility_damaged", "city_restored"))
            and all(site.get(k) in _SEGMENT for k in ("road", "rail"))
            and integer(site.get("fort")) and integer(site.get("fort_original", 0)), "AS_SITE")
    require(site["facility"] or not (site.get("facility_major") or site.get("facility_damaged")),
            "AS_FACILITY_STATE")


def _roster(crew, site, kind):
    require(type(crew) is dict and crew, "AS_CREW")
    sides = set()
    for uid, unit in crew.items():
        require(token(uid) and type(unit) is dict and unit.get("side") in SIDES
                and unit.get("at") == site["at"] and integer(unit.get("steps"), 1)
                and unit.get("role") in (*_ENGINEERS, "infantry", "road", "rail")
                and unit.get("level") in ("battalion", "company", "hq")
                and (unit["level"] == "hq") == (unit["role"] == "hq"), "AS_UNIT")
        if unit["role"] in ("rail", "road"):
            require(unit["side"] == "CW" and unit["role"] == kind, "ILLEGAL_AS_SPECIALTY")
        sides.add(unit["side"])
    require(len(sides) == 1, "AS_SIDE")
    side = sides.pop()
    require(site.get("occupied") in (None, side), "ILLEGAL_AS_OCCUPATION")
    return list(crew.values()), site["control"] not in (None, side)


def _fort(team, site, rules, hostile):
    infantry = [u for u in team if u["role"] == "infantry"]
    require(len(team) == 2 and len(infantry) == 1 and infantry[0]["level"] == "battalion"
            and infantry[0]["steps"] >= rules["infantry"], "ILLEGAL_AS_FORT_TEAM")
    # A restored level can be rebuilt under hostile control. A standing
    # major city cannot acquire additional levels above the original cap.
    if site.get("fort_original", 0) > site["fort"]:
        require(site["terrain"] == "city" or site["fort"] < rules["fort_limit"],
                "ILLEGAL_AS_FORT_LIMIT")
    else:
        require(not hostile and site["fort"] < rules["fort_limit"]
                and site["terrain"] not in ("mountain", "salt", "desert", "city", "delta"),
                "ILLEGAL_AS_NEW_FORT")


def _road(team, rules):
    infantry = [u for u in team if u["role"] == "infantry"]
    others = [u for u in team if u["role"] != "infantry"]
    require(len(infantry) <= 1 and len(others) <= 1
            and (not infantry or infantry[0]["steps"] >= rules["infantry"]),
            "ILLEGAL_AS_ROAD_TEAM")
    if not others:
        require(infantry[0]["level"] == "battalion", "ILLEGAL_AS_ROAD_INFANTRY")
        return 1
    if others[0]["level"] == "battalion":
        require(not infantry, "ILLEGAL_AS_ROAD_TEAM")
        return rules["road_span"]
    require(not infantry or infantry[0]["level"] == "battalion",
            "UNRESOLVED_AS_ROAD_INFANTRY_LEVEL")
    return rules["road_span"] if infantry else 1


def _rail(team, site, rules):
    if site["rail"] == "gap":
        # The specific construction rule treats each railway specialist
        # as a company. The host certifies direction and no skipped hex.
        require(site["railhead"] and len(team) in (1, rules["rail_team"])
                and all(u["role"] == "rail" and u["level"] == "company" for u in team),
                "ILLEGAL_AS_RAIL_BUILD")
        return ("rail" if len(team) == 1 else "rail_joint"), 1
    u = team[0]
    if site["rail"] == "damaged" and u["role"] == "hq" and u["side"] == "AX":
        raise ValueError("UNRESOLVED_AS_RAIL_HQ")
    require(site["rail"] == "damaged" and len(team) == 1
            and (u["role"] == "engineer" or (u["role"] == "rail" and u["level"] == "company")
                 or (u["side"] == "CW" and u["role"] == "hq")), "ILLEGAL_AS_RAIL_REPAIR")
    return "rail_repair", rules["rail_span"]


def _facility(site, kind, hostile):
    if kind == "dismantle":
        require(site["facility"] and not site.get("facility_major"), "ILLEGAL_AS_DISMANTLE")
        return kind
    if site["facility"]:
        require(site.get("facility_damaged"), "ILLEGAL_AS_EXISTING_FACILITY")
        require(site.get("facility_major"), "UNRESOLVED_AS_TEMPORARY_REPAIR")
        require(site["terrain"] == "city" and site.get("city_restored"), "ILLEGAL_AS_CITY_REPAIR")
        return "facility_repair"
    require(not hostile and (site["terrain"] in ("city", "village", "town") or site.get("village")),
            "ILLEGAL_AS_FACILITY_SITE")
    return kind


def authorize(crew, site, kind, rules):
    """Quote one qualifying project without reserving resources or advancing time."""
    require(kind in _PROJECTS, "UNRESOLVED_AS_PROJECT")
    _validate(site, rules)
    team, hostile = _roster(crew, site, kind)
    single = len(team) == 1 and team[0]["role"] in _ENGINEERS
    period, footprint = kind, 1
    if kind in ("mine", "dummy"):
        # The construction chart and prose disagree about these surfaces.
        require(site["terrain"] not in ("rough", "salt"), "UNRESOLVED_AS_MINE_TERRAIN")
        require(single and (team[0]["role"] != "hq" or team[0]["side"] == "CW")
                and not hostile and not site["mine"]
                and site["terrain"] in ("clear", "sand", "gravel"),
                "ILLEGAL_AS_MINE")
    elif kind == "fort":
        _fort(team, site, rules, hostile)
    elif kind == "road":
        require(not hostile and site["road"] in ("gap", "damaged"), "ILLEGAL_AS_ROAD")
        footprint = _road(team, rules)
    elif kind == "rail":
        require(not hostile, "ILLEGAL_AS_RAIL")
        period, footprint = _rail(team, site, rules)
    elif kind in ("facility", "dismantle"):
        require(single, "ILLEGAL_AS_FACILITY_TEAM")
        period = _facility(site, kind, hostile)
    else:
        # Eligibility only. Timing a CP-consuming dump order is external.
        require(not hostile and not site["dump"] and len(team) == 1, "ILLEGAL_AS_DUMP")
    require(period in rules["durations"], "UNRESOLVED_AS_DURATION")
    return dict(duration=rules["durations"][period], footprint=footprint)
