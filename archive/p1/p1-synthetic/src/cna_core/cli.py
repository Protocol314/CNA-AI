"""Local DEV-SLICE entry point. No caller-selected filesystem paths on the CLI."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "src"))

from cna_core.archive import demo
from cna_core.engine import Engine
from cna_core.replay import IntegrityError, verify
from cna_data.contracts import PROFILE, load_dataset


def main(argv=None, *, base=ROOT / "evidence"):
    parser = argparse.ArgumentParser(description="DEV-SLICE synthetic protocol probes")
    commands = parser.add_subparsers(dest="mode", required=True)
    commands.add_parser("test", help="run all synthetic unittests")
    commands.add_parser("audit", help="validate the pinned synthetic documents")
    create = commands.add_parser("demo", help="create a new write-once evidence directory")
    check = commands.add_parser("verify", help="verify an existing archive and replay its checkpoint")
    for item in (create, check):
        item.add_argument("run_id")
    check.add_argument("--anchor", required=True, help="trusted SHA-256 returned by demo")

    args = parser.parse_args(argv)
    if args.mode == "test":
        import unittest
        suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
        if not suite.countTestCases():
            return 2
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1

    code = 0
    try:
        if args.mode == "audit":
            dataset = load_dataset()
            index = dataset.index
            result = dict(status="PASS", data_hash=dataset.data_hash,
                          cells=len(index.neighbors), aliases=len(index.aliases),
                          active=len(index.active))
        elif args.mode == "demo":
            anchor = demo(base, args.run_id)
            result = dict(status="CREATED", run_id=args.run_id, anchor=anchor)
        else:
            result = verify(base, args.run_id, args.anchor)
            restored = Engine.replay_checkpoint(base, args.run_id, args.anchor)
            result.update(run_id=args.run_id, anchor=args.anchor,
                          engine_resume_hash=restored["state_hash"])
    except IntegrityError as error:
        code, result = 5, dict(status="FAIL", seq=error.seq, reason=error.reason)
    except FileExistsError:
        code, result = 2, dict(status="FAIL", reason="RUN_EXISTS")
    except (ValueError, OSError):
        code, result = 2, dict(status="FAIL", reason="INPUT_OR_STORAGE")
    print(json.dumps(dict(result, profile=PROFILE), sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
