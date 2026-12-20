"""BF. Independent integrity audit of a private DEV-LAND checkpoint.

The caller supplies a trusted external SHA-256 commitment. This module checks
the envelope, event links, state commitments and complete dice transcript.
Semantic replay separately establishes that each command was legal and
actually produced its committed state. No rule engine is imported here.
"""
from hashlib import sha256
from hmac import compare_digest
import json
import re


# Freeze the accepted package identities independently of the engine registry.
DOMAINS = frozenset((
    "AD/return-v1", "AE/salvage-v1", "AF/stop-to-repair-v1", "AF/workshop-v1",
    "AG/rail-v1", "AG/transit-v1", "AH/terrain-v1", "AI/column-v1", "AJ/orders-v1",
    "AK/encounter-v1", "AL/theater-v1", "AN/patrol-v1", "AO/organization-v1",
    "AP/custody-v2", "AP/refit-v1", "AQ/calendar-v1", "AR/convoy-v1",
    "AS/works-v1", "AT/field-v1", "AU/command-v1", "AU/raider-v1", "AV/fleet-v1",
    "AV/portage-v1", "AV/weather-v1", "AZ/short-clock-v1", "AZ/short-setup-v1",
    "BA/group-five-v1", "BC/linked-os-v1", "BC/vehicle-return-v1", "BD/campaign-v1",
    "BE/short-v1",
))

_SHA = re.compile("[0-9a-f]{64}")
_ENVELOPE = {"domain", "start", "seed", "profile", "record"}
_RECORD = {"root", "events", "state", "tip", "cursor"}
_COMMAND = {"id", "version", "actor", "action", "args", "before", "draws", "after"}
_SAMPLE = {"index", "faces", "raw", "accepted"}


def _check(ok, code):
    if not ok:
        raise ValueError("BF_AUDIT_" + code)


def _token(value):
    return type(value) is str and 0 < len(value) <= 96 and value.isprintable() and value.strip() == value


def _hash(value):
    return type(value) is str and _SHA.fullmatch(value) is not None


def _shape(value, depth=0):
    # Reject implicit JSON conversions, such as integer keys or tuple payloads.
    _check(depth <= 40, "DEPTH")
    if type(value) is dict:
        for key, item in value.items():
            _check(type(key) is str, "KEY")
            _shape(item, depth + 1)
    elif type(value) is list:
        for item in value:
            _shape(item, depth + 1)
    else:
        _check(value is None or type(value) in (str, bool, int), "TYPE")


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def _digest(value):
    return sha256(_encode(value)).hexdigest()


def _transcript(rows, seed, cursor):
    _check(type(rows) is list, "DRAWS")
    pending, attempts = None, 0
    for row in rows:
        _check(type(row) is dict and row.keys() == _SAMPLE, "DRAW_FIELDS")
        _check(type(row["index"]) is int and row["index"] == cursor, "INDEX")
        faces = row["faces"]
        _check(type(faces) is int and 2 <= faces <= 256 and pending in (None, faces), "FACES")
        raw = sha256(f"land/v1/{seed}/{cursor}".encode("ascii")).digest()[0]
        _check(type(row["raw"]) is int and row["raw"] == raw, "BYTE")
        accepted = raw < (256 // faces) * faces
        _check(row["accepted"] is accepted, "ACCEPTANCE")
        cursor += 1
        if accepted:
            pending, attempts = None, 0
        else:
            pending = faces
            attempts += 1
            _check(attempts < 256, "ROLL_LIMIT")
    # An event boundary may never split one rejection-sampled roll.
    _check(pending is None, "PARTIAL_ROLL")
    return cursor


def audit(bundle, *, expected):
    """Return command count, consumed bytes (including rejects), tip and final state hash."""
    _check(_hash(expected), "EXPECTED")
    _shape(bundle)
    raw = _encode(bundle)
    _check(compare_digest(sha256(raw).hexdigest(), expected), "MANIFEST")
    # Bind every subsequent check to the same bytes as the external commitment.
    frozen = json.loads(raw)
    del raw
    _check(type(frozen) is dict and frozen.keys() == _ENVELOPE, "BUNDLE")
    profile, domain, start, seed = (frozen[k] for k in ("profile", "domain", "start", "seed"))
    _check(profile == "DEV-LAND" and _token(domain) and domain in DOMAINS, "DOMAIN")
    _check(type(seed) is int and 0 <= seed < 2**63 and type(start) is dict, "SOURCE")
    record = frozen["record"]
    _check(type(record) is dict and record.keys() == _RECORD
           and type(record["events"]) is list, "RECORD")
    tip = _digest([profile, domain, seed, start])
    _check(record["root"] == tip, "ROOT")
    final, cursor, seen = _digest(start), 0, set()
    for version, event in enumerate(record["events"]):
        _check(type(event) is dict and event.keys() == _COMMAND, "EVENT")
        _check(event["before"] == tip and _hash(event["after"]), "LINK")
        _check(type(event["version"]) is int and event["version"] == version, "VERSION")
        uid = event["id"]
        _check(_token(uid) and uid not in seen, "ID")
        seen.add(uid)
        action, args = event["action"], event["args"]
        _check(event["actor"] in ("AX", "CW") and _token(action) and type(args) is list
               and len(_encode([action, args])) <= 8192, "ORDER")
        cursor = _transcript(event["draws"], seed, cursor)
        # before links event digests. after commits to the resulting state.
        tip, final = _digest(event), event["after"]
    _check(type(record["cursor"]) is int and cursor == record["cursor"], "CURSOR")
    _check(tip == record["tip"] and final == record["state"], "END")
    return dict(commands=len(seen), draws=cursor, tip=tip, final=final)
