"""P2-W local evidence workflow."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/k) for k in ["p2-"+x for x in "wvutsrqponmlkjihgfedcba"]+["p1-r10"]]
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
        row = next(x for x in doc["episodes"] if x["id"]==args.sample)
        print(json.dumps(dict(id=row["id"],tip=row["hash"],policy=row["policy"],
                              trace=row["trace"],boundary=row["boundary"],
                              orders=[[e["actor"],e["action"],e["args"]] for e in row["commands"]],
                              awards=row["state"]["awards"],closing=row["state"]["closing"],
                              ledger=row["state"]["ledger"],totals=row["totals"],
                              receipts=row["state"]["receipts"],orphaned=row["state"]["orphaned"],
                              exits=row["state"]["escapes"],
                              rounds=[{k:t.get(k) for k in ("side","cycle","walk","report","target","surrendered")}
                                      for t in row["state"]["rounds"]]),indent=2))
        return 0
    except (KeyError,ValueError,TypeError,StopIteration,IndexError,ImportError,OSError):
        print("BLOCKED EVIDENCE_OR_ARCHIVE",file=sys.stderr)
        return 5


if __name__=="__main__":
    raise SystemExit(demo() if sys.argv[1:2]==["demo"] else custody.main(intake))
