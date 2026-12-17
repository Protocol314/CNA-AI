"""Read-only audit and verification, or one private review seal."""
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
    for name in ("test","audit","seal","verify"):
        cmd = commands.add_parser(name,allow_abbrev=False)
        if name in ("seal","verify"):
            cmd.add_argument("--anchor",required=True)
    args = parser.parse_args()
    if args.operation=="test":
        suite = unittest.defaultTestLoader.discover(str(BASE/"tests"))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.testsRun and result.wasSuccessful() else 1
    if args.operation in ("seal","verify") and not re.fullmatch("[0-9a-f]{64}",args.anchor):
        return 2
    try:
        import review8
        import vault8
        doc = review8.build()
        if args.operation=="audit":
            _,anchor = vault8.encode(doc)
        else:
            anchor = getattr(vault8,args.operation)(doc,args.anchor)
        print(json.dumps(dict(operation=args.operation,anchor=anchor,**review8.summary(doc)),
                         sort_keys=True))
        return 0
    except FileExistsError:
        print('{"status":"BLOCKED","reason":"DESTINATION_EXISTS"}',file=sys.stderr)
        return 5
    except (ValueError,KeyError,TypeError,IndexError,OSError,ImportError):
        print('{"status":"BLOCKED","reason":"EVIDENCE_OR_ARCHIVE"}',file=sys.stderr)
        return 5


if __name__=="__main__":
    raise SystemExit(main())
