"""BF. Join archived land locators to partial development evidence.

The returned rows are private. A group test proves neither each locator in
that group nor the whole numbered rule. This reader never runs old engines,
changes their receipts, or promotes a locator to a verified rule.
"""
import ast
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from harness import land_catalog
from land.kernel import digest, require


STAGES = (*"ABCDEFGHIJKLMNOPQRSTUVWXYZ", "AA", "AB", "AC")
_REPORTS = "6dc476f968a466463bfef6c878ca81bb884e65f3f87e952215b8dcf1965f4a05"
_FIRST_U = "9556a779bd137a27ebe28ca89fea4dd2267e9cd002f4d5f1c85249ce8254faae"
_ADDED = {"escape": "test_impossible_history_is_rejected",
          "calendar": "test_escape_snapshot_isolation"}
_SPELLING = {
    "authority": ("test_single_xriter", "test_single_writer"),
    "arrival": ("test_loss_removes_mover_xithout_resurrection",
                "test_loss_removes_mover_without_resurrection"),
}


def _legacy(row):
    """A-AC used literal UTF-8. The newer journal uses ASCII escapes."""
    raw = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                     allow_nan=False).encode("utf-8")
    return sha256(raw).hexdigest()


def _read(path, expected=None):
    require(path.is_relative_to(ROOT) and path.is_file() and path.resolve() == path,
            "BF_PATH")
    raw = path.read_bytes()
    require(expected is None or sha256(raw).hexdigest() == expected, "BF_PIN")
    return raw


def _index(rows, key="id"):
    out = {row[key]: row for row in rows}
    require(len(out) == len(rows) and out, "BF_DUPLICATE_OR_EMPTY")
    return out


def difference(step, group, before, after):
    """Permit only the documented O revision or the two X spellings."""
    for names in (before, after):
        require(type(names) is list and names and len(set(names)) == len(names), "BF_METHODS")
    if before == after:
        return []
    if step == "O" and group in _ADDED and after == [_ADDED[group], *before]:
        return [["REVIEW_ADDED", None, after[0]]]
    if step == "X" and group in _SPELLING:
        old, new = _SPELLING[group]
        if old in before and [new if name == old else name for name in before] == after:
            return [["SPELLING", old, new]]
    raise ValueError("BF_METHOD_DIFFERENCE")


def _reports():
    """Pin the ordered set of public checksum lists, then read only the join inputs."""
    paths, pins = {}, []
    for step in STAGES:
        folder, = (ROOT / "harness/p2").glob(step.lower()+"-*")
        data = _read(folder / "checksums.sha256")
        pins.append([step, sha256(data).hexdigest()])
        paths[step] = folder, {name: pin for pin, name in
                               (line.split() for line in data.decode().splitlines())}
    require(_legacy(pins) == _REPORTS, "BF_REPORT_SERIES")
    return paths


def _public(step, folder, pins):
    def read(name):
        return _read(folder / name, pins[name])

    report = json.loads(read("result.json"))
    require(report["stage"] == "P2-"+step and report["strict"] == "BLOCKED"
            and report["status"] == "PARTIAL", "BF_RELEASE")
    covers = list(csv.DictReader(read("coverage.csv").decode("utf-8-sig").splitlines()))
    tests = [json.loads(line) for line in read("tests.jsonl").splitlines()]
    rules_key = {"A":"graph_hash", "B":"parameter_hash"}.get(step, "ruleset_hash")
    require(len(tests) == report["tests"] and all(
        t["fixture_hash"] == report["fixture_hash"] and
        t["ruleset_hash"] == report[rules_key] for t in tests), "BF_TEST_RECEIPTS")
    return report, covers, tests


def _methods(tests, base, build=None):
    """Read public method declarations without importing their test suites."""
    found, cases = {}, {}
    for t in tests:
        mod, cls, name = t["test_id"].split(".")
        require(name not in found and t["status"] == t["observed"] == t["expected"] == "PASS"
                and all(t[k] for k in ("source_case","fixture_hash","ruleset_hash","command",
                                       "requirement_ids","commit","reviewer","evidence_path")),
                "BF_TEST_RECEIPT")
        if mod not in cases:
            path = "tests/"+mod+".py"
            tree = ast.parse(_read(base / path, build[path] if build is not None else None))
            cases[mod] = {(c.name, f.name) for c in tree.body if isinstance(c, ast.ClassDef)
                          for f in c.body if isinstance(f, ast.FunctionDef)}
        require((cls, name) in cases[mod], "BF_TEST_SOURCE")
        found[name] = t
    return found


def _archive(folder, anchor):
    meta = json.loads(_read(folder / "manifest.json", anchor))

    def read(name):
        return _read(folder / name, meta["sha256"][name])

    doc = json.loads(read("review.json"))
    require(doc["parent"] == meta["parent"] and doc["strict"] == "BLOCKED", "BF_CUSTODY")

    def load(table):
        files = sorted(k for k in meta["sha256"] if k.startswith(table+"-") and k.endswith(".jsonl"))
        rows = [json.loads(line) for name in files for line in read(name).splitlines()]
        require(len(rows) == meta["rows"][table], "BF_ROWS")
        return rows
    base = folder.parent.name+"/"
    build = {name.removeprefix(base):pin for name,pin in meta["build"].items()
             if name.startswith(base)}
    require(not build.keys() & doc["additional_build"].keys(), "BF_BUILD_OVERLAP")
    return doc, load, build | doc["additional_build"]


def _graph(nodes, rules):
    linked = defaultdict(list)
    for node in _index(nodes).values():
        refs = list(dict.fromkeys(["LAND-5.2", *("LAND-"+k for k in node["refs"])]))
        require(node["rule_ids"] == refs and set(refs) <= rules.keys()
                and node["strict"] == "BLOCKED" and node["effects"] == "UNIMPLEMENTED",
                "BF_NODE")
        for ref in refs:
            linked[ref].append(node["id"])
    require(all(linked[k] == row["nodes"] for k,row in rules.items()), "BF_NODE_LINK")
    return linked


def _registry(load, report, covers, tests):
    rules = _index(load("rules"), "rule_id")
    nodes = load("nodes")
    graph = _graph(nodes, rules)
    require(len(rules) == report["indexed"] == 982 and len(nodes) == report["nodes"] == 45
            and sum(map(bool,graph.values())) == report["linked_rules"] == 76, "BF_A_TOTALS")
    source = land_catalog.index("sources",13)["land-rules"]
    inventory = land_catalog.index("inventory",13)
    register = land_catalog.index("register",13)
    strings = {}
    for table in ("links","charts"):
        strings[table] = defaultdict(list)
        for key,item in _index(load(table)).items():
            target = "LAND-"+item["index_case"]
            require(target in rules and item["strict"] == "UNRESOLVED", "BF_LOCATOR")
            if table == "links":
                require(register[key]["status"] == item["status"] and
                        register[key]["applied"] is item["applied_private"] and
                        item["project_effect"] is False, "BF_ERRATA")
            strings[table][target].append([key,item["match"]])
    result = {}
    for k,x in rules.items():
        inv = inventory[x["inventory"]]
        require(k == "LAND-"+x["case"] and x["case"] == x["case_id"]
                and x["section"] == int(x["case"].split(".")[0]) and 1 <= x["section"] <= 32
                and x["source_id"] == "land-rules" and inv["strict"] == "BLOCKED"
                and x["source_hash"] == x["sha256"] == source["sha256"] == inv["sources"]["land-rules"]
                and x["page_hash"] == source["pages"][f"land-rules:{x['page']}"]
                and x["status"] == "COLLECTED" and x["review_status"] == "NUMBER_PAGE_ONLY"
                and x["strict"] == "UNRESOLVED", "BF_A_SOURCE")
        chart, linked = strings["charts"][k], strings["links"][k]
        require(x["table_id"] == x["table_ref"] == [item[0] for item in chart]
                and x["links"] == [item[0] for item in linked], "BF_A_REFS")
        ids = [tests[t.split(".")[-1]]["test_id"] for t in x["test_ids"]]
        require([t.split(".",1)[1] for t in ids] == x["test_ids"], "BF_INDEX_TEST")
        result[k] = dict(id=k, section=x["section"], inventory=x["inventory"], origin=x["origin"],
                         source_row=_legacy(x), page_hash=x["page_hash"], strict=x["strict"],
                         nodes=graph[k], index_tests=ids, links=linked, tables=chart,
                         issues=x["issues"], groups=[])
    public = _index(covers, "inventory")
    require(set(public) == {row["inventory"] for row in result.values()}, "BF_INVENTORY")
    for inv,tally in public.items():
        part = [x for x in result.values() if x["inventory"] == inv]
        require(len(part) == int(tally["indexed"]) and int(tally["verified_effects"]) == 0
                and sum(bool(x["nodes"]) for x in part) == int(tally["linked"])
                and sum(len(x["links"]) for x in part) == int(tally["errata_refs"])
                and sum(len(x["tables"]) for x in part) == int(tally["chart_refs"]), "BF_A_CSV")
    return result


def _revisions(step, report, path, current):
    """O and U selected a second review. Never merge both into the population."""
    if step not in ("O", "U"):
        return {}
    first = report["previous_anchor"] if step == "O" else _FIRST_U
    doc, load, _ = _archive(path / "review-001", first)
    old, new = _index(load("coverage")), _index(current)
    require(doc["stage"] == report["stage"] and old.keys() == new.keys(), "BF_REVISION")
    changes = {}
    for key, prior in old.items():
        final = new[key]
        require(prior | {"test_ids":final["test_ids"]} == final, "BF_REVIEW_SCOPE")
        delta = difference(step, key, prior["test_ids"], final["test_ids"])
        if delta:
            changes[key] = delta
    require(set(changes) == (set(_ADDED) if step == "O" else set()), "BF_REVISION_DELTA")
    return changes


def _bindings(step, row, public, records):
    ids = row["rule_ids"]
    require(ids and len(ids) == len(set(ids)) == int(public["refs"]) and set(ids) <= records.keys()
            and row["source_rows"] == {k:records[k]["source_row"] for k in ids}, "BF_SOURCE_ROWS")
    require(row["id"] == public["group"] and row["status"] == public.get("scope", public.get("status"))
            == "DEV_PARTIAL" and row["strict"] == public["strict"] == "BLOCKED"
            and row["module"] == public["module"]+(".py" if step == "B" else ""), "BF_PUBLIC")
    # The original B CSV has counts only. Use its authenticated private group lists.
    if step == "B":
        names = row["test_ids"]
    else:
        require(public["cases"].split() == ids, "BF_PUBLIC_CASES")
        names = public["tests"].split()
    # O's addition belongs only to the review-001 -> review-002 comparison.
    require(step == "X" or row["test_ids"] == names, "BF_CURRENT_METHODS")
    return names, difference(step, row["id"], row["test_ids"], names)


def _join(step, base, build, current, covers, tests, revisions, records, totals):
    public, groups = _index(covers, "group"), _index(current)
    require(public.keys() == groups.keys(), "BF_GROUPS")
    test_groups = defaultdict(set)
    linked, modules = set(), set()
    pending, counts = [], Counter()
    for group, row in groups.items():
        module = row["module"]
        require(re.fullmatch(r"[a-z_][a-z0-9_]*\.py", module) and module in build, "BF_MODULE")
        if module not in modules:
            _read(base / module, build[module])
            modules.add(module)
        names, edits = _bindings(step, row, public[group], records)
        require(set(names) <= tests.keys(), "BF_METHOD_NOT_FOUND")
        for name in names:
            test_groups[name].add(group)
        test_ids = [tests[n]["test_id"] for n in names]
        fragment = dict(stage="P2-"+step, group=group, module=f"p2-{step.lower()}/{module}",
                        tests=test_ids, changes=revisions.get(group, [])+edits,
                        links=row["links"], status=row["status"], strict=row["strict"])
        linked.update(row["rule_ids"])
        pending.append((row["rule_ids"], fragment))
        counts.update(references=len(row["rule_ids"]), method_refs=len(names), spelling=len(edits))
    if step not in ("B","C"):
        for name,test in tests.items():
            declared = test["coverage_groups"]
            require(len(declared) == len(set(declared)) and set(declared) == test_groups[name],
                    "BF_PUBLIC_GROUPS")
    for keys, fragment in pending:
        for key in keys:
            records[key]["groups"].append(fragment)
    totals.update(counts, groups=len(groups), modules=len(modules), tests=len(tests),
                  group_tests=sum(map(bool, test_groups.values())),
                  review_added=sum(map(len, revisions.values())))
    return len(linked)


def run():
    reports = _reports()
    totals = Counter()
    previous = land_catalog._PINS[13]
    for step in STAGES:
        report, covers, public_tests = _public(step, *reports[step])
        base = ROOT / "archive/p2" / ("p2-"+step.lower())
        path = land_catalog.LOCAL / base.name
        review = report.get("review", "review-001")
        require(review == ("review-002" if step in ("O","U") else "review-001"), "BF_SNAPSHOT")
        doc, load, build = _archive(path / review, report["anchor"])
        require(report["parent"] == doc["parent"] == previous and doc["stage"] == report["stage"],
                "BF_PARENT")
        previous = report["anchor"]
        tests = _methods(public_tests, base, build)
        if step == "A":
            records = _registry(load, report, covers, tests)
            continue
        current = load("coverage")
        changes = _revisions(step, report, path, current)
        linked = _join(step, base, build, current, covers, tests, changes, records, totals)
        require(linked == report["rule_ids"] and len(current) == report["groups"], "BF_TOTALS")
    result = list(records.values())
    linked = {r["id"] for r in result if r["groups"]}
    structural = {r["id"] for r in result if r["nodes"]}
    focus = {r["id"] for r in result if 5 <= r["section"] <= 31}
    require(totals["groups"] == 305 and totals["references"] == 2431
            and totals["spelling"] == totals["review_added"] == 2, "BF_COUNTS")
    return dict(totals, indexed=len(result), linked=len(linked), unlinked=len(result)-len(linked),
                structural=len(structural), overlap=len(linked & structural),
                focus=len(focus), focus_missing=len(focus-linked),
                anchor=digest(result)), result


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
