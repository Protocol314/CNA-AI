"""AK. Exercise synthetic orders against sealed private tables and secondary readings."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from land import encounter, gunnery
from land.kernel import digest, replay, require
from tests_land.test_encounter import mixed, fight


def _read(rel, pin):
    raw = (ROOT / "reference_pack/.local" / (rel + ".json")).read_bytes()
    require(sha256(raw).hexdigest() == pin, "AK_TRANSCRIPTION")
    return json.loads(raw)


def tables():
    anti = _read("p2-e/anti-A", "a14849a577dfde7cfa439b63bc6753575a7d95d82a4c23e454cc2df2f8b7ea2b")
    fire = _read("p2-d/barrage-A", "e5b33ae786919901d797544e089f18e4503061d31bc79bb0d4874476a34d92ed")
    base = _read("p2-e/close-A", "42e61eabb362464af9595d13fc9a3fa8370932a7a54038f25382fd256f88c897")
    ext = _read("p2-e/overrun-A", "51799918dad94ca56badb915ebb2ce372fd0bf25a50c808ef4940bfb8037bbe2")
    return dict(anti=anti, barrage=fire, close=encounter.clash["extend"](base, ext))


def run():
    t = tables()
    r = _read("p2-e/reading-B", "10c5975009f9b0b55d8157164807d6f424fd0f78fa2b20405dbb3d418f11abf3")
    b = _read("p2-d/second", "a89aadfb46a2712d35a2286c80f45bae752db6a24c54150aa4c73a74528da219")
    a, f = t["anti"], t["barrage"]
    pairs = list(product(range(1, a["faces"]+1), repeat=2))
    records = []
    for value, col in enumerate(r["anti_by_power"]):
        for i, dice in enumerate(pairs):
            for active in (True, False):
                raw = value * a["divisor"] if value else a["zero_raw_max"]
                actual = gunnery.anti(a, raw, list(dice), active)
                require(actual == col[max(0, i//2-int(active))], "AK_ANTI")
                records.append(["A", value, list(dice), active, actual])
    anti = len(records)
    for n, cap in enumerate(b["line"]["none_last_by_points"], 1):
        for x, y in pairs:
            actual = gunnery.barrage(f, n*f["divisor"], [x, y])
            require(actual == ("NONE" if 10*x+y <= cap else "PIN"), "AK_BARRAGE")
            records.append(["B", n, x, y, actual])
    barrage = len(records) - anti
    blocked = complete = pins = 0
    for seed in range(96):
        s = mixed()
        s["tables"] = t
        s["active"] = "AX" if seed % 2 else "CW"
        for k, u in s["units"].items():
            if u["gun"]:
                u["gun"] = (1+seed%len(b["line"]["none_last_by_points"])) * f["divisor"]
            if u["anti"]:
                u["anti"] = (1+seed%len(r["anti_by_power"])) * a["divisor"]
        game = fight(s, seed)
        trace, end = game.record(), game.state
        require(replay(encounter, s, seed, trace).state == end, "AK_MIXED_REPLAY")
        require(all(k not in end["assignments"] for k in end["pinned"]), "AK_PIN")
        pins += len(end["pinned"])
        if end["phase"] == "DONE":
            complete += 1
        else:
            require(end["phase"] == "BLOCKED" and end["reason"].startswith("UNRESOLVED"), "AK_STOP")
            blocked += 1
        records.append(["E", seed, trace])
    require(complete and pins, "AK_COVERAGE")
    return dict(anti=anti, barrage=barrage, pins=pins, completed=complete,
                blocked=blocked, anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
