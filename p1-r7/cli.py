"""Publish only the pinned R7 private revision, or audit it without writing."""
import argparse
import json
from pathlib import Path
import re
import sys
import unittest

BASE = Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    commands = parser.add_subparsers(dest="action",required=True)
    for name in ("test","audit","apply","verify"):
        cmd = commands.add_parser(name,allow_abbrev=False)
        if name in ("apply","verify"):
            cmd.add_argument("--anchor",required=True)
    args = parser.parse_args()
    if args.action=="test":
        suite = unittest.defaultTestLoader.discover(str(BASE/"tests"))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.testsRun and result.wasSuccessful() else 1
    if args.action in ("apply","verify") and not re.fullmatch("[0-9a-f]{64}",args.anchor):
        return 2
    try:
        import review7
        import vault7
        doc = review7.build()
        if args.action=="apply":
            anchor = vault7.publish(doc,args.anchor)
        elif args.action=="verify":
            anchor = vault7.verify(doc,args.anchor)
        else:
            _,anchor = vault7.encode(doc)
        summary = review7.summarize(doc)
        if args.action=="audit":
            summary["planned_private"] = summary.pop("applied_private")
            summary["planned_changes"] = summary.pop("changed")
        print(json.dumps(dict(operation=args.action,anchor=anchor,**summary),
                         ensure_ascii=False,sort_keys=True))
        return 0
    except FileExistsError:
        print('{"status":"BLOCKED","reason":"DESTINATION_EXISTS"}',file=sys.stderr)
        return 5
    except (ValueError,KeyError,TypeError,IndexError,OSError,ImportError):
        print('{"status":"BLOCKED","reason":"EVIDENCE_OR_ARCHIVE"}',file=sys.stderr)
        return 5


if __name__=="__main__":
    raise SystemExit(main())
