"""Read the pinned private AC closing ledger without importing its executable code.

This adapter is deliberately narrow. The AC repair corpus has one historical
carrier per repair episode. Repaired points are still unassigned, and a
towed but unrepaired fragment remains broken at its destination.
"""
from hashlib import sha256
import json
from pathlib import Path


ANCHOR = "2ed96d9b73c16be05e676f41e386187413e1f128dbde8bb5d3a45ca988a502a6"


def _require(condition):
    if not condition:
        raise ValueError("AC_HANDOFF")


def _digest(obj):
    # AC used unescaped UTF-8. Newer land sessions have a separate encoding.
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _count(value):
    _require(type(value) is int and value >= 0)
    return value


def _read(folder, name, expected):
    path = folder / name
    _require(path.is_file() and not path.is_symlink())
    data = path.read_bytes()
    _require(sha256(data).hexdigest() == expected)
    return data


def _project(episode):
    """Check the authenticated carrier, damaged stock and individual releases."""
    _require(_digest({k: v for k, v in episode.items() if k != "hash"}) == episode["hash"])
    s = episode["state"]
    r, recovery, wear = s["repair"], s["recovery"], s["wear"]
    side = episode["active"]
    other = {"CW": "AX", "AX": "CW"}[side]
    _require(episode["profile"] == "DEV-LAND-REPAIR" and episode["boundary"] == "V"
             and episode["trace"][-1][1] == other
             and episode["trace"][-1][-2:] == ["HANDOFF", "OS3"]
             and r["finished"] == recovery["finished"] == [side, other])
    _require(len(s["transport"]) == 1 and not recovery["captures"])
    unit, = s["transport"]
    line, lift = s["units"][unit], s["transport"][unit]
    at = line["at"]
    stock = wear["stocks"][unit]
    _require(line["side"] == side and line["spent"] == "0" and lift["mode"] == "FOOT"
             and type(line["cohesion"]) is int and _count(lift["required"]) > 0)
    for key in ("initial", "ready", "destroyed", "unavailable"):
        _require(_count(stock[key]) == _count(wear["closing"]["stocks"][unit][key]))
    _require(stock["unavailable"] == 0 and stock["initial"] == _count(lift["issued"]))

    marks = recovery["markers"]
    damage = [_count(c["broken"]) for c in wear["checks"]]
    for marker in marks:
        index = _count(marker["check"])
        _require(marker["unit"] == unit and marker["side"] == marker["owner"] == side
                 and index < len(damage) and wear["checks"][index]["unit"] == unit
                 and _count(marker["amount"]) > 0)
        damage[index] -= marker["amount"]
    _require(not any(damage))

    # Derive releases from the allocation ledger. A zero result issues no lot.
    releases, fixed = [], {}
    for number, order in enumerate(r["orders"]):
        _require(order["side"] == side and order["at"] == at
                 and order["mode"] in ("FIELD", "TEMP", "MAJOR")
                 and order["group"] == ("CW" if side == "CW" else "DE"))
        quantity = repaired = 0
        for index, used, success in order["allocation"]:
            _require(_count(index) < len(marks) and index not in fixed)
            marker = marks[index]
            _require(marker["at"] == at and _count(marker["spent"]) == 0
                     and marker["phase"] in ("FIELD", "DEPOT")
                     and (order["mode"] == "FIELD" or marker["phase"] == "DEPOT")
                     and _count(success) <= _count(used) <= marker["amount"])
            quantity += used
            repaired += success
            fixed[index] = success
        _require(quantity == _count(order["quantity"]) > 0
                 and repaired == _count(order["repaired"]))
        if repaired:
            releases.append(dict(side=side, at=at, group=order["group"], amount=repaired,
                                 order=number, kind="MEDIUM", status="AVAILABLE",
                                 assigned=False, training=False, needs_fuel=True))
    _require(_digest([list(fixed), {str(i): n for i, n in fixed.items()}, releases]) ==
             _digest([r["attempted"], r["fixed"], r["returns"]]))
    returned = sum(fixed.values())
    broken = sum(m["amount"] for m in marks) - returned
    _require(stock["initial"] == stock["ready"] + stock["destroyed"] + broken + returned)
    return dict(side=side, at=at, unit=unit, required=lift["required"], ready=stock["ready"],
                returned=returned, broken=broken, destroyed=stock["destroyed"],
                initial=stock["initial"], cohesion=line["cohesion"], parent=episode["hash"])


def _remaining(episode):
    row = _project(episode)
    state = episode["state"]
    survivors = []
    for i, marker in enumerate(state["recovery"]["markers"]):
        count = marker["amount"] - state["repair"]["fixed"].get(str(i), 0)
        if count:
            survivors.append([f"m{i}", marker["owner"], marker["at"], count])
    _require(sum(m[-1] for m in survivors) == row["broken"])
    return survivors


def _read_orders(root, projection):
    """Return all AC episodes with repair orders, including failed attempts.

    Only the manifest and its pinned episode files are needed. A caller cannot
    supply replacement digests, an unsealed row, or an alternative ruleset.
    """
    root = Path(root).resolve(strict=True)
    folder = root / "reference_pack/.local/p2-ac/review-001"
    _require(folder.resolve(strict=True) == folder)
    manifest = json.loads(_read(folder, "manifest.json", ANCHOR))
    seen, result = set(), {}
    for name, expected in sorted(manifest["sha256"].items()):
        if not name.startswith("episodes-"):
            continue
        for line in _read(folder, name, expected).splitlines():
            e = json.loads(line)
            key = e["id"]
            _require(key not in seen and e["parent"] == manifest["parent"])
            seen.add(key)
            if e["state"]["repair"]["orders"]:
                result[key] = projection(e)
    _require(len(seen) == manifest["rows"]["episodes"] and len(result) == 10)
    return result


def repairs(root: Path) -> dict[str, dict]:
    return _read_orders(root, _project)


def remnants(root: Path) -> dict[str, list]:
    return _read_orders(root, _remaining)
