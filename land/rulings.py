"""AY. Reconcile ordered rolls, private amendments and DEV command previews.

The inventory is supplied by the host and must be anchored independently.
No preview writes a correction into an edition or lifts a strict hold.
"""
from copy import deepcopy
from itertools import product

from . import morale, special
from .kernel import SIDES, integer, token, require, canonical


def _shape(rules):
    require(type(rules) is dict and all(type(rules.get(k)) is int for k in
            ("faces", "low_row", "high_row", "forced_row", "surrender_row")),
            "AY_LIMITS")
    n, low, high = rules["faces"], rules["low_row"], rules["high_row"]
    require(2 <= n < 10 and low <= rules["forced_row"] <= rules["surrender_row"]
            < 0 < high and high-low <= 1024, "AY_LIMITS")
    return n, low, high


def join(old, primary, second, rules):
    """Check two expanded readings and every shared cell before extending AM."""
    faces, low, high = _shape(rules)
    keys = {str(k) for k in range(1, high+1)}
    require(type(primary) is dict and type(second) is dict and primary.keys() == keys
            and canonical(primary) == canonical(second), "AY_READINGS")
    require(type(old) is dict and old.keys() - keys == {str(k) for k in range(low+1, 1)},
            "AY_BASE")
    table = deepcopy(old)
    codes = [10*x+y for x, y in product(range(1, faces+1), repeat=2)]
    for label, row in primary.items():
        require(type(row) is list and len(row) == len(codes), "AY_ZONE")
        bands = []
        for code, pair in zip(codes, row, strict=True):
            require(type(pair) is list and len(pair) == 2 and pair[0] == code
                    and integer(pair[1]), "AY_ZONE")
            shift = pair[1]
            if label in old:
                require(morale.raw(old, int(label), list(divmod(code, 10)), faces)
                        == shift, "AY_OVERLAP")
            if bands and bands[-1][1] == shift:
                bands[-1][0] = code
            else:
                bands.append([code, shift])
        table[label] = bands
    scan(table, rules)
    return table


def _check(table, rules):
    n, low, high = _shape(rules)
    require(type(table) is dict and set(table) == {str(k) for k in range(low+1, high+1)},
            "AY_TABLE")
    for k in range(low+1, rules["surrender_row"]+1):
        require(morale.raw(table, k, [n, n], n) is None
                and all(v is not None for _, v in table[str(k)][:-1]), "UNRESOLVED_AY_RANGE")
    return n, low, high


def scan(table, rules):
    """The lowest row is automatic. Preserve other nulls as explicit or gaps."""
    n, low, high = _check(table, rules)
    gaps, explicit, numeric = [], 0, 0
    for label in range(low, high+1):
        for x, y in product(range(1, n+1), repeat=2):
            v = None if label == low else morale.raw(table, label, [x, y], n)
            if v is not None:
                numeric += 1
            elif label <= rules["surrender_row"]:
                explicit += 1
            else:
                gaps.append([label, 10*x+y])
    return dict(checked=(high-low+1)*n*n, explicit=explicit, gaps=gaps, numeric=numeric)


def adjust(table, *, camp, base, cohesion, dice, rules, command=None, preview=False):
    """Only an explicit preview may use the unapproved §17.28 clarification."""
    require(camp in SIDES and type(preview) is bool, "AY_SIDE")
    _check(table, rules)
    result = morale.adjudicate(table, base=base, cohesion=cohesion, dice=dice, rules=rules)
    bonus = 0
    if command is not None:
        require(preview, "UNRESOLVED_AY_COMMAND")
        require(camp == "AX" and type(command) is dict and
                set(command) == {"dice", "available", "stacked", "rules"}, "AY_COMMAND")
        role = special.rommel(**command, combat=True)
        if not result["surrender"]:
            bonus = role["morale"]
    return result | dict(rating=result["rating"]+bonus, bonus=bonus, preview=preview)


def links(rows, register, expected):
    """Connect P2-A land locators to their frozen P1 decisions, without propagation."""
    require(type(expected) is list and expected and all(token(k) for k in expected)
            and len(set(expected)) == len(expected), "AY_INVENTORY")

    def index(data):
        require(type(data) is list and all(type(x) is dict and token(x.get("id"))
                for x in data), "AY_DATA")
        result = {r["id"]:r for r in data}
        require(len(result) == len(data), "AY_DUPLICATES")
        return result

    by_id, archive = index(rows), index(register)
    common = {"id", "status", "strict"}
    raw = common | {"applied_private", "project_effect", "match"}
    ref = common | {"applied"}
    require(all(set(x) in (raw, raw | {"base", "decision", "index_case", "locator", "source"})
                for x in rows) and all(set(x) in (ref, ref | {"priority", "prior", "reviewed"})
                                       for x in register), "AY_PERMISSIONS")
    require(set(by_id) == set(expected) and set(by_id) <= set(archive), "AY_SET")
    private = unresolved = 0
    for key, row in by_id.items():
        entry = archive[key]
        status = entry.get("status")
        applied = status == "APPLIED_PRIVATE"
        require(status in ("APPLIED_PRIVATE", "OUT_OF_SCOPE", "PROFILE_ONLY", "NO_EDIT",
                           "SUPPORTED", "SPLIT", "HOLD", "RETAIN_PROJECTED")
                and row.get("status") == status and row.get("strict") == entry.get("strict")
                == "UNRESOLVED" and row.get("applied_private") is entry.get("applied") is applied
                and row.get("project_effect") is False, "AY_DECISION")
        require(row.get("match") in ("EXACT", "SUBLABEL", "MISSING", "EXTERNAL"), "AY_MATCH")
        require(not applied or row["match"] == "EXACT", "AY_SCOPE")
        private += applied
        unresolved += row["match"] in ("MISSING", "EXTERNAL")
    return dict(land=len(rows), private=private, unmatched=unresolved)
