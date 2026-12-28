"""P2-F private CLI. Raw orders and traces remain in local custody."""
import argparse
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE), *(str(BASE.parent/p) for p in ("p2-e","p2-d","p2-c","p2-b","p2-a","p1-r10"))]
import custody
import run_f
import intake


def demo():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("command",choices=["demo"])
    parser.add_argument("sample",choices=run_f.NAMES)
    parser.add_argument("--anchor",required=True)
    args = parser.parse_args()
    try:
        doc = intake.build()
        custody.verify(intake,doc,args.anchor)
        for row in doc["events"]:
            if row["sample"]==args.sample:
                print(json.dumps({k:row[k] for k in ("version","node","action","actor","target")}))
        finish = next(r for r in doc["finishes"] if r["id"]==args.sample)
        for row in finish["assignment"]:
            print(json.dumps({k:row[k] for k in ("version","node","action","actor","target")}))
        for row in finish["tail"]:
            print(json.dumps(row))
        print(json.dumps(next(s for s in doc["samples"] if s["id"]==args.sample),sort_keys=True))
        return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError,ImportError):
        print("BLOCKED EVIDENCE_OR_ARCHIVE",file=sys.stderr)
        return 5


if __name__=="__main__":
    raise SystemExit(demo() if sys.argv[1:2]==["demo"] else custody.main(intake))
