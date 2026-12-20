"""Private B rail limits, synthetic line. Brute-force the single-rider envelope."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from land import rail
from land.kernel import Session, digest, replay, require


def run():
    a, b = [], []
    for key, expected in (
        ("A", "14f822041af0f43df57365a3ac155fe0245d8c0f2b27876f9e7858c9e6e3f211"),
        ("B", "f48ef8a79e02638a2c247112534cf979aba89b0b848bd03a5da7979a3cec1653")):
        data = (ROOT / f"reference_pack/.local/p2-b/rail-{key}.json").read_bytes()
        require(sha256(data).hexdigest() == expected, "AG_SOURCE")
        row = json.loads(data)
        (a if key == "A" else b).extend(row[k] for k in ("rail_limit", "cost", "directions"))
    require(a == b, "AG_PAIR")
    limit = a[0]
    line = list("abcde")
    checks = routes = 0
    confirmations = []
    for origin, mask, weight, spent in product(range(5), range(32), (limit, limit+1), (0, 1)):
        closed = [name for j, name in enumerate(line) if mask & (1 << j)]
        init = rail.opening(line, closed, [], [], [], limit,
                {"u": dict(at=line[origin], start=line[origin], spent=spent,
                           kind="UNIT", stack=weight)}, {k: limit+2 for k in line})
        choices = Session(rail, init).candidates("CW")
        for end, dest in enumerate(line):
            if origin == end:
                continue
            lo, hi = sorted((origin, end))
            open_track = not any(mask & (1 << i) for i in range(lo, hi+1))
            valid = not spent and weight <= limit and open_track
            require((["RAIL", ["u", dest]] in choices) == valid, "AG_REFERENCE")
            checks += 1
            if valid:
                h = Session(rail, init)
                h.submit("travel", 0, "CW", "RAIL", ["u", dest])
                h.submit("end", 1, "CW", "END_RAIL", [])
                require(replay(rail, init, 0, h.record()).state == h.state, "AG_REPLAY")
                confirmations.append(dict(initial=init, seed=0, record=h.record()))
                routes += 1
    return dict(boundaries=checks, replayed=routes, anchor=digest(confirmations)), confirmations


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
