"""Ordered two-reader ledger. A text comparison never implies a patch."""
from collections import Counter

import lineage as lin

KINDS = {"ADDITION", "CORRECTION", "CLARIFICATION", "NOTE", "OTHER", "COUNTER", "ADDENDUM", "?"}
COLUMNS = {"1", "2", "3", "PARENT", "NEW", "SHEET", "?"}
FITS = {"DIFFERENT", "EXTEND", "SAME", "RELATED", "LOCATOR", "?"}
# Context outside the tokens on which the two readers disagreed.
CONTEXT = {
    "SEP-016-1": {"finding": "CONDITIONAL_EXCEPTION", "refs": ["§8.71", "§54.4"],
                  "sources": [["land-rules", 15], ["air-logistics-rules", 27]]},
    "ADD-13": {"finding": "CONFLICT_WITH_BASE", "refs": ["§19.62", "§19.66"],
               "sources": [["land-rules", 30], ["land-rules", 45]]},
    "SEP-068-1": {"finding":"FOLLOWUP_LOCATED", "refs":["SEP-067-1", "§37.31"],
                  "sources":[["air-logistics-rules",7],["errata-1979-09",2]]},
    "SEP-083-1": {"finding":"FOLLOWUP_LOCATED", "refs":["§42.53"],
                  "sources":[["charts-cw",31]]},
    "SEP-087-1": {"finding":"FOLLOWUP_LOCATED", "refs":["§44.5"],
                  "sources":[["charts-axis",35]]},
    "ADD-14": {"finding": "SEPARATE_REPLACEMENT_SCOPE", "refs": ["§20.63"],
               "sources": [["land-rules", 32], ["land-rules", 45]]},
    "SEP-061-1": {"finding": "RELATED_R2_REFERENCE", "refs": ["SEP-063-1"],
                  "sources": [["land-rules", 42]]},
    "SEP-113-1": {"finding": "CONTINUED_ON_NEXT_PAGE", "refs": ["§63.3"],
                  "sources": [["air-logistics-rules", 37], ["air-logistics-rules", 38]]},
}


def compare_row(a, b):
    for entry in (a, b):
        if (type(entry) is not list or len(entry) != 4 or any(type(v) is not str for v in entry)
                or entry[0] not in KINDS or entry[1] not in COLUMNS or entry[2] not in FITS
                or not 4 <= len(entry[3]) <= 80 or not entry[3].isprintable()):
            raise ValueError("READING")
    if "?" in a[:3]+b[:3]:
        return "UNKNOWN"
    if a[:3] != b[:3]:
        return "DISPUTED"
    return a[2]


def remaining(previous, routes):
    r1 = {"SEP-071-1", "SEP-074-1", "SEP-075-1"}
    r2 = {r["id"] for r in previous["errata"] if r["integrator_match"] and r["status"] == "CANDIDATE"}
    linked = {r["link_id"] for r in routes if r["review"] != "LOCATOR_ONLY"}
    if (len(routes) != 152 or len({r["link_id"] for r in routes}) != 152 or
            (len(linked),len(r2),len(r1|r2|linked)) != (45,10,58)):
        raise ValueError("PREVIOUS_COVERAGE")
    return [r for r in routes if r["link_id"] not in linked|r1|r2]


def queue(previous, pins):
    src = lin.inputs
    routes = src._csv(src.P0/"decisions-2026-12-14/errata-routing.csv", src.ROUTES)
    links = {r["link_id"]: r for r in src._csv(src.P0/"2026-12-14/errata-links.csv", lin.LINKS)}
    rows = src._csv(lin.BASE/"queue.csv", lin.QUEUE)
    pending = remaining(previous, routes)
    if len(rows) != len(pending):
        raise ValueError("MISSING")
    for i, (raw, route) in enumerate(zip(rows, pending), 1):
        item = links[route["link_id"]]
        if (raw["n"] != str(i) or raw["column"] != item["column"]
                or any(raw[k] != route[k] for k in ("link_id", "locator", "source_id", "pdf_page",
                                                    "base_id", "base_pdf"))
                or route["source_sha256"] != pins[raw["source_id"]]
                or route["base_sha256"] != pins[raw["base_id"]]
                or route["applied"] != "NO" or route["strict_resolution"] != "UNRESOLVED"):
            raise ValueError("ROUTE")
        raw["also_check"] = item["also_check"]
        raw["n"] = i
        for k in ("pdf_page", "base_pdf"):
            raw[k] = int(raw[k])
    return rows


def compare(rows, first, second):
    for batch in first, second:
        if type(batch) is not list or len(batch) != len(rows):
            raise ValueError("BATCH")
    result = []
    for item, a, b in zip(rows, first, second):
        key = item["link_id"]
        if any(type(r) is not list or len(r) != 5 or r[0] != key for r in (a, b)):
            raise ValueError("ROW_ID")
        status = compare_row(a[1:], b[1:])
        for record in (a, b):
            if ((record[1] == "COUNTER") != key.startswith("COUNTER-") or
                    (record[1] == "ADDENDUM") != key.startswith("ADD-") or
                    record[2] == "SHEET" and record[1] != "COUNTER"):
                raise ValueError("FAMILY")
        result.append({**item, "A": a[1:], "B": b[1:], "comparison": status,
                       "context": CONTEXT.get(key), "strict": "UNRESOLVED", "applied": False,
                       "scope": "SECTION_SAMPLE" if key.startswith("COUNTER-") else "REFERENCE"})
    return result


def summary(rows):
    counts = Counter(row["comparison"] for row in rows)
    return {"ordered": len(rows), "statuses": dict(counts),
            "groups": dict(Counter(row["link_id"].split("-")[0] for row in rows)),
            "coded_agreement": len(rows)-counts["UNKNOWN"]-counts["DISPUTED"],
            "open_comparisons": [r["link_id"] for r in rows
                                 if r["comparison"] in ("UNKNOWN", "DISPUTED", "RELATED", "LOCATOR")],
            "candidate_scope": "TEXT_ONLY", "applied": 0}
