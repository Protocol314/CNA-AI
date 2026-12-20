"""AU. Paired rate readings, synthetic approaches and exhaustive command rolls."""
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_mixed import _read
from land import objectives as o, raiders as r, special
from land.kernel import Session, digest, replay, require


def run():
    pin = "59699124b750c559eaedd42559b5f00cfd16fe0fcef36f0d1b3046e7852262d6"
    a, b = [_read("p2-au/reader-" + k, pin) for k in ("a", "b")]
    t = _read("p2-au/command-a", "6dd485c92ded1fafd8af1ddb5b6d2ff33823d7bd290a3cbba352dab60611c73e")
    moves, command, planes = [], [], []
    held = 0
    for kind, seed in product((*r.KINDS, "both"), range(60)):
        site = dict(field=3, planes=100) if kind == "both" else {
            kind:(1 if kind == "pipe" else 100)}
        s = r.opening(side="CW", at="a", turn=11, rules=a, sites={"a":{}, "b":site},
                      legs=[["a", "b", 1]], supplied=True)
        h = Session(r, s, seed)
        h.submit("x", 0, "CW", "RAID", ["b", kind])
        require(replay(r, s, seed, h.record()).state == h.state, "AU_REPLAY")
        keys = ["field", "planes"] if kind == "both" else [kind]
        require(int(h.state["spent"]) == 1 + b["cost"]*len(keys), "AU_CP")
        for k, d in zip(keys, h.state["rolls"], strict=True):
            n = site[k]//b["fraction"] if k in ("planes", "dump") else 1
            require(site[k] - h.state["sites"]["b"][k] == n*(d <= b["limits"][k]), "AU_LOSS")
        require(h.state["alive"] == ("planes" not in keys or h.state["rolls"][-1] != b["fatal"]),
                "AU_SURVIVAL")
        moves.append([kind, seed, h.record()["tip"]])
    faces = range(1, t["faces"]+1)
    for x, y, guarded in product(faces, faces, (False, True)):
        value = o.effect(t, [x,y], guarded=guarded)
        role = special.rommel([x,y], t, stacked=True, entire=True, combat=True)
        require(role["present"] == (x+y != t["absent_sum"]), "AU_PRESENCE")
        require(value["lost"] == (guarded and t["rommel"][x+y-2] == "guard"), "AU_COMMAND")
        command.append([x,y,guarded,value,role])
    for d, n in product(faces, range(1, 101)):
        expected, rem = divmod(n*t["sas"][d-1], 100)
        try:
            actual = o.planes(t, d, {"a":n})["a"]
        except ValueError as e:
            require(rem and str(e) == "UNRESOLVED_AU_SAS_ROUNDING", "AU_HOLD")
            held += 1
            actual = None
        else:
            require(not rem and actual == expected, "AU_SAS")
        planes.append([d, n, actual])
    records = [moves, command, planes]
    return dict(approaches=len(moves), command=len(command), air_groups=len(planes),
                held=held, anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
