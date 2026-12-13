"""P1-R1 trusted local CLI. No game runner, upload or external paths."""
import argparse
import json
from pathlib import Path
import sys
import unittest

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE/"src"))


def execute(args):
    if args.command == "test":
        suite = unittest.defaultTestLoader.discover(str(BASE/"tests"))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() and result.testsRun and not result.skipped else 1

    import review_archive as archive
    from staging import build, summary, compare_package, as_of
    from timeline import Moment

    package = build()
    response = summary(package)
    if args.command == "at":
        t = Moment(args.gt, args.os, args.seq)
        s = as_of(package, t, opening=args.opening)
        if s is None:
            print("NO_OBSERVATION", file=sys.stderr)
            return 3
        response = {"profile": package["profile"], "gt": t.gt, "os": t.os, "sequence": t.seq,
                    "strict": "BLOCKED", "relations": "INFERRED_CANDIDATES",
                    "attachment_coverage": "GT1_OS1_INITIAL_ONLY" if args.opening else "NOT_TRANSCRIBED",
                    "version": s.version, "active_rows": sorted(s.active), "labels": dict(s.labels),
                    "membership": dict(s.member), "assignment": dict(s.assign),
                    "attachment": dict(s.attach), "history_hash": s.tip, "state_hash": s.state_hash}
    elif args.command in ("seal", "verify"):
        if args.command == "seal":
            frames, anchor = archive.encode(package)
            compare_package(archive.verify_frames(frames, anchor), package)
            archive.commit(archive.directory(args.name), frames)
        else:
            anchor = args.anchor
        compare_package(archive.load(args.name, anchor), package)
        response.update(archive=args.name, anchor=anchor)
    else:
        frames, anchor = archive.encode(package)
        compare_package(archive.verify_frames(frames, anchor), package)
    print(json.dumps(response, sort_keys=True))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("test")
    commands.add_parser("audit")
    query = commands.add_parser("at")
    query.add_argument("gt", type=int)
    query.add_argument("os", type=int)
    query.add_argument("--seq", type=int, default=999999)
    query.add_argument("--opening", action="store_true", help="isolated GT1/OS1 relationship sample")
    commands.add_parser("seal").add_argument("name")
    verify = commands.add_parser("verify")
    verify.add_argument("name")
    verify.add_argument("--anchor", required=True)
    args = parser.parse_args()
    try:
        return execute(args)
    except FileExistsError:
        print("ARCHIVE_EXISTS", file=sys.stderr)
        return 5
    except (OSError, ValueError, TypeError, KeyError) as exc:
        # Avoid echoing filesystem paths or the contents of a private source.
        code = {"IntegrityError": 5, "Unresolved": 3}.get(type(exc).__name__, 2)
        if isinstance(exc, OSError):
            code = 5
        print({2: "INVALID_INPUT", 3: "UNRESOLVED", 5: "INTEGRITY_ERROR"}[code], file=sys.stderr)
        return code


if __name__ == "__main__":
    sys.exit(main())
