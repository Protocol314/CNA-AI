"""Audit the proposed R9 batch, apply it once, or verify an existing revision."""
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
    commands = parser.add_subparsers(dest="operation",required=True)
    for name in ("test","audit","apply","verify"):
        cmd = commands.add_parser(name,allow_abbrev=False)
        if name in ("apply","verify"):
            cmd.add_argument("--anchor",required=True)
    args = parser.parse_args()
    if args.operation=="test":
        suite = unittest.defaultTestLoader.discover(str(BASE/"tests"))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.testsRun and result.wasSuccessful() else 1
    if args.operation in ("apply","verify") and not re.fullmatch("[0-9a-f]{64}",args.anchor):
        return 2
    try:
        import review9
        import vault9
        doc = review9.build()
        summary = review9.summary(doc)
        if args.operation=="audit":
            _,anchor = vault9.encode(doc)
            for name in ("added_links","added_fields","applied_links","applied_fields"):
                summary["planned_"+name] = summary.pop(name)
        elif args.operation=="apply":
            anchor = vault9.publish(doc,args.anchor)
        else:
            anchor = vault9.verify(doc,args.anchor)
        print(json.dumps(dict(operation=args.operation,anchor=anchor,**summary),sort_keys=True))
        return 0
    except FileExistsError:
        print('{"status":"BLOCKED","reason":"DESTINATION_EXISTS"}',file=sys.stderr)
        return 5
    except (ValueError,KeyError,TypeError,IndexError,OSError,ImportError):
        print('{"status":"BLOCKED","reason":"EVIDENCE_OR_ARCHIVE"}',file=sys.stderr)
        return 5


if __name__=="__main__":
    raise SystemExit(main())
