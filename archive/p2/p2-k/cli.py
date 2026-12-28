"""P2-K private CLI. Raw orders and traces remain in local custody."""
import argparse
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE), *(str(BASE.parent/p) for p in ("p2-j","p2-i","p2-h","p2-g","p2-f","p2-e","p2-d","p2-c","p2-b","p2-a","p1-r10"))]
import custody
import intake


def demo():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("command",choices=["demo"])
    parser.add_argument("sample",choices=(*intake.game_k.CASES,*intake.game_k.STOPS,"missing","morale"))
    parser.add_argument("--anchor",required=True)
    args = parser.parse_args()
    try:
        doc = intake.build()
        custody.verify(intake,doc,args.anchor)
        for stop in doc["stops"]+doc["gaps"]:
            if stop["id"]==args.sample:
                print(json.dumps(dict(id=args.sample,status=stop["status"],reason=stop.get("reason"))))
                return 5
        row = next(s for s in doc["samples"] if s["id"]==args.sample)
        episode = next(r for r in doc["episodes"] if r["id"]==args.sample)
        window = next(r for r in doc["windows"] if r["id"]==args.sample)["follow"]
        print(json.dumps(dict(moved=len(episode["battle"]["movement"]),
                              extra=sum(episode["battle"]["extra"].values()),
                              transitions=len(window["events"])+1,status=window["snapshots"]["status"])))
        print(json.dumps(row,sort_keys=True))
        return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError,ImportError,StopIteration):
        print("BLOCKED EVIDENCE_OR_ARCHIVE",file=sys.stderr)
        return 5


if __name__=="__main__":
    raise SystemExit(demo() if sys.argv[1:2]==["demo"] else custody.main(intake))
