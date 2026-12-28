"""Shared, strictly typed encoding. The producer and verifier have separate transitions."""
import hashlib
import os
from pathlib import Path
import re

from cna_data.contracts import PROFILE, digest

MAX_REQUESTS = 256
RNG = "slice-bit/1"
RULES_HASH = digest({"schema": "slice.rules/1", "owner": "active-cell",
                     "amount": "1/3", "rng": RNG, "dedup": "accepted-id"})
_KEYS = frozenset(("run_id", "command_id", "seat_id", "decision_id", "version", "action", "to"))
_ID = re.compile(r"[a-z][a-z0-9_-]{0,31}")
_NAME = re.compile(r"[A-Z][A-Z0-9_]{0,15}")
_CELL = re.compile(r"(?:WEST|EAST)\.[A-Z][A-Z0-9_]{0,15}")


def valid_id(value):
    return type(value) is str and _ID.fullmatch(value) is not None


def run_directory(base: Path, run_id: str) -> Path:
    if not valid_id(run_id) or getattr(os.path, "isreserved", lambda _: False)(run_id):
        raise ValueError("RUN_ID")
    directory = base / run_id
    if (base.is_symlink() or base.is_junction() or directory.is_symlink()
            or directory.is_junction() or directory.resolve().parent != base.resolve()):
        raise ValueError("RUN_PATH")
    return directory


def command_copy(actor, cmd):
    if type(cmd) is not dict or len(cmd) != len(_KEYS):
        raise ValueError("COMMAND_SHAPE")
    req = cmd.copy()
    if (any(type(k) is not str for k in req) or req.keys() != _KEYS
            or type(actor) is not str or not _NAME.fullmatch(actor)
            or type(req["version"]) is not int or not 0 <= req["version"] <= MAX_REQUESTS
            or any(type(v) is not str for k, v in req.items() if k != "version")
            or not all(valid_id(req[k]) for k in ("run_id", "command_id", "decision_id"))
            or not _NAME.fullmatch(req["seat_id"]) or not _NAME.fullmatch(req["action"])
            or not _CELL.fullmatch(req["to"])):
        raise ValueError("COMMAND_FIELDS")
    return req


def build_hash():
    base = Path(__file__).resolve().parents[1]
    names = ("cna_core/protocol.py", "cna_core/engine.py",
             "cna_data/contracts.py", "cna_data/references.py")
    return digest({n: hashlib.sha256((base / n).read_bytes()).hexdigest() for n in names})


def header(run_id, seed, data_hash, initial_hash):
    if not valid_id(run_id) or type(seed) is not int or not 0 <= seed < 2**63:
        raise ValueError("RUN_FIELDS")
    return {"schema": "slice.run/1", "profile": PROFILE, "run_id": run_id,
            "seed": seed, "rng": RNG, "rules_hash": RULES_HASH, "data_hash": data_hash,
            "build_hash": build_hash(), "initial_hash": initial_hash}
