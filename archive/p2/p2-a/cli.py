"""Local-only P2-A commands. No production engine or outbound interface."""
import argparse
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE),str(BASE.parent/"p1-r10")]
import custody
import intake


def lookup():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("table",choices=["rule","node"])
    parser.add_argument("key")
    args = parser.parse_args()
    try:
        doc = intake.build()
        custody.check(custody.digest(doc)==intake.CONTENT,"CONTENT")
        if args.table=="rule":
            row = custody.unique(doc["rules"],"case")[args.key]
            result = dict(rule=row,links=[r for r in doc["links"] if r["id"] in row["links"]],
                          control=custody.unique(doc["controls"],"case").get(args.key),
                          charts=[r for r in doc["charts"] if r["id"] in row["table_ref"]])
        else:
            row = custody.unique(doc["nodes"])[args.key]
            result = dict(node=row,edges=[e for e in doc["edges"] if e["source"]==row["id"]])
        result["issues"] = [r for r in doc["issues"] if r["id"] in row["issues"]]
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0
    except (ValueError,KeyError,ImportError,TypeError,IndexError,OSError):
        print("BLOCKED EVIDENCE_OR_KEY",file=sys.stderr)
        return 5


if __name__=="__main__":
    if sys.argv[1:2] in (["rule"],["node"]):
        raise SystemExit(lookup())
    raise SystemExit(custody.main(intake))
