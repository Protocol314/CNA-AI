"""P2-G private CLI. Raw orders and traces remain in local custody."""
import argparse
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE), *(str(BASE.parent/p) for p in ("p2-f","p2-e","p2-d","p2-c","p2-b","p2-a","p1-r10"))]
import custody
import intake


def demo():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("command",choices=["demo"])
    parser.add_argument("sample",choices=(*intake.REOPEN,*intake.play_g.NAMES,"missing","morale"))
    parser.add_argument("--anchor",required=True)
    args = parser.parse_args()
    try:
        doc = intake.build()
        custody.verify(intake,doc,args.anchor)
        for r in doc["gaps"]:
            if r["id"]==args.sample:
                print(json.dumps(dict(id=r["id"],case=r["case"],status=r["status"])))
                return 5
        row = next(s for s in doc["samples"] if s["id"]==args.sample)
        for c in doc["cycles"]:
            if c["id"]==args.sample:
                print(json.dumps(dict(cycle=c["after"]["cursor"]["cycle"],prefix=len(c["prefix"]),
                                      joint=len(c["assignment"]),targets=len(c["results"]),
                                      node=c["after"]["cursor"]["node"])))
        print(json.dumps(row,sort_keys=True))
        return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError,ImportError,StopIteration):
        print("BLOCKED EVIDENCE_OR_ARCHIVE",file=sys.stderr)
        return 5


if __name__=="__main__":
    raise SystemExit(demo() if sys.argv[1:2]==["demo"] else custody.main(intake))
