"""Read-only audit by default. Output is confined to aggregates."""
import argparse
import json
from pathlib import Path
import re
import sys
import unittest

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("test", "audit", "seal", "verify"):
        cmd = commands.add_parser(name, allow_abbrev=False)
        if name == "verify":
            cmd.add_argument("--anchor", required=True)
    args = parser.parse_args()
    if args.action == "test":
        suite = unittest.defaultTestLoader.discover(str(BASE/"tests"))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.testsRun and result.wasSuccessful() else 1
    if args.action == "verify" and not re.fullmatch("[0-9a-f]{64}", args.anchor):
        return 2
    try:
        import vault6
        import package6
        fresh = package6.build()
        if args.action == "verify":
            anchor = vault6.verify(fresh, args.anchor)
        elif args.action == "seal":
            anchor = vault6.seal(fresh)
        else:
            _, anchor = vault6.encode(fresh)
        print(json.dumps({"operation": args.action, "anchor": anchor, **package6.summarize(fresh)},
                         ensure_ascii=False, sort_keys=True))
        return 0
    except (ValueError, KeyError, OSError, IndexError, TypeError, ImportError):
        print('{"status":"BLOCKED","reason":"EVIDENCE_OR_ARCHIVE"}', file=sys.stderr)
        return 5


if __name__ == "__main__":
    raise SystemExit(main())
