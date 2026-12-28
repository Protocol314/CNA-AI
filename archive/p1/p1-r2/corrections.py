"""Textual preconditions only. Never edit the source or update an approval."""
import re

from provenance import AIR, LAND, SEP, IntegrityError, exact
from inputs import check_candidate

# base page, printed locator, September leaf, normalized field type
SPEC = {
    "023": (19, "11.32", 1, "sign"),
    "028": (23, "15.26", 1, "pair"),
    "042": (32, "20.62", 2, "integer"),
    "044": (32, "20.72", 2, "integer"),
    "052": (38, "25.15", 2, "reference"),
    "055": (40, "27.88", 2, "reference"),
    "056": (40, "28.17", 2, "integer"),
    "062": (42, "30.58", 2, "reference"),
    "063": (42, "30.59", 2, "reference"),
    "077": (12, "41.65B", 3, "word"),
}
# Independently located by the integrator. These are heading checks only.
HEADINGS = {"11.32": [[LAND, 19]], "11.35": [[LAND, 19]], "22.34": [[LAND, 35]],
            "27.32": [[LAND, 38]], "55.2": [[AIR, 27]],
            "55.3": [[AIR, 28], ["charts-shared", 15]]}
REF = r"[0-9]{1,3}\.[0-9]{1,3}"
PATTERNS = {"reference": (REF, REF), "pair": (REF, REF + r"\+" + REF),
            "sign": (r"[+x÷-]",)*2, "integer": (r"[0-9]{1,4}",)*2,
            "word": (r"[a-z]{1,18}",)*2}

# Review of the typography does not establish the intended interpretation.
CONTEXT = {
    "023": ("CONFLICT_WITH_NEIGHBORING_TEXT", ("§11.3", "§11.34")),
    "028": ("UNRESOLVED_TARGET", ("SEP-023-1",)),
    "044": ("PARTIAL_CLAUSE", ("§20.72",)),
    "052": ("RELATED_CORRECTION", ("SEP-047-1",)),
    "063": ("CHART_RENUMBERING", ("SEP-061-1", "SEP-099-1")),
    "077": ("PARTIAL_CLAUSE", ("§41.65B",)),
}


def assess(key, first, second):
    patterns = PATTERNS[SPEC[key][3]]
    for row in first, second:
        if (type(row) is not list or len(row) != 2 or any(type(v) is not str or
                v != "?" and not re.fullmatch(p, v) for p, v in zip(patterns, row))):
            raise ValueError("ERRATA_VALUE")
    if "?" in first or "?" in second:
        return "UNREADABLE"
    if first != second:
        return "DISAGREE"
    if first[0] == first[1]:
        return "ALREADY_MATCHES"
    return "CANDIDATE"


def route_guard(route, key, pins):
    page, locator, leaf, _ = SPEC[key]
    base = AIR if key == "077" else LAND
    expected = {"link_id": f"SEP-{key}-1", "base_id": base, "base_pdf": str(page),
                "locator": "§"+locator, "base_sha256": pins[base], "source_id": SEP,
                "pdf_page": str(leaf), "source_sha256": pins[SEP], "applied": "NO",
                "review": "LOCATOR_ONLY", "strict_resolution": "UNRESOLVED",
                "route": "SOURCE_CHECK", "decision_id": ""}
    if any(route.get(k) != v for k, v in expected.items()):
        raise IntegrityError("ROUTE")
    return expected


def candidates(a, b, pins, routes, previous):
    exact(a, SPEC)
    exact(b, SPEC)
    seen = {c["id"] for c in previous["candidates"]}
    result = []
    for key, (_, _, _, kind) in SPEC.items():
        link = f"SEP-{key}-1"
        if link in seen:
            raise IntegrityError("REPEATED")
        seen.add(link)
        route = route_guard(routes[link], key, pins)
        status = assess(key, a[key], b[key])
        refs = {}
        if status == "CANDIDATE":
            guard = {"before": a[key][0], "after": a[key][1], "source": pins[route["base_id"]],
                     "locator": route["locator"], "count": 1}
            check_candidate(guard, route["base_sha256"], route["locator"], b[key][:1])
            if kind in ("reference", "pair"):
                for target in a[key][1].split("+"):
                    heads = HEADINGS.get(target)
                    if not heads or target in refs:
                        status = "CHECK_DESTINATION"
                    refs[target] = {"headings": heads, "related": sorted(
                        k for k, r in routes.items() if r["locator"] == "§"+target)}
        caution, dependencies = CONTEXT.get(key, ("NOT_ADJUDICATED", ()))
        result.append({"id": link, "route": route, "status": status, "A": a[key], "B": b[key],
                       "context": caution, "dependencies": list(dependencies), "strict": "UNRESOLVED",
                       "scope": "FIRST_CLAUSE_ONLY" if key == "044" else "SPECIFIED_TOKEN_ONLY",
                       "references": refs, "applied": False, "hold": "H05"})
    return result


def map_note(routes, pins):
    # D03 is a previously linked annotation. Reversing the two endpoints must
    # refer to the same proposed edit, without generating a second change.
    item = routes["MAP-D"]
    pattern = re.fullmatch(r"D ([0-9]{4})/([0-9]{4})", item["locator"])
    if (not pattern or item["decision_id"] != "D03" or item["base_id"] != "maps"
            or item["base_pdf"] != "4" or item["base_sha256"] != pins["maps"]
            or item["source_sha256"] != pins[SEP] or item["applied"] != "NO"):
        raise IntegrityError("MAP_D")
    pair = ["D"+n for n in pattern.groups()]
    entries = {}
    for direction in (pair, pair[::-1]):
        entries.setdefault(tuple(sorted(direction)), item["link_id"])
    if len(entries) != 1 or len(set(pair)) != 2:
        raise IntegrityError("MAP_EDGE")
    return {"link": item["link_id"], "pair": sorted(pair), "directions": 2,
            "unique_candidates": len(entries), "new": False, "applied": False}
