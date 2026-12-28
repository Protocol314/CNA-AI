"""P2-P local evidence workflow."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/k) for k in ["p2-"+x for x in "ponmlkjihgfedcba"]+["p1-r10"]]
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
        for r in doc["camps"]:
            if r["id"]==args.sample:
                print(json.dumps(dict(id=r["id"],tip=r["hash"],totals=r["totals"],sites=r["state"]["sites"])))
                return 0
        row = next(x for x in doc["episodes"] if x["id"]==args.sample)
        rounds = [[dict(target=c["info"]["target"],vacancy=c["vacancy"],levels=c["battle"]["levels"],
                        due=c["battle"]["due"]) for c in r["combats"]] for r in row["rounds"]]
        print(json.dumps(dict(id=row["id"],tip=row["hash"],rounds=rounds,prisoners=row["prisoners"]["added"])))
        return 0
    except (KeyError,ValueError,TypeError,StopIteration,IndexError,ImportError,OSError):
        print("BLOCKED EVIDENCE_OR_ARCHIVE",file=sys.stderr)
        return 5


if __name__=="__main__":
    raise SystemExit(demo() if sys.argv[1:2]==["demo"] else custody.main(intake))
