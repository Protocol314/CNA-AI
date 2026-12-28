"""BF. Run one historical test suite in an otherwise fresh interpreter.

Only hardcoded test entry points are permitted. No seal, demo, sweep or
archive writer is called. The parent must enforce the total time limit.
"""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def suites():
    p2 = ["p2-"+k for k in [*"abcdefghijklmnopqrstuvwxyz","aa","ab","ac"]]
    p1 = ["p1-source"]+["p1-r"+str(n) for n in range(2,14)]
    return p2+p1+["p1-synthetic","p1-applicability"]


def methods(key):
    check(key in suites(),"BF_SUITE")
    if key in ("p1-synthetic","p1-applicability"):
        return None
    prefix,name = key.split("-")
    evidence, = (ROOT/"harness"/prefix).glob(name+"-*/tests.jsonl")
    prior = list(map(json.loads,evidence.read_bytes().splitlines()))
    ids = [r.get("test_id",r.get("id")) for r in prior]
    check(ids and len(ids) == len(set(ids)) and all(type(k) is str and k for k in ids),"BF_IDS")
    return sorted(ids)


def report(log, expected):
    ids = sorted(re.findall(r"^\w+ \(([\w.]+)\) \.\.\. ok$",log,re.M))
    count = re.findall(r"^Ran (\d+) tests? in ",log,re.M)
    check(log.rstrip().endswith("\nOK") and len(ids) == len(set(ids)) > 0
          and count == [str(len(ids))] and (expected is None or ids == sorted(expected)),
          "BF_INCOMPLETE")
    return ids


def validate(row):
    check(type(row) is dict and row.keys() == {"suite","methods","entry"},"BF_RECEIPT")
    suite = row["suite"]
    expected = methods(suite)
    names = row["methods"]
    check(type(names) is list and all(type(x) is str and x for x in names) and
          names == sorted(set(names)), "BF_MEASURE")
    if expected is None:
        check(len(names) == {"p1-synthetic":45,"p1-applicability":14}[suite],"BF_CORE_COUNT")
    else:
        check(names == expected,"BF_CHANGED_TESTS")
    check(row["entry"] == sha256(entry(suite)[0].read_bytes()).hexdigest(),"BF_CHANGED_CLI")


def entry(key):
    check(key in suites(),"BF_KEY")
    if key == "p1-applicability":
        return ROOT/"harness/p1/applicability-2026-12-14/verify.py",[]
    if key == "p1-synthetic":
        return ROOT/"archive"/key[:2]/key/"src/cna_core/cli.py",["test"]
    return ROOT/"archive"/key[:2]/key/"cli.py",["test"]


def one(key):
    expected = methods(key)
    script,args = entry(key)
    if key != "p1-synthetic":
        # The original drivers derive the old sibling layout from __file__.
        view = ROOT/"archive/.local/history"
        relative = script.relative_to(ROOT if key == "p1-applicability"
                                      else ROOT/"archive"/key[:2])
        target = view/relative
        check(target.is_file() and target.resolve()==target and target.read_bytes()==script.read_bytes(),
              "Run python -I -B -X utf8 tools/prepare_history.py first")
        script = target
    output = io.StringIO()
    sys.argv[:] = [str(script),*args]
    try:
        with redirect_stderr(output),redirect_stdout(output):
            try:
                runpy.run_path(str(script),run_name="__main__")
            except SystemExit as error:
                check(error.code in (0,None),"BF_FAILED_"+key)
        result = dict(suite=key,methods=report(output.getvalue(),expected),
                      entry=sha256(script.read_bytes()).hexdigest())
        validate(result)
    except Exception:
        # Test output may include private source values. Do not emit the log.
        raise ValueError("BF_REGRESSION_FAILED_"+key) from None
    print(json.dumps(result,sort_keys=True))


if __name__ == "__main__":
    check(len(sys.argv) == 2 and Path.cwd() == ROOT,"BF_USAGE")
    if sys.argv[1] == "--list":
        print("\n".join(suites()))
    else:
        one(sys.argv[1])
