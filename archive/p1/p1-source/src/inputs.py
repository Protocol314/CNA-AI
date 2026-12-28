"""R1 private staging. Files are fixed by the reviewer, never by the input."""
import csv
import hashlib
import io
import os
from pathlib import Path
import re
import stat
import sys

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "reference_pack/.local/p1-r1"
P0 = ROOT / "harness/p0"
AP = ROOT / "harness/p1/applicability-2026-12-14"
LOCK = "a27d73d36c40273629647c8aee60d1f8dfc4b8d0679af3be79736764d393248c"
RIGHTS = "0bf682244b6fe047a8b34e1bfef16b390aba19d479262ab6036e637fa161edc1"
ROUTES = "1274f965067e695657798de6e854456fe75a2a79c5592d2f037bfe02f9250b4b"
PAGE_INDEX = "f13c63de6a1260a1a48098749fb0bc6fba761724ec19821ed52f1e376dc81a7d"
READERS = {"A": "7b42d719efa026a2465dcc5571203336c9a38bf31b24848287fa55baaea990bb",
           "B": "45b6bc86df7ea411890e541fa0d1a37c1cc9b33f97763485326a84ff60ee8586"}


class IntegrityError(ValueError):
    pass


def file_hash(path, limit=1024*1024):
    if not path.is_relative_to(ROOT) or ".." in path.parts:
        raise IntegrityError("PATH")
    for part in (path, *path.parents):
        if part == ROOT:
            break
        if part.is_symlink() or part.is_junction():
            raise IntegrityError("LINK")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
        raise IntegrityError("SIZE")
    with path.open("rb") as f:
        if not os.path.samestat(info, os.fstat(f.fileno())):
            raise IntegrityError("CHANGED")
        return hashlib.file_digest(f, "sha256").hexdigest()


# Reuse the bounded JSON codec without relaxing the original fixture's trust pin.
_CODEC = ROOT / "p1-synthetic/src"
if (file_hash(_CODEC / "cna_data/contracts.py") != "1495aa925846cbbb48ff0245f9e9b73d2c5a44d6563e292e27975470952f56a3"
        or file_hash(_CODEC / "cna_data/references.py") != "3f662c59647a6753c738f68f1d40371dc2ad4987d42ae5317b950efc09ff22e3"):
    raise IntegrityError("CODEC")
sys.path.insert(0, str(_CODEC))
from cna_data.contracts import canonical, digest, parse, read_file

MAP_KEYS = ("A1733", "A1734", "B1701", "B1702", "B5033", "B5034", "C5001")
SPEC = {k: ("maps", "ABCDE".index(k[0]) + 1, k) for k in MAP_KEYS}
SPEC.update({
    "CW1": ("charts-cw", 10, "top/row1/abbreviation+arrives"),
    "CW2": ("charts-cw", 10, "top/row2/abbreviation+arrives"),
    "TRANSITION": ("charts-cw", 10, "middle-left/change+disband"),
    "E71": ("errata-1979-09", 3, "SEP-071-1"),
    "E74": ("errata-1979-09", 3, "SEP-074-1"),
    "E75": ("errata-1979-09", 3, "SEP-075-1"),
})
CONTEXT = {
    "DATELEGEND": ("charts-cw", 5, "Arrives/legend"),
    "INDENT": ("charts-cw", 10, "top/rows1-2/unit-indentation"),
    "START": ("charts-cw", 10, "middle-left/deployment"),
    "BASE71": ("air-logistics-rules", 11, "§40.93"),
    "BASE74": ("air-logistics-rules", 11, "§41.35"),
    "BASE75": ("air-logistics-rules", 12, "§41.46"),
}
RELATION = {
    "RELBASE": ("charts-axis", 6, "top/footnote-b/attachment"),
    "RELNOTE": ("errata-1979-09", 4, "first-table/footnote-a"),
    "DEPLOY": ("charts-axis", 4, "Arrives/deployed"),
}


def pinned(path, expected):
    if file_hash(path) != expected:
        raise IntegrityError("FILE_HASH")
    raw = read_file(path, 1024*1024)
    if hashlib.sha256(raw).hexdigest() != expected:
        raise IntegrityError("CHANGED")
    return raw


def _csv(path, expected):
    return list(csv.DictReader(io.StringIO(pinned(path, expected).decode("utf-8-sig"))))


def page_hashes():
    rows = _csv(P0 / "2026-12-14/page-index.csv", PAGE_INDEX)
    return {(r["source_id"], int(r["pdf_page"])): r["gray72_sha256"] for r in rows}


def evidence():
    source_lock = parse(pinned(P0 / "final-2026-12-14/source-lock.json", LOCK))
    rights = {r["source_id"]: r for r in _csv(AP / "rights.csv", RIGHTS)}
    required = {s for s, _, _ in (SPEC | CONTEXT | RELATION).values()}
    pins = {}
    for record in source_lock["sources"]:
        key = record["source_id"]
        if key not in required:
            continue
        right = rights[key]
        if (any(right[k] != "YES" for k in ("private_review", "private_transcription", "private_conversion"))
                or right["publication"] != "EXCLUDED" or right["redistribution"] != "EXCLUDED"):
            raise IntegrityError("SCOPE")
        source = ROOT / record["local_path"]
        if (right["sha256"] != record["sha256"] or source.stat().st_size != record["bytes"]
                or file_hash(source, 64*1024*1024) != record["sha256"]):
            raise IntegrityError("SOURCE_HASH")
        pins[key] = record["sha256"]
    if set(pins) != required:
        raise IntegrityError("SOURCES")
    routes = _csv(P0 / "decisions-2026-12-14/errata-routing.csv", ROUTES)
    return pins, {r["link_id"]: r for r in routes}


def oa_date(text):
    # charts-cw, PDF page 5, Arrives legend. This order is specific to that notation.
    if type(text) is not str or not re.fullmatch(r"[1-3]/[1-9][0-9]{0,2}", text):
        raise ValueError("OA_DATE")
    os_no, gt = map(int, text.split("/"))
    if gt > 111:
        raise ValueError("OA_DATE")
    return gt, os_no


def _shape(obj, fields):
    if type(obj) is not dict or obj.keys() != fields:
        raise ValueError("FIELDS")


def _values(key, values):
    if type(values) is not list or any(type(t) is not str or not 0 < len(t) <= 32 for t in values):
        raise ValueError("VALUE")
    if key == "RELBASE":
        patterns = (r"[A-Za-z0-9() ]{1,20}", r"[A-Za-z0-9 ]{1,15}", r"[0-9]{1,3}", "[A-Z]", "ATTACH|ASSIGN")
    elif key == "RELNOTE":
        patterns = (r"[A-Za-z0-9() ]{1,20}", r"[A-Za-z0-9 ]{1,15}", "[A-Z]", "DIFFERENT|SAME", "MATCH|DIFFERENT")
    elif key == "DEPLOY":
        patterns = ("[A-Z]", r"[1-9][0-9]{0,2}", "[1-3]")
    elif key == "DATELEGEND":
        patterns = ("OS|GT",) * 2
    elif key == "INDENT":
        patterns = ("ROOT|CHILD|GRANDCHILD",) * 2
    elif key == "START":
        patterns = (r"[1-3]/[1-9][0-9]{0,2}",)
    elif key == "BASE71":
        patterns = (r"[A-Z0-9]{1,8}",)
    elif key == "BASE74":
        patterns = ("ABSENT|EXPLICIT",)
    elif key == "BASE75":
        patterns = (r"[0-9]{1,3}\.[0-9]{1,3}",) * 2
    elif key in MAP_KEYS:
        patterns = (r"(?:[0-9]{4}|NONE)", r"OPEN|CLOSED", r"SEA|LAND|MIXED|UNKNOWN")
    elif key in ("CW1", "CW2"):
        patterns = (r"[A-Za-z0-9]+(?: [A-Za-z0-9]+)*", r"[1-3]/[1-9][0-9]{0,2}")
    elif key == "TRANSITION":
        patterns = (r"[1-9][0-9]{0,2}", r"[1-3]", r"[1-3]/[1-9][0-9]{0,2}")
    elif key == "E71":
        patterns = (r"[A-Z0-9]{1,8}",) * 2
    elif key == "E74":
        patterns = ("ABSENT|EXPLICIT", "UP|DOWN")
    else:
        patterns = (r"[0-9]{1,3}\.[0-9]{1,3}",) * 2 + (r"[1-9]",)
    if len(values) != len(patterns) or any(
            t != "?" and not re.fullmatch(p, t) for t, p in zip(values, patterns)):
        raise ValueError("CELL")
    if key in ("CW1", "CW2", "TRANSITION", "START") and "?" not in values:
        date = oa_date(values[-1])
        if key == "TRANSITION" and (int(values[0]), int(values[1])) >= date:
            raise ValueError("DATES")
    return tuple(values)


def validate(batch, reader, pins, spec):
    _shape(batch, {"reader", "rows"})
    rows = batch["rows"]
    if batch["reader"] != reader or type(rows) is not list or len(rows) != len(spec):
        raise ValueError("BATCH")
    out = {}
    for row in rows:
        _shape(row, {"id", "source_id", "pdf_page", "sha256", "value"})
        key = row["id"]
        if type(key) is not str or key not in spec or key in out:
            raise ValueError("ID")
        source, page, _ = spec[key]
        if (type(row["pdf_page"]) is not int or row["pdf_page"] != page or
                row["source_id"] != source or row["sha256"] != pins[source]):
            raise ValueError("PROVENANCE")
        out[key] = _values(key, row["value"])
    return out


def compare(a, b, pins, spec=SPEC):
    first, second = validate(a, "A", pins, spec), validate(b, "B", pins, spec)
    good, held = {}, {}
    for key in spec:
        if "?" in first[key] or "?" in second[key]:
            held[key] = "UNREADABLE"
        elif first[key] != second[key]:
            held[key] = "DISAGREE"
        else:
            good[key] = first[key]
    return good, held


def check_candidate(row, source, locator, observed):
    """Preimage guard only. No patch mutates a source or an approved registry."""
    if (source != row["source"] or locator != row["locator"] or row["before"] == row["after"]
            or type(observed) is not list or not 1 <= len(observed) <= 9
            or len(observed) != row["count"] or any(v != row["before"] for v in observed)):
        raise ValueError("PRECONDITION")
    return "CANDIDATE"
