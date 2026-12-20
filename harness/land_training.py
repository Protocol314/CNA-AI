"""AP. Compare authenticated rates and replay synthetic cohorts across consecutive OS."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from land import refit
from land.kernel import Session, digest, replay, require
from tests_land.test_refit import stage


def _read(label, pin):
    raw = (ROOT/f"reference_pack/.local/p2-ap/reader-{label}.json").read_bytes()
    require(sha256(raw).hexdigest() == pin, "AP_SOURCE")
    return json.loads(raw)


def run():
    rates = _read("a", "7f459fbc82591e292f827f605934b3a4267035c8a00ffbf0b1335dadef9c0395")
    check = _read("b", "f29e0c924f0bdbcae94cbd7a66a2a10dd870b13843c1acd6af94c6b4fe5be241")
    require(digest(rates) == digest(check), "AP_READERS")
    traces = []
    for side, kind, delay in product(("AX", "CW"), sorted(rates["periods"]), (0, 1, 2)):
        s = stage()
        rules = s["rules"] | rates
        at = rules["schools"][side][0]
        trainer = s["units"]["i"] | dict(at=at, side=side, kind="tank" if kind=="tank" else "infantry")
        trainee = s["units"]["b"] | dict(at=at, side=side, kind=kind, progress=0)
        units = dict(i=trainer, b=trainee)
        points = {"s":s["points"]["s"] | dict(at=at, side=side, kind=kind, progress=0)}
        plan = {"s":"i" if kind != "gun" else ""}
        period = check["periods"][kind]
        for tick in range(period+delay):
            points["s"]["spent"] = str(int(tick < delay))
            initial = refit.opening(units, points, rules, side, {"off":{}, "course":plan})
            game = Session(refit, initial)
            game.submit("stage", 0, side, "TRAIN", ["course"])
            end = game.state
            require(end["points"]["s"]["trained"] == (tick+1 == period+delay), "AP_EARLY")
            require(replay(refit, initial, 0, game.record()).state == end, "AP_REPLAY")
            traces.append([side, kind, delay, tick, game.record()])
            units, points = end["units"], end["points"]
        initial = refit.opening(units, points, rules, side, {"off":{}})
        game = Session(refit, initial)
        game.submit("post", 0, side, "REFIT", ["s", check["block"]])
        after = game.state
        require(after["units"]["b"]["steps"] == units["b"]["steps"]+check["block"] and
                after["units"]["b"]["spent"] == str(check["cost"]), "AP_APPLIED")
        require(replay(refit, initial, 0, game.record()).state == after, "AP_RECEIPT")
        traces.append([side, kind, delay, "post", game.record()])
    return dict(cohorts=2*len(rates["periods"])*3, replays=len(traces), anchor=digest(traces)), traces


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
