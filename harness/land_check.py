"""Run the public land suite and check cumulative evidence without the reference pack."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "harness/land-results"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def code(i):
    check(type(i) is int and 0 <= i < 26*26-3, "land stage index")
    high,low = divmod(i+3,26)
    return chr(ord("A")+high)+chr(ord("A")+low)


class Result(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed = []

    def addSuccess(self, test):
        self.passed.append(test.id())
        super().addSuccess(test)


def run():
    tests = unittest.defaultTestLoader.discover(str(ROOT / "tests_land"), top_level_dir=str(ROOT))
    result = unittest.TextTestRunner(verbosity=0, resultclass=Result).run(tests)
    check(result.wasSuccessful() and result.testsRun == len(set(result.passed)) > 0
          and not result.skipped and not result.expectedFailures, "incomplete run")
    return sorted(result.passed)


def verify():
    _check_registry(run())


def apply_layout(files):
    """Apply only the documented relocation after EK, before later stage overlays."""
    path = ROOT / "harness/layout-v1.json"
    check(path.resolve(strict=True) == path, "layout path")
    receipt = json.loads(path.read_bytes())
    check(receipt["after"] == sha(EVIDENCE/"EK.json"), "layout origin")
    changes = receipt["files"]
    check(set(changes) == {
        "README.md", "land/VERIFICATION.md", "land/accounts.py", "land/battle_link.py",
        "land/encounter.py", "land/terrain.py", "harness/land_assault_balance.py",
        "harness/land_check.py", "harness/land_registry.py", "harness/land_regression.py",
        "harness/land_terrain.py", "tests_land/test_registry.py",
    }, "layout scope")
    for name, row in changes.items():
        check(files[name] == row["before"] and row["before"] != row["after"],
              "layout predecessor " + name)
    files.update({name: row["after"] for name, row in changes.items()})


def _check_registry(tests):
    """Compare this run's passing IDs, all stage reports and the checked-out files."""
    last, files, seen = None, {}, set()
    for i, path in enumerate(sorted(EVIDENCE.glob("*.json"))):
        step = code(i)
        report = json.loads(path.read_bytes())
        check(path.stem == step and report["stage"] == "P2-" + step, "stage gap")
        check(report["previous"] == last, "evidence chain " + step)
        last = sha(path)
        check(report["strict"] == "BLOCKED" and report["scope"] == "DEV-LAND", "profile")
        if step == "BG":
            from harness.land_gate import sealed
            sealed(report["local"])
        ids = report["added_tests"]
        check(ids and not seen.intersection(ids) and len(ids) == len(set(ids)), "test registry")
        seen.update(ids)
        check(len(seen) == report["passing"], "count " + step)
        files.update(report["files"])
        if step == "EK":
            apply_layout(files)
    check(seen == set(tests), "public tests changed")
    for key, expected in files.items():
        path = (ROOT / key).resolve(strict=True)
        check(path.is_relative_to(ROOT) and sha(path) == expected, "content " + key)
    for folder in ("land", "tests_land"):
        for file in (ROOT / folder).rglob("*.py"):
            check(file.relative_to(ROOT).as_posix() in files, "unregistered file " + file.name)
    print(f"PASS P2-{step} | {len(tests)} tests | {len(files)} files | {last}")


if __name__ == "__main__":
    verify()
