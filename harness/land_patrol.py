"""AN. Compare private readers, play bounded sorties and validate phase exits."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "reference_pack/.local"
sys.path.insert(0, str(ROOT))
from land import patrol
from land.kernel import Session, digest, replay, require
from tests_land.test_patrol import fixture


def _raw(rel, pin):
    raw = (LOCAL/rel).read_bytes()
    require(sha256(raw).hexdigest() == pin, "AN_PIN")
    return raw


def run():
    a = json.loads(_raw("p2-an/reader-a.json",
                   "75cf616c552f08cb41d0abab1260eb52f56f4efa37314be0d38452acba0ebc7e"))
    b = json.loads(_raw("p2-an/reader-b.json",
                   "047537de605c576fed52d9a41195dd2f9f0419d3c5d4dcb90cded659eb303445"))
    require(a == b | {"recon":list(map(list, zip(*b["recon"], strict=True)))}, "AN_DUPLICATE")
    rows = _raw("p2-a/review-001/edges-001.jsonl",
                "c3cd9d6c097c23bc1f5d7fcdbe0bb1cafd6845f27dbff633639d6bcd929f1463")
    graph = {e["guard"]: e["target"] for e in map(json.loads, rows.splitlines())
             if e["source"] == "HANDOFF"}
    results, records = Counter(), []
    for seed in range(180):
        leading = bool(seed//3 % 2)
        stage = seed%3+1
        initial = fixture(defense="aa" if seed%5 == 0 else "line",
                          first="AX" if leading else "CW", os=stage)
        initial["tables"] = a | dict(faces=len(a["objective"]))
        n = 1 + seed//2 % len(b["recon"])
        for key in ("ammo", "fuel"):
            initial["cells"]["a"][key] = n*initial["rules"][key]
        if seed % 2:
            initial["units"]["scout"]["kind"] = "motor"
        h = Session(patrol, initial, seed)
        h.submit("go", 0, "AX", "PATROL", ["b", {"scout": n}])
        for _ in range(20):
            if h.state["phase"] in ("BLOCKED", "DONE"):
                break
            for actor in ("CW", "AX"):
                menu = h.candidates(actor)
                if menu:
                    h.submit(str(h.version), h.version, actor, *menu[0])
                    break
            else:
                raise ValueError("AN_STALL")
        end = h.state
        require(end["phase"] in ("BLOCKED", "DONE"), "AN_EXHAUSTED")
        if end["phase"] == "DONE":
            guard = "LEADING" if leading else "AFTER"+str(stage)
            require(graph[guard] == end["next"][0], "AN_HANDOFF")
            results[guard] += 1
        else:
            results[end["reason"]] += 1
        require(replay(patrol, initial, seed, h.record()).state == end, "AN_REPLAY")
        records.append([seed, h.record()])
    require(graph.keys() <= results.keys(), "AN_COVERAGE")
    return dict(checked=len(records), results=dict(results), anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
