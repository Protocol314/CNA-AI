"""Run only the 14 published test files from P2-A..AC in fresh interpreters."""
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
RUN = """
import sys
import unittest
# P2-N originally located P1-R10 as its sibling.
sys.path.insert(0, 'archive/p1/p1-r10')
suite = unittest.defaultTestLoader.discover(sys.argv[1], pattern=sys.argv[2])
result = unittest.TextTestRunner(verbosity=0).run(suite)
if not result.wasSuccessful() or result.skipped or result.expectedFailures:
    raise SystemExit(1)
print(result.testsRun)
"""


def main():
    files = subprocess.check_output(
        ["git", "ls-files", "--", "archive/p2/p2-*/tests/test_*.py"],
        cwd=ROOT, text=True).splitlines()
    if len(files) != 14:
        raise ValueError("P2 public test inventory changed")
    total = 0
    for name in files:
        if not re.fullmatch(r"archive/p2/p2-[a-z]{1,2}/tests/test_\w+\.py", name):
            raise ValueError("Unexpected P2 path")
        path = Path(name)
        count = subprocess.check_output(
            [sys.executable, "-I", "-B", "-X", "utf8", "-c", RUN,
             str(path.parent), path.name], cwd=ROOT, timeout=90)
        total += int(count)
    if total != 170:
        raise ValueError("P2 public test count changed")
    print(f"PASS P2-A..AC | {len(files)} files | {total} tests")


if __name__ == "__main__":
    main()
