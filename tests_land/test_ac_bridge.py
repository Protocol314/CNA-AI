"""Synthetic boundary tests. The private AC pack is never loaded here."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from land.ac_bridge import _project, repairs, _remaining


def seal(row):
    body = {k: v for k, v in row.items() if k != "hash"}
    data = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    row["hash"] = hashlib.sha256(data.encode()).hexdigest()
    return row


def sample():
    end = ["CW", "AX"]
    lot = dict(side="CW", at="test", group="CW")
    order = dict(lot, mode="TEMP", quantity=5, repaired=4, allocation=[[0, 5, 4]])
    release = dict(lot, amount=4, order=0, kind="MEDIUM", status="AVAILABLE",
                   assigned=False, training=False, needs_fuel=True)
    repair = dict(orders=[order], returns=[release], fixed={"0": 4},
                  attempted=[0], finished=end.copy())
    broken = dict(owner="CW", side="CW", unit="demo", at="test", amount=6,
                  check=0, spent=0, phase="DEPOT")
    stock = dict(initial=11, ready=3, destroyed=2, unavailable=0)
    wear = dict(stocks={"demo": stock}, closing={"stocks": {"demo": stock.copy()}},
                checks=[dict(unit="demo", broken=6)])
    s = dict(units={"demo": dict(side="CW", at="test", cohesion=-2, spent="0")},
             transport={"demo": dict(mode="FOOT", required=8, issued=11)},
             recovery=dict(finished=end, markers=[broken], captures=[]),
             repair=repair, wear=wear)
    return seal(dict(id="toy", parent="toy-parent", profile="DEV-LAND-REPAIR", active="CW", state=s,
                     boundary="V", trace=[[1, "AX", 1, "HANDOFF", "OS3"]]))


class ACBridge(unittest.TestCase):
    def test_repaired_points_leave_their_marker(self):
        row = sample()
        self.assertEqual(_remaining(row), [["m0", "CW", "test", 2]])
        row["state"]["repair"]["fixed"]["0"] += 1
        with self.assertRaises(ValueError):
            _remaining(seal(row))

    def test_balance_does_not_automatically_assign(self):
        row = sample()
        self.assertEqual(_project(row), dict(
            side="CW", at="test", unit="demo", required=8, ready=3,
            returned=4, broken=2, destroyed=2, initial=11, cohesion=-2,
            parent=row["hash"]))
        self.assertEqual(row, sample())

    def test_missed_repair(self):
        e = sample()
        r = e["state"]["repair"]
        r["returns"].clear()
        r["fixed"]["0"] = 0
        r["orders"][0].update(repaired=0, allocation=[[0, 5, 0]])
        result = _project(seal(e))
        self.assertEqual((result["returned"], result["broken"]), (0, 6))

    def test_invalid_transition(self):
        for path, value in [
            (["boundary"], "IV"), (["trace", 0, -1], "OS2"),
            (["state", "repair", "finished"], ["CW", "CW"]),
            (["state", "units", "demo", "at"], "away"),
            (["state", "wear", "stocks", "demo", "ready"], 7),
            (["state", "wear", "checks", 0, "broken"], 7),
            (["state", "recovery", "markers", 0, "owner"], "AX"),
            (["state", "recovery", "markers", 0, "spent"], 1),
            (["state", "repair", "attempted"], [0, 0]),
            (["state", "repair", "orders", 0, "allocation"], [[0, 5, 4], [0, 0, 0]]),
            (["state", "repair", "orders", 0, "side"], "AX"),
            (["state", "repair", "orders", 0, "mode"], "unknown"),
            (["state", "recovery", "markers", 0, "phase"], "FIELD"),
            (["state", "repair", "fixed", "0"], 5),
            (["state", "repair", "returns", 0, "amount"], True),
            (["state", "repair", "returns", 0, "order"], False),
            (["state", "repair", "returns", 0, "needs_fuel"], False),
            (["state", "repair", "returns", 0, "assigned"], True),
        ]:
            with self.subTest(path=path):
                e = sample()
                pos = e
                for key in path[:-1]:
                    pos = pos[key]
                pos[path[-1]] = value
                with self.assertRaises(ValueError):
                    _project(seal(e))

    def test_duplicate_return(self):
        e = sample()
        e["state"]["repair"]["returns"] *= 2
        with self.assertRaises(ValueError):
            _project(seal(e))

    def test_chain_and_manifest_pins(self):
        e = sample()
        e["id"] = "renamed"
        with self.assertRaises(ValueError):
            _project(e)
        with TemporaryDirectory() as root:
            folder = Path(root) / "reference_pack/.local/p2-ac/review-001"
            folder.mkdir(parents=True)
            (folder / "manifest.json").write_bytes(b"{}")
            with self.assertRaises(ValueError):
                repairs(Path(root))

    def test_ordered_files_are_authenticated_before_projection(self):
        episodes = [seal(sample() | {"id": f"example-{i}"}) for i in range(10)]
        with TemporaryDirectory() as root:
            folder = Path(root) / "reference_pack/.local/p2-ac/review-001"
            folder.mkdir(parents=True)
            part = folder / "episodes-001.jsonl"

            def pack(rows):
                data = b"".join(json.dumps(e).encode() + b"\n" for e in rows)
                part.write_bytes(data)
                manifest = dict(parent="toy-parent", rows={"episodes": len(rows)},
                                sha256={part.name: hashlib.sha256(data).hexdigest()})
                raw = json.dumps(manifest).encode()
                (folder / "manifest.json").write_bytes(raw)
                return patch("land.ac_bridge.ANCHOR", hashlib.sha256(raw).hexdigest())

            with pack(episodes):
                self.assertEqual(list(repairs(Path(root))), [e["id"] for e in episodes])
                part.write_bytes(part.read_bytes().replace(b"example-2", b"example-x"))
                with self.assertRaises(ValueError):
                    repairs(Path(root))
            with pack(episodes + episodes[:1]):
                with self.assertRaises(ValueError):
                    repairs(Path(root))
