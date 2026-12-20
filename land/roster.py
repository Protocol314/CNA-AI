"""AZ. Expand a host-reviewed short land setup (§59.2) into placement domains.

The chart contains actual opening assignments, never a historical identification
printed on a counter. Sites are choices for a listed group, inherited together by
its attached descendants. The caller checks the chosen map, stack and §19 slots.
Approval covers the exact input supplied by the host for development only.
"""
from collections import defaultdict

from . import hierarchy
from .kernel import integer, require, token


_EDITS = ("less", "assigned", "detached", "attached", "consists")
_FIELDS = {"id", "sites", *_EDITS}


def _ids(items):
    require(type(items) is list and all(token(k) for k in items)
            and len(items) == len(set(items)), "AZ_DUPLICATE_OR_INVALID")
    return set(items)


def _chart(catalog):
    require(type(catalog) is dict and catalog, "UNRESOLVED_AZ_CHART")
    units = {}
    for key, row in catalog.items():
        require(type(row) is dict and row.keys() <= {"side", "level", "assigned", "limit"}
                and ("limit" not in row or integer(row["limit"])), "UNRESOLVED_AZ_UNIT")
        # Only structure is validated here. No site choice has been made.
        units[key] = dict(row, at="pending", attached=row.get("assigned"))
    hierarchy.validate(units)
    return units


def _parse(entries, units):
    require(type(entries) is list and entries, "UNRESOLVED_AZ_ENTRIES")
    edits, roots = {}, {}
    for row in entries:
        require(type(row) is dict and row.keys() <= _FIELDS and token(row.get("id"))
                and row["id"] in units, "UNRESOLVED_AZ_ENTRY")
        key = row["id"]
        require(key not in edits, "AZ_REPEAT")
        if "sites" in row:
            roots[key] = sorted(_ids(row["sites"]))
            require(roots[key], "UNRESOLVED_AZ_SITES")
        spec = edits[key] = {op: _ids(row[op]) for op in _EDITS if op in row}
        require("consists" not in spec or not spec.keys() & {"assigned", "less"},
                "AZ_CONFLICT")
        for group in spec.values():
            require(group <= units.keys() and key not in group, "AZ_REFERENCE")
    require(roots, "UNRESOLVED_AZ_SITES")
    return edits, roots


def _combine(units, edits):
    """Resolve replacements and ordinary removals before any simultaneous adds."""
    original = defaultdict(set)
    for child, unit in units.items():
        original[unit["assigned"]].add(child)
    owners, hosts, detached, displaced = {}, {}, set(), set()
    for key, spec in edits.items():
        base = original[key]
        minus, plus = spec.get("less", set()), spec.get("assigned", set())
        require(minus <= base and not plus & base, "AZ_CHART_DELTA")
        assigned = spec.get("consists", (base - minus) | plus)
        absent, visiting = spec.get("detached", set()), spec.get("attached", set())
        require(absent <= assigned and not visiting & assigned, "AZ_RELATION")
        detached.update(absent)
        for child in base - assigned:
            units[child]["assigned"] = None
        for child in assigned:
            require(child not in owners, "AZ_TWO_ASSIGNMENTS")
            owners[child] = key
        for child in visiting:
            require(child not in hosts, "AZ_TWO_ATTACHMENTS")
            hosts[child] = key
    for child, key in owners.items():
        old = units[child]["assigned"]
        if old is not None and old != key:
            displaced.add(old)
        units[child]["assigned"] = key
    for child, unit in units.items():
        parent = unit["assigned"]
        if child in hosts and parent is not None and child not in detached:
            displaced.add(parent)
        unit["attached"] = hosts.get(child, None if child in detached else parent)
    hierarchy.validate(units)
    return detached, displaced


def _relations(roster):
    edges = defaultdict(set)
    for key, unit in roster.items():
        for rel in ("assigned", "attached"):
            if unit[rel] is not None:
                edges[unit[rel]].add((rel, key))
    return edges


def _excess(edges, limit):
    return limit is not None and len({child for _, child in edges}) > limit


def expand(catalog, entries, *, approved=False):
    """Return sorted per-unit domains. A nested edit has no separate sites.

    A missing direct headcount limit leaves that check unassessed. The over
    flag denotes a known excess only. A chart parent outside the active roster
    may remain an assignment reference, never a physical attachment.
    """
    require(approved is True, "UNRESOLVED_AZ_APPROVAL")
    units = _chart(catalog)
    edits, roots = _parse(entries, units)
    detached, displaced = _combine(units, edits)
    children = defaultdict(list)
    for child, unit in units.items():
        children[unit["attached"]].append(child)
    domains = {}
    for key, sites in roots.items():
        pending = [key]
        while pending:
            child = pending.pop()
            require(child not in domains, "AZ_DOUBLE_PLACEMENT")
            domains[child] = sites
            pending.extend(children[child])
    require(edits.keys() <= domains.keys() and detached <= domains.keys(),
            "UNRESOLVED_AZ_ORPHAN")
    require(not displaced & domains.keys(), "UNRESOLVED_AZ_CONFLICT")
    result = {}
    for key in sorted(domains):
        u = units[key]
        parent = None if key in roots else u["attached"]
        result[key] = dict(side=u["side"], level=u["level"], assigned=u["assigned"],
                           attached=parent, parent=parent or "", sites=domains[key].copy(),
                           limit=u.get("limit"))
    edges = _relations(result)
    for key, unit in result.items():
        unit["over"] = _excess(edges[key], unit["limit"])
    return result


def _checked_edges(roster):
    """Recheck a JSON projection without treating absent chart parents as active."""
    require(type(roster) is dict and roster, "AZ_PROJECTION")
    projected = {}
    for key, row in roster.items():
        require(type(row) is dict and row.keys() == {
            "assigned", "attached", "side", "level", "parent", "sites", "limit", "over"
        }, "AZ_PROJECTION")
        superior, host = row["assigned"], row["attached"]
        require((superior is None or token(superior))
                and (host is None or token(host) and host in roster)
                and row["parent"] == (host or "")
                and (row["limit"] is None or integer(row["limit"]))
                and row["sites"] and sorted(_ids(row["sites"])) == row["sites"],
                "AZ_PROJECTION")
        projected[key] = dict(row, at="pending", assigned=superior if superior in roster else None)
    hierarchy.validate(projected)
    edges = _relations(roster)
    for key, row in roster.items():
        host = row["attached"]
        require(host is None or row["sites"] == roster[host]["sites"], "AZ_SPLIT_GROUP")
        require(row["over"] is _excess(edges[key], row["limit"]), "AZ_STALE_LIMIT")
    return edges


def guard(initial, revised):
    """Check direct headcount additions between two expanded, host-owned rosters.

    Compare individual relations as well as counts. In particular, losing one
    member does not authorize a simultaneous replacement while over capacity.
    """
    before, after = _checked_edges(initial), _checked_edges(revised)
    for key in sorted(revised.keys() - initial.keys()):
        require(not after[key] or integer(revised[key]["limit"]), "UNRESOLVED_AZ_LIMIT")
        require(not revised[key]["over"], "ILLEGAL_AZ_NEW_EXCESS")
    for key, row in revised.items():
        owner = row["assigned"]
        if owner is not None and owner not in revised:
            require(key in initial and initial[key]["assigned"] == owner
                    and owner not in initial, "UNRESOLVED_AZ_INACTIVE")
    for key in sorted(initial.keys() & revised.keys()):
        old, new = initial[key], revised[key]
        limit = old["limit"]
        require(old["side"] == new["side"] and old["level"] == new["level"]
                and limit == new["limit"], "UNRESOLVED_AZ_CHANGED_CHART")
        if after[key] - before[key]:
            require(integer(limit), "UNRESOLVED_AZ_LIMIT")
            require(not _excess(before[key], limit) and not _excess(after[key], limit),
                    "ILLEGAL_AZ_OVERSTRENGTH")
