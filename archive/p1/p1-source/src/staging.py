"""Project independent observations into a non-playable, local review package."""
from dataclasses import asdict

from inputs import (AP, CONTEXT, LOCK, MAP_KEYS, PRIVATE, READERS, RELATION, RIGHTS, ROUTES, SPEC,
                    IntegrityError, canonical, check_candidate, compare, digest, evidence,
                    oa_date, page_hashes, PAGE_INDEX, parse, pinned)
from seams import build_seams
from timeline import Event, Ledger, Moment, replay

SUPPLEMENT = {"A": "fe52866e484747f159e41368740412c6660126f3786666211d6ca93543a38775",
              "B": "1854ea6d7374a3aba6a6aa0e87385db5f3dd979d5d1aa9638e354643aaace08e"}
HOLDS = "c3388364139b375cbfa2027bc425c818f4808015d9d501f6067b4b94641e8359"
PAIR = {"A": "0398922e861ca44412d2cbc738c2b2f577e0936cdb4425d400a68a5e65235756",
        "B": "9eeb69f4b638e7fdae62b46c53179d016fab79b4dc459f4c0514d791f68d5d8c"}


class Unresolved(ValueError):
    pass


def observations(pins):
    values, rows = {}, []
    pages = page_hashes()
    for spec, filename, hashes in [(SPEC, "reading.json", READERS),
                                   (CONTEXT, "context.json", SUPPLEMENT),
                                   (RELATION, "relation.json", PAIR)]:
        pair = [parse(pinned(PRIVATE / r / filename, hashes[r])) for r in ("A", "B")]
        agreed, held = compare(*pair, pins, spec)
        if held:
            # No projection may treat a disputed input as an absent row or an implicit zero.
            raise Unresolved("HELD " + ",".join(sorted(held)))
        values.update(agreed)
        for key, (source, page, locator) in spec.items():
            rows.append({"id": key, "source_id": source, "sha256": pins[source],
                         "page_gray72_sha256": pages[source, page],
                         "printed_page": page if source == "air-logistics-rules" else None,
                         "pdf_page": page, "locator": locator, "value": list(agreed[key]),
                         "reader_files": filename, "reviewers": ["A", "B"],
                         "method": "VISUAL", "review": "AGREED", "strict": "UNRESOLVED"})
    return values, rows


def review_corrections(values, pins, routes):
    out = []
    for key in ("E71", "E74", "E75"):
        src, page, link = SPEC[key]
        base_key = "BASE" + key[1:]
        base, base_page, locator = CONTEXT[base_key]
        route = routes[link]
        required = {"base_id": base, "base_pdf": str(base_page), "locator": locator,
                    "source_id": src, "pdf_page": str(page), "source_sha256": pins[src],
                    "base_sha256": pins[base], "applied": "NO", "strict_resolution": "UNRESOLVED"}
        if any(route[k] != v for k, v in required.items()):
            raise IntegrityError("ROUTE")
        before, after, *count = values[key]
        row = {"source": pins[base], "locator": locator, "before": before, "after": after,
               "count": int(count[0]) if count else 1}
        observed = list(values[base_key])
        status = check_candidate(row, route["base_sha256"], route["locator"], observed)
        out.append({**row, "id": link, "input_refs": [key, base_key], "status": status,
                    "base_values": observed, "applied": False, "hold": "H05"})
    return out


def proposed_events(values):
    """OA chronology only. Sequence numbers order projection operations, not game phases."""
    if values["DATELEGEND"] != ("OS", "GT") or values["INDENT"] != ("ROOT", "CHILD"):
        raise Unresolved("UNSUPPORTED_LAYOUT")
    start = oa_date(values["START"][0])
    gt, os, end_raw = values["TRANSITION"]
    change, end = (int(gt), int(os)), oa_date(end_raw)
    first, second = oa_date(values["CW1"][1]), oa_date(values["CW2"][1])
    if not start < change < end or first != second or values["CW1"][0] == values["CW2"][0]:
        raise Unresolved("CHECK_SCHEDULE")
    # Source row IDs identify observations, not globally resolved counter IDs.
    # No relationship with the changing marker is inferred from proximity on the page.
    ops = [(start, "arrive", "MARKER", "", "START"),
           (change, "rename", "MARKER", "SECOND_FORM", "TRANSITION"),
           (end, "withdraw", "MARKER", "", "TRANSITION"),
           (first, "arrive", "CW1", "", "CW1"),
           (second, "arrive", "CW2", "", "CW2"),
           (second, "member", "CW2", "CW1", "INDENT"),
           (second, "assign", "CW2", "CW1", "INDENT")]
    result = []
    for n, (date, kind, unit, target, ref) in enumerate(sorted(ops, key=lambda op: op[0]), 1):
        result.append(Event(f"r1-{n}", Moment(*date, n), kind, unit, target, ref))
    return result


def geometry(values):
    graph = build_seams({k: values[k] for k in MAP_KEYS})
    return {"positions": sorted(graph.neighbors),
            "edges": sorted([a, b] for a, adjacent in graph.neighbors.items()
                            for b in adjacent if a < b),
            "blocked": sorted(graph.blocked), "aliases": dict(graph.aliases),
            "candidates": dict(graph.candidates), "access": "UNRESOLVED", "hold": "H01"}


def projection_notes(events):
    """Separate observed labels from derived relations and effective-time assumptions."""
    notes = {}
    for e in events:
        fields = [e.ref, "DATELEGEND"]
        relation = e.kind in ("member", "assign")
        if relation:
            fields.extend(["CW1", "CW2"])
        note = {"inputs": fields, "hold": "H03" if e.unit == "MARKER" else "H02",
                "status": "INFERRED_CANDIDATE" if relation else "SCHEDULE_CANDIDATE"}
        if relation:
            note["legend"] = "charts-cw:5:Unit Assignment"
            note["basis"] = "ONE_INDENT_OBSERVATION"
        if e.kind == "withdraw":
            note["basis"] = "END_OF_PRINTED_MARKER_ONLY"
        notes[e.id] = note
    return notes


def initial_events(values):
    """Join an explicit two-parent observation for the opening moment only."""
    child, home, destination, code, relation = values["RELBASE"]
    other, host, arrival, roles, owner = values["RELNOTE"]
    deployed, gt, os = values["DEPLOY"]
    # One reviewed cross-reference. A shared number or similar abbreviation is not enough.
    identity = digest([child, home, destination, host])
    if (identity != "44fe6527ad8156a776cb00668aaa21b8a467a890c53826c5f863434142fd9484"
            or child != other or home == host or
            (roles, owner, relation) != ("DIFFERENT", "MATCH", "ATTACH") or
            not (arrival == code == deployed) or (gt, os) != ("1", "1")):
        raise Unresolved("INITIAL_LINK")
    ops = (("arrive", "HOME", "", "RELBASE"), ("arrive", "HOST", "", "RELNOTE"),
           ("arrive", "SUBJECT", "", "RELBASE"), ("assign", "SUBJECT", "HOME", "RELNOTE"),
           ("attach", "SUBJECT", "HOST", "RELBASE"))
    return [Event(f"init-{n}", Moment(1, 1, n), kind, unit, target, source)
            for n, (kind, unit, target, source) in enumerate(ops, 1)]


def initial_history(values, scope):
    events = initial_events(values)
    initial_scope = digest([scope, "opening-observation/1"])
    view = Ledger(initial_scope).append(0, events)
    return {"scope": initial_scope, "inputs": sorted(RELATION), "hold": "H02",
            "coverage": "GT1_OS1_INITIAL_ONLY", "status": "REFERENCE_CANDIDATE",
            "events": [asdict(e) for e in events],
            "state_hash": view.state_hash, "history_hash": view.tip}


def build():
    pins, routes = evidence()
    holds = parse(pinned(AP / "holds.json", HOLDS))
    values, rows = observations(pins)
    facts = {"schema": "cna.private.references/1.0.0", "profile": "PRIVATE-STAGING",
             "strict": "BLOCKED", "game_ready": False, "sources": pins,
             "source_lock": LOCK, "rights": RIGHTS, "errata_routes": ROUTES, "holds_sha256": HOLDS,
             "page_index": PAGE_INDEX, "license_status": "USER_ATTESTED_PRIVATE_ONLY",
             "holds": {h["id"]: h["status"] for h in holds},
             "readers": {"reading.json": READERS.copy(), "context.json": SUPPLEMENT.copy(),
                         "relation.json": PAIR.copy()},
             "observations": rows, "geometry": geometry(values),
             "candidates": review_corrections(values, pins, routes)}
    events = proposed_events(values)
    facts["projection"] = projection_notes(events)
    scope = digest(facts)
    end = Ledger(scope).append(0, events)
    return {**facts, "scope": scope, "events": [asdict(e) for e in events],
            "initial_only": initial_history(values, scope),
            "state_hash": end.state_hash, "history_hash": end.tip}


def decode_events(package):
    return tuple(Event(**{**row, "at": Moment(**row["at"])}) for row in package["events"])


def as_of(package, cutoff, *, opening=False):
    # Never use a caller's mutable event list or authorization flags as authority.
    trusted = build()
    compare_package(package, trusted)
    if opening:
        if type(cutoff) is not Moment:
            raise ValueError("TIME")
        if (cutoff.gt, cutoff.os) != (1, 1):
            return None
        trusted = trusted["initial_only"]
    log = Ledger(trusted["scope"])
    log.append(0, decode_events(trusted))
    return log.at(cutoff)


def initial_at(package, cutoff):
    return as_of(package, cutoff, opening=True)


def compare_package(candidate, reference):
    if canonical(candidate) != canonical(reference):
        raise IntegrityError("REBUILD")
    for part in (reference, reference["initial_only"]):
        result = replay(part["scope"], decode_events(part), part["history_hash"])
        if result.state_hash != part["state_hash"]:
            raise IntegrityError("STATE_HASH")


def summary(package):
    geo = package["geometry"]
    return {"profile": package["profile"], "strict": package["strict"],
            "sources": len(package["sources"]), "agreed": len(package["observations"]),
            "map": {k: len(geo[k]) for k in ("positions", "edges", "aliases", "candidates", "blocked")},
            "correction_candidates": len(package["candidates"]),
            "applied": sum(row["applied"] for row in package["candidates"]),
            "schedule_events": len(package["events"]),
            "opening_events": len(package["initial_only"]["events"]), "scope": package["scope"],
            "history_hash": package["history_hash"], "state_hash": package["state_hash"]}
