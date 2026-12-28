"""P2-J private CLI. Raw orders and traces remain in local custody."""
import argparse
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE), *(str(BASE.parent/p) for p in ("p2-i","p2-h","p2-g","p2-f","p2-e","p2-d","p2-c","p2-b","p2-a","p1-r10"))]
import custody
import intake


def demo():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("command",choices=["demo"])
    parser.add_argument("sample",choices=(*intake.game_j.CASES,"missing","morale","composition",
                                          "addendum","rebuild"))
    parser.add_argument("--anchor",required=True)
    args = parser.parse_args()
    try:
        doc = intake.build()
        custody.verify(intake,doc,args.anchor)
        stops = {r["id"]:r["status"] for r in doc["gaps"]}
        stops.update(composition=doc["rechecks"][0]["status"],addendum=doc["addendum"]["status"],
                     rebuild=doc["rebuilt"][0]["status"])
        if args.sample in stops:
            print(json.dumps(dict(id=args.sample,status=stops[args.sample])))
            return 5
        row = next(s for s in doc["samples"] if s["id"]==args.sample)
        episode = next(r for r in doc["episodes"] if r["id"]==args.sample)
        cap = episode["battle"]["capacity"]
        print(json.dumps(dict(removed=len(episode["closing"]["removed"]),before=cap["before"],
                              after=cap["after"],changed=cap["prior"]!=cap["current"])))
        print(json.dumps(row,sort_keys=True))
        return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError,ImportError,StopIteration):
        print("BLOCKED EVIDENCE_OR_ARCHIVE",file=sys.stderr)
        return 5


if __name__=="__main__":
    raise SystemExit(demo() if sys.argv[1:2]==["demo"] else custody.main(intake))
