"""AS. Matched readings only. Conflict branches have no default recipes."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from land import works
from land.kernel import Session, digest, replay, require
from tests_land.test_works import worksite, post


def _load(label, pin):
    raw = (ROOT/f"reference_pack/.local/p2-as/reader-{label}.json").read_bytes()
    require(sha256(raw).hexdigest() == pin, "AS_READING")
    return json.loads(raw)


def run():
    a = _load("a", "e9e6047ce6dc65161170597031e7bb8a4a6538257ead6b9c2fa5cb188e6f720f")
    b = _load("b", "b182efecd797adb665aaac54701dc7be390bc186bc3b78f6358a5b8919e1b258")
    require(digest(a) == digest(b), "AS_CONFLICT")
    records = []
    for kind, heat, disruption in product(sorted(a["durations"]), (False, True), ("none", "pin", "cp")):
        s = worksite()
        s["rules"].update(a, banned=["rail", "facility"])
        site = s["sites"]["tile"]
        for asset in ("fuel", "ammo", "stores", "water"):
            site[asset] = 1024
        ids = ["a", "i"] if kind == "fort" else (["i"] if kind == "road" else ["a"])
        s["jobs"] = {"order":dict(at="tile", crew=ids, kind=kind)}
        duration = b["durations"][kind]+int(disruption != "none")
        s["windows"] = [dict(weather={"tile":"hot" if heat else "normal"}, events={})
                        for _ in range(duration+1)]
        if disruption != "none":
            s["windows"][0]["events"][ids[0]] = {disruption:True if disruption == "pin" else 1}
        h = Session(works, s)
        for tick in range(duration):
            post(h, "START" if not tick else "CONTINUE", "order")
            post(h, "CLOSE")
            require(not any(e[-1] == "COMPLETE" for e in h.state["history"]), "AS_EARLY")
            post(h, "OPEN")
        end = h.state
        require(not end["current"] and end["history"][-1][-1] == "COMPLETE", "AS_LATE")
        need = b["supplies"][kind] | dict(water=duration*b["hot"]*int(heat))
        for asset in ("fuel", "ammo", "stores", "water"):
            require(site[asset] - end["sites"]["tile"][asset] == need.get(asset, 0), "AS_CHARGE")
        require(replay(works, s, 0, h.record()).state == end, "AS_REPLAY")
        records.append([kind, heat, disruption, h.record()])
    return dict(verified=len(records), kinds=len(b["durations"]), anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
