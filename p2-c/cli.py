"""Local private review commands, compatible with the earlier custody tools."""
import argparse
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE), *(str(BASE.parent/p) for p in ("p2-b","p2-a","p1-r10"))]
import custody
import intake
import scenarios


def demo():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("command",choices=["demo"])
    parser.add_argument("sample",choices=scenarios.NAMES)
    parser.add_argument("--anchor",required=True)
    args = parser.parse_args()
    try:
        doc = intake.build()
        custody.verify(intake,doc,args.anchor)
        for e in doc["events"]:
            if e["sample"]==args.sample and (e["checks"] or e["additions"] or e["duties"] or e["hold"]):
                print(json.dumps({k:e[k] for k in ("version","node","actor","action","checks","additions",
                                                     "duties","methods","orders","hold")},sort_keys=True))
        print(json.dumps(next(s for s in doc["samples"] if s["id"]==args.sample),sort_keys=True))
        return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError,ImportError):
        print("BLOCKED EVIDENCE_OR_ARCHIVE",file=sys.stderr)
        return 5


if __name__=="__main__":
    raise SystemExit(demo() if sys.argv[1:2]==["demo"] else custody.main(intake))
