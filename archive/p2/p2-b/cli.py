"""Local entry point for P2-B. Reproduction never rewrites a prior run."""
import argparse
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE),str(BASE.parent/"p2-a"),str(BASE.parent/"p1-r10")]
import custody
import fixtures
import intake


def demo():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("command",choices=["demo"])
    parser.add_argument("name",choices=fixtures.NAMES)
    parser.add_argument("--anchor",required=True)
    args = parser.parse_args()
    try:
        doc = intake.build()
        custody.verify(intake,doc,args.anchor)
        for e in doc["events"]:
            if e["sample"]!=args.name:
                continue
            if e["rng"] or e["costs"] or e["action"]=="RAIL" or e["closed"]:
                print(json.dumps({k:e[k] for k in ("gt","os","node","actor","action","choice",
                                                   "costs","detachment","after_units")},sort_keys=True))
        return 0
    except (ValueError,KeyError,TypeError,IndexError,OSError,ImportError):
        print("BLOCKED EVIDENCE_OR_ARCHIVE",file=sys.stderr)
        return 5


if __name__=="__main__":
    raise SystemExit(demo() if sys.argv[1:2]==["demo"] else custody.main(intake))
