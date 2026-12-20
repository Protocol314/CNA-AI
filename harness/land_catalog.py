"""Read only authenticated P1 snapshots. Public reports retain aggregate checks."""
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "reference_pack/.local"
sys.path.insert(0, str(ROOT))
from land.kernel import require

_PINS = {12:"d0fb7907b74a6abcf42ba4b2c354273850534382a351fe3e1a820254688a025e",
         13:"731851d9cbe811ef309fc1098ea23060c1f0b6c9d6c5a6ebef1f09295f9d5f5a"}


def _raw(path, pin):
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == pin, "CATALOG_PIN")
    return raw


def archive(round_id):
    folder = LOCAL/f"p1-r{round_id}"/f"review-{round_id:03}"
    return folder, json.loads(_raw(folder/"manifest.json", _PINS[round_id]))


def rows(key, round_id=12):
    folder, manifest = archive(round_id)
    n = manifest["rows"][key]
    result = []
    for name, pin in sorted(manifest["sha256"].items()):
        if name.startswith(key+"-") and name.endswith(".jsonl"):
            result.extend(map(json.loads, _raw(folder/name, pin).splitlines()))
    require(len(result) == n, "CATALOG_COUNT")
    return result


def index(key, round_id=12):
    data = rows(key, round_id)
    items = {item["id"]:item for item in data}
    require(len(items) == len(data), "CATALOG_DUPLICATE")
    return items
