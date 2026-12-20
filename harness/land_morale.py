"""AM. Separate the old gap from the extension's explicit surrender rows."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from land import morale
from land.kernel import require, digest


def read(key, pin):
    raw = (ROOT / ("reference_pack/.local/p2-" + key + ".json")).read_bytes()
    require(sha256(raw).hexdigest() == pin, "AM_INPUT")
    return json.loads(raw)


def readings():
    a = read("f/morale-A", "3009e771f1c680bb9aeb3a4535912b6bbcd3b99c396e742bfb4d773a4775246b")
    b = read("f/morale-B", "a47c9c042ad2f462c7661b74c1d5b5807a103409eac6fff4651223a6b5c06c26")
    extra = read("m/extra-A", "bee7436dabde6f749c84a88ac091f504ebeb2bb16b83f82933fbe02ff8723b11")
    other = read("m/extra-B", "a127e8a9e9531fefacfa4c004885b2606f799e8658a0de56cf747053dcc3340b")
    require(a.keys() == b.keys() and extra.keys() == other.keys() and a.keys().isdisjoint(extra),
            "AM_SCOPE")
    return a | extra, b | other, set(extra)


def run():
    primary, second, extended = readings()
    faces = max(row[-1][0]//10 for row in primary.values())
    records, gaps, explicit = [], 0, 0
    for row, x, y in product(sorted(primary), range(1, faces+1), range(1, faces+1)):
        v = morale.raw(primary, int(row), [x, y], faces)
        other = next(value for lo, value in reversed(second[row]) if 10*x+y >= lo)
        require(type(v) is type(other) and v == other, "AM_DISAGREEMENT")
        kind = "ADJUST"
        if v is None:
            if row in extended:
                explicit += 1
                kind = "S"
            else:
                gaps += 1
                kind = "UNRESOLVED"
        records.append([row, x, y, kind, v])
    return dict(checked=len(records), missing=gaps, explicit=explicit, anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
