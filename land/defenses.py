"""AT. Signed attack-column adjustments on the host's resolved combat sites.

The host supplies the effective table, major-city eligibility, and a single
boolean for eligible attached, unpinned assault engineers. No marker identities
are returned. The caller retains control of observations and disclosure.
"""
from copy import deepcopy

from .kernel import SIDES, integer, require, token


def _check(site):
    require(type(site) is dict and integer(site.get("fort"))
            and all(type(site.get(k)) is bool for k in ("mine", "decoy", "city"))
            and all(type(site.get(k, False)) is bool for k in ("known", "armor"))
            and ("at" not in site or token(site["at"])), "AT_SITE")
    require("mine_owner" in site and site["mine_owner"] in (None, *SIDES)
            and (site["mine_owner"] is not None) == site["mine"]
            and (not site["decoy"] or site["mine"]), "AT_MARKER")


def effects(site, origins, active, rules, *, engineer=False):
    """Apply the minefield adjustment only once across all assault origins."""
    require(type(origins) is list and origins and active in SIDES
            and type(engineer) is bool, "AT_ASSAULT")
    require(type(rules) is dict and type(rules.get("fort")) is dict
            and all(integer(rules.get(k), 1)
                    for k in ("pin_level", "fort_limit", "mine", "engineer")), "AT_RULES")
    disputed = rules.get("unknown_close", [])
    require(type(disputed) is list and all(integer(n, 1) for n in disputed)
            and len(disputed) == len(set(disputed)), "AT_DISPUTES")
    seen, markers = set(), []
    for cell in [site, *origins]:
        _check(cell)
        if "at" in cell:
            require(cell["at"] not in seen, "AT_DUPLICATE")
            seen.add(cell["at"])
        ceiling = rules["pin_level"] if cell["city"] else rules["fort_limit"]
        require(cell["fort"] <= ceiling, "AT_LEVEL")
        if cell["mine"]:
            require(cell.get("known") is True, "UNRESOLVED_AT_MINE")
        markers.append(cell["mine"] and not cell["decoy"] and cell["mine_owner"] != active)
    target, *sources = markers
    require(target or all(sources) or not any(sources), "UNRESOLVED_AT_MIXED_ORIGINS")
    if target and not all(sources):
        # Only an explicitly selected development interpretation may use
        # the chart in the target-only gap between §8.37 and §26.26.
        require(rules.get("target_anti") is True, "UNRESOLVED_AT_TARGET_ANTI")
    level = site["fort"]
    # §15.35 and §8.37 disagree for a level marked by the host.
    require(level not in disputed, "UNRESOLVED_AT_CLOSE")
    result = dict(close=0, anti=0, barrage=0, ignore_pin=False)
    if level:
        row = rules["fort"].get(str(level))
        require(type(row) is dict and all(type(row.get(k)) is int and row[k] <= 0
                for k in ("close", "anti", "barrage")), "UNRESOLVED_AT_TABLE")
        result.update(close=row["close"], anti=row["anti"], barrage=row["barrage"])
        if not site["city"]:
            if engineer:
                result["close"] += rules["engineer"]
            if site.get("armor"):
                result["barrage"] = 0
        else:
            result["ignore_pin"] = level == rules["pin_level"]
    if target or all(sources):
        result["close"] -= rules["mine"]
        result["anti"] -= rules["mine"]
    return result


def reduce(site, kind, n):
    """Apply only already adjudicated strength losses, retaining the city marker."""
    _check(site)
    require(kind in ("barrage", "air") and integer(n) and n <= site["fort"],
            "ILLEGAL_AT_DAMAGE")
    result = deepcopy(site)
    result["fort"] -= n
    return result
