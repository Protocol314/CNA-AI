"""Reconstruct the review from pinned source, reader and comparison evidence."""
from collections import Counter

import provenance as p
from provenance import PRIVATE, AX, CW, SEP, AIR, LAND, IntegrityError, inputs
from boundaries import survey, previous_marks, inspect_edges, JOINS
from schedules import audit_roster
from corrections import candidates, map_note, SPEC

RECHECK = "61067db0e5e55e5dd9dc4631e7c96825455b4684b4ccc0cd5de21fbec942e949"
CLOSURE = "9099bb994043db7db1b163e7afc56dcd591cd2d1fb936367c77dfda75df15a31"
PAGES = {"maps": [1, 2, 3, 4, 5], AX: [2, 3, 4, 19], CW: [3, 4, 5, 6, 8, 10, 15],
         SEP: [1, 2, 3, 4], LAND: [19, 23, 32, 35, 38, 40, 42],
         AIR: [12, 27, 28, 31], "charts-shared": [15]}


def page_index():
    index = inputs.page_hashes()
    return {source: {str(n): index[source, n] for n in pages} for source, pages in PAGES.items()}


def build():
    previous, pins, routes = p.foundation()
    manifest, batches = p.reader_files(pins)
    third = p.parse(p.pinned(PRIVATE/"integrator/recheck.json", RECHECK))
    p.exact(third, ("type", "maps", "zoom", "east_closure", "tokens"))
    p.exact(third["tokens"], SPEC)
    if third["type"] != "NONBLIND" or third["maps"] != pins["maps"]:
        raise IntegrityError("INTEGRATOR")
    seams = survey(*batches["seams"], pins["maps"], previous_marks(previous))
    detail = p.parse(p.pinned(PRIVATE/"integrator/closure.json", CLOSURE))
    initial = third["east_closure"]
    p.exact(detail["east_closure"], {k for k, v in initial.items() if v == "?"})
    if detail["maps"] != pins["maps"]:
        raise IntegrityError("CLOSURE_SOURCE")
    review = inspect_edges(seams, {**third, "east_closure": initial | detail["east_closure"]})
    review["followup"] = {"pin": CLOSURE, "method": detail["method"], "initial": initial}
    roster = audit_roster(*batches["roster"], previous, routes)
    errata = candidates(*batches["errata"], pins, routes, previous)
    for row in errata:
        guard = third["tokens"][row["id"].split("-")[1]]
        row["integrator_match"] = row["A"] == row["B"] == guard
        if not row["integrator_match"] and row["status"] in ("CANDIDATE", "ALREADY_MATCHES"):
            row["status"] = "CHECK_PREIMAGE"
    changed = [row["id"] for row in errata if row["status"] in ("CANDIDATE", "ALREADY_MATCHES")]
    earlier = {r["id"] for r in previous["candidates"]}
    locators = {k for k, v in routes.items() if v["review"] == "LOCATOR_ONLY"}
    if not earlier <= locators or len(earlier) != 3:
        raise IntegrityError("R1_LOCATORS")
    coverage = {"routes": len(routes), "prior_linked": len(routes)-len(locators),
                "R1": len(earlier), "R2_checked": len(changed),
                "remaining": len(locators-earlier-set(changed))}
    return {"schema": "private.review/2", "profile": "PRIVATE-STAGING", "strict": "BLOCKED",
            "license_status": "USER_ATTESTED_PRIVATE_ONLY", "review_status": "PARTIAL",
            "extraction_method": "VISUAL", "reviewers": ["A", "B"], "access": "PRIVATE_ONLY",
            "map_scope": {"hold": "H01", "source_id": "maps", "case_id": "D02+D03",
                          "table_id": "seams", "sheets": dict(zip("ABCDE", range(1, 6))),
                          "columns": ["west.33", "west.34", "east.01"], "traversal": "BLOCKED"},
            "game_ready": False, "applied": 0, "previous": p.PREVIOUS, "holds": previous["holds"],
            "sources": pins, "readers": manifest,
            "source_lock": inputs.LOCK, "rights": inputs.RIGHTS, "routes": inputs.ROUTES,
            "page_index": inputs.PAGE_INDEX, "gray72": page_index(), "integrator_pin": RECHECK,
            "edge_review": review, "map_note": map_note(routes, pins), "coverage": coverage,
            "seams": seams, "roster": roster, "errata": errata}


def summarize(data):
    def seam_stats(rows):
        return {"rows": len(rows), "matched": sum(r["matched"] for r in rows),
                "statuses": dict(Counter(r["status"] for r in rows)),
                "issues": dict(Counter(issue for r in rows for issue in r["issues"]))}

    def statuses(items):
        return dict(Counter(r["status"] for r in items))

    rows, roster = data["seams"], data["roster"]
    inventory = roster["cw_markers"]
    return {"profile": data["profile"], "strict": data["strict"], "applied": data["applied"],
            "sources": len(data["sources"]), "pages": sum(map(len, data["gray72"].values())),
            "map": seam_stats(rows), "joins": {
                k: seam_stats([r for r in rows if r["seam"] == k]) for k in JOINS},
            "roster": {"matched": roster["matched"], "disputed": len(roster["disputed"]),
                       "checks": statuses(roster["checks"]), "traces": statuses(roster["traces"]),
                       "cw_markers": {k: v["agreed"] for k, v in inventory.items()},
                       "cw_inventory_match": all(v["exact"] for v in inventory.values()),
                       "axis_markers": roster["axis_marker_counts"],
                       "cw_supplement": statuses(roster["supplement"]["proposals"])},
            "errata": statuses(data["errata"]), "coverage": data["coverage"], "holds": data["holds"],
            "context": dict(Counter(r["context"] for r in data["errata"]))}
