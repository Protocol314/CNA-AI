"""P2-O private CLI. Raw orders and traces remain in local custody."""
import argparse
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE), *(str(BASE.parent/p) for p in ("p2-n","p2-m","p2-l","p2-k","p2-j","p2-i","p2-h","p2-g","p2-f","p2-e","p2-d","p2-c","p2-b","p2-a","p1-r10"))]
import custody
import intake


def demo():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("command",choices=["demo"])
    parser.add_argument("sample")
    parser.add_argument("--anchor",required=True)
    args = parser.parse_args()
    try:
        doc = intake.build()
        custody.verify(intake,doc,args.anchor)
        for stop in doc["gaps"]:
            if stop["id"]==args.sample:
                print(json.dumps(dict(id=args.sample,status=stop["status"],reason=stop.get("reason"))))
                return 5
        for t in doc["escorts"]:
            if t["id"]==args.sample:
                print(json.dumps(dict(id=t["id"],tip=t["hash"],phase=t["state"]["phase"],
                                      totals=t["totals"],camp=t["state"]["camp"])))
                return 0
        for t in doc["fates"]:
            if t["id"]==args.sample:
                print(json.dumps(dict(id=t["id"],tip=t["hash"],phase=t["closing"]["phase"])))
                return 0
        row = next(s for s in doc["samples"] if s["id"]==args.sample)
        episode = next(r for r in doc["episodes"] if r["id"]==args.sample)
        print(json.dumps(row|dict(cycles=len(episode["rounds"]),
                         prisoners=episode["prisoners"]["added"],index_end=episode["closing"]["index"]),sort_keys=True))
        return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError,ImportError,StopIteration):
        print("BLOCKED EVIDENCE_OR_ARCHIVE",file=sys.stderr)
        return 5


if __name__=="__main__":
    raise SystemExit(demo() if sys.argv[1:2]==["demo"] else custody.main(intake))
