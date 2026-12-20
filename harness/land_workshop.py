"""AF: compare the private AC transcription and the independent extension readings."""
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from land import workshop
from land.kernel import digest, require

LOCAL = ROOT / "reference_pack/.local"


def _read(name, pin):
    data = (LOCAL / name).read_bytes()
    require(sha256(data).hexdigest() == pin, "AF_PIN")
    return json.loads(data)


def run():
    a = _read("p2-ac/repair-A.json", "8d798924dab49ba02d4020ce6a166975793484891ac20e7e9fd7b3e59ab0eec7")
    b = _read("p2-ac/repair-B.json", "060c5593af86e5226b9d08c1f3313ee403b81260e0a22a87ea6ed3111f38dd6e")
    ext = _read("p2-af/extension-v1.json", "e90f6a542d543aeb498332bd2747f400028f9f15f3f22e5fbacd27af7e0f3b72")
    require(digest(ext["extra"]) == "09e4f454613aeb865a2d1aaed0071e6629b8dc1918abd4236c1e41af85a50c87",
            "AF_SECOND_READER")
    require(all(mask == [True, False] for mask in ext["marked"]), "AF_MARKS")
    for i, mode in enumerate(a["modes"]):
        for die, row in enumerate(a["rows"], 1):
            require(next(x for end, x in b[mode] if die <= end) == row[i], "AF_AC_COMPARE")
    faces = len(a["rows"])
    rules = dict(no_single=a["exception"], correction=ext["correction"],
                 single_rows={}, price=[2, 1])
    sites = a["modes"][1:]
    for i, mode in enumerate(sites):
        base = [row[i+1] for row in a["rows"]]
        rules[mode] = base + [row[i] for row in ext["extra"]]
        rules["single_rows"][mode] = [j for j, n in enumerate(base, 1) if n == a["exception"]]
        rules["single_rows"][mode] += [faces+j for j, marks in enumerate(ext["marked"], 1) if marks[i]]
    records = []
    for i, mode in enumerate(sites):
        for damage, shift in enumerate(ext["correction"]):
            s = dict(site={"damage": damage}, lots=[{"family": "TANK"}], rules=rules)
            for die in range(1, faces+1):
                target = die + shift
                for n in range(1, 101):
                    result = workshop._quote(s, [0], mode, n, die)
                    if target > faces:
                        rate = ext["extra"][target-faces-1][i]
                        skip = n == 1 and ext["marked"][target-faces-1][i]
                    else:
                        rate = next(x for end, x in b[mode] if target <= end)
                        skip = [n, rate] == b["ignore"]
                    whole, part = divmod(n*rate, 100)
                    require(result["capacity"] == (0 if skip else whole + bool(part)), "AF_RESULT")
                    records.append([mode, damage, die, n, result["capacity"]])
    return dict(comparisons=len(records), anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
