"""Bounded wire format and trust anchor for the two synthetic documents."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import stat

from .references import ReferenceIndex, validate_references

BUNDLE = Path(__file__).resolve().parents[2] / "schemas"
PIN = "27db5ab2173dea2986569cc265266e7120cf3a9b4b3d121f815815bf5e8ba377"
PROFILE = "DEV-SLICE"
MAX_JSON = 65536


def canonical(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("DUPLICATE_KEY")
        result[key] = value
    return result


def _integer(text):
    if len(text) > 19:
        raise ValueError("INTEGER_SIZE")
    return int(text)


def _invalid_number(_):
    raise ValueError("NOT_INTEGER")


def parse(raw: bytes):
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_JSON:
        raise ValueError("JSON_SIZE")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                           parse_int=_integer, parse_float=_invalid_number,
                           parse_constant=_invalid_number)
        stack = [(value, 1)]
        while stack:
            obj, level = stack.pop()
            if level > 12:
                raise ValueError("JSON_DEPTH")
            if type(obj) in (dict, list):
                children = obj.values() if type(obj) is dict else obj
                stack.extend((child, level + 1) for child in children)
        canonical(value)  # rejects unpaired surrogates, including keys
        return value
    except (RecursionError, UnicodeError, json.JSONDecodeError):
        raise ValueError("INVALID_JSON") from None


def read_file(path: Path, limit=MAX_JSON) -> bytes:
    """Read a fixed local filename, without following a file link."""
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise ValueError("INVALID_FILE")
        with path.open("rb") as stream:
            if not os.path.samestat(info, os.fstat(stream.fileno())):
                raise ValueError("FILE_CHANGED")
            raw = stream.read(limit + 1)
        if len(raw) != info.st_size:
            raise ValueError("FILE_CHANGED")
        return raw
    except OSError:
        raise ValueError("UNREADABLE_FILE") from None


@dataclass(frozen=True, slots=True)
class Dataset:
    data_hash: str
    index: ReferenceIndex


def load_dataset(root: Path = BUNDLE) -> Dataset:
    # The caller cannot bless modified inputs by updating an adjacent manifest.
    manifest = parse(read_file(root / "manifest.json"))
    if digest(manifest) != PIN:
        raise ValueError("UNTRUSTED_MANIFEST")
    sources = []
    for record in manifest["sources"]:
        doc = parse(read_file(root / (record["id"] + ".json")))
        if digest(doc) != record["sha256"]:
            raise ValueError("SOURCE_MISMATCH")
        sources.append(doc)
    return Dataset(PIN, validate_references(*sources))
