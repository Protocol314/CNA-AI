"""P2-I private CLI. Raw orders and traces remain in local custody."""
import argparse
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE), *(str(BASE.parent/p) for p in ("p2-h","p2-g","p2-f","p2-e","p2-d","p2-c","p2-b","p2-a","p1-r10"))]
import custody
import intake


def demo():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("command",choices=["demo"])
    parser.add_argument("sample",choices=(*intake.game_i.CASES,*intake.game_i.STOPS,"missing","morale","half","pinned"))
    parser.add_argument("--anchor",required=True)
    args = parser.parse_args()
    try:
        doc = intake.build()
        custody.verify(intake,doc,args.anchor)
        for r in doc["gaps"]+doc["stops"]+doc["rechecks"]:
            if r["id"]==args.sample:
                print(json.dumps(dict(id=r["id"],case=r.get("case",{"fraction":"15.83","blank":"15.79"}.get(r["id"])),status=r["status"],reason=r.get("reason"))))
                return 5
        row = next(s for s in doc["samples"] if s["id"]==args.sample)
        episode = next(r for r in doc["episodes"] if r["id"]==args.sample)
        battle = episode["battle"]
        print(json.dumps(dict(origins=len(battle["origins"]),defenders=len(battle["plan"]),
                              steps=len(battle["movement"]),vacated=episode["closing"]["vacated"])))
        print(json.dumps(row,sort_keys=True))
        return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError,ImportError,StopIteration):
        print("BLOCKED EVIDENCE_OR_ARCHIVE",file=sys.stderr)
        return 5


if __name__=="__main__":
    raise SystemExit(demo() if sys.argv[1:2]==["demo"] else custody.main(intake))
