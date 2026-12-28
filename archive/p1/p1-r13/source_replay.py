"""Independent, read-only audit of the anchored R1 reference fixture."""
import csv
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import stat


ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "reference_pack/.local/p1-r1"
ARCHIVE = PRIVATE / "review-001"
ANCHOR = "d3d9bee40aaac68e27382145f4a54548966e0293a8e760a24d7f3f1ef52dd822"


def _require(condition):
    if not condition:
        raise ValueError("R1 consistency failure")


def _digest(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"), allow_nan=False)
    return sha256(encoded.encode()).hexdigest()


def _safe(path):
    _require(path.is_relative_to(ROOT) and ".." not in path.parts)
    while path != ROOT:
        _require(not path.is_symlink() and not path.is_junction())
        path = path.parent


def _read(path, digest, limit=65536):
    _safe(path)
    info = path.lstat()
    _require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit)
    with path.open("rb") as stream:
        _require(os.path.samestat(info, os.fstat(stream.fileno())))
        data = stream.read(limit + 1)
    _require(len(data) == info.st_size and sha256(data).hexdigest() == digest)
    return data


def _load():
    _safe(ARCHIVE)
    files = {"observations.jsonl", "events.jsonl", "review.json"}
    _require({p.name for p in ARCHIVE.iterdir()} == files | {"manifest.json"})
    manifest = json.loads(_read(ARCHIVE / "manifest.json", ANCHOR))
    _require(manifest["schema"] == "private.review/1.0.0" and manifest["sha256"].keys() == files)
    for name, expected in manifest["build"].items():
        _read(ROOT / "p1-source" / name, expected)
    frames = {key: _read(ARCHIVE / key, expected) for key, expected in manifest["sha256"].items()}
    meta = json.loads(frames["review.json"])
    readers = {}
    for name, pair in meta["readers"].items():
        _require(pair.keys() == {"A", "B"})
        readers[name] = {who: json.loads(_read(PRIVATE / who / name, digest))
                         for who, digest in pair.items()}
    observations = [json.loads(row) for row in frames["observations.jsonl"].splitlines()]
    events = [json.loads(row) for row in frames["events.jsonl"].splitlines()]
    return meta, observations, events, readers


def _audit_sources(meta, observations, readers):
    p0 = ROOT / "harness/p0"
    ap = ROOT / "harness/p1/applicability-2026-12-14"
    lock = json.loads(_read(p0 / "final-2026-12-14/source-lock.json", meta["source_lock"]))
    _read(p0 / "decisions-2026-12-14/errata-routing.csv", meta["errata_routes"], 1048576)
    holds = json.loads(_read(ap / "holds.json", meta["holds_sha256"]))
    _require({row["id"]: row["status"] for row in holds} == meta["holds"])
    _require(set(meta["holds"].values()) == {"UNRESOLVED"})

    def records(path, key):
        return csv.DictReader(io.StringIO(_read(path, meta[key]).decode("utf-8-sig")))

    pages = {(row["source_id"], int(row["pdf_page"])): row["gray72_sha256"]
             for row in records(p0 / "2026-12-14/page-index.csv", "page_index")}
    rights = {row["source_id"]: row for row in records(ap / "rights.csv", "rights")}
    sources = {row["source_id"]: row for row in lock["sources"]}
    _require(len(observations) == 22 and len(meta["sources"]) == 5)
    _require({row["source_id"] for row in observations} == meta["sources"].keys())
    for source, pin in meta["sources"].items():
        right = rights[source]
        _require(right["sha256"] == pin == sources[source]["sha256"])
        _require(all(right["private_" + k] == "YES" for k in ("review", "conversion", "transcription")))
        _require(right["publication"] == right["redistribution"] == "EXCLUDED")

    values = {}
    _require(readers.keys() == meta["readers"].keys())
    for filename, pair in readers.items():
        expected = {}
        for row in observations:
            if row["reader_files"] != filename:
                continue
            key, sid, page = row["id"], row["source_id"], row["pdf_page"]
            _require(key not in values and "?" not in row["value"])
            _require(row["reviewers"] == ["A", "B"] and row["review"] == "AGREED")
            _require(row["strict"] == "UNRESOLVED" and row["method"] == "VISUAL")
            _require(type(page) is int and 1 <= page <= sources[sid]["pdf_pages"])
            _require(row["sha256"] == meta["sources"][sid])
            _require(row["page_gray72_sha256"] == pages[sid, page])
            values[key] = row["value"]
            expected[key] = {k: row[k] for k in ("id", "source_id", "pdf_page", "sha256", "value")}
        for who in ("A", "B"):
            batch = pair[who]
            _require(batch["reader"] == who and len(batch["rows"]) == len(expected))
            _require(_digest({r["id"]: r for r in batch["rows"]}) == _digest(expected))
    _require(len(values) == 22)
    return values


def _fold(scope, events):
    """Reconstruct only the reference operations used by these two streams."""
    active, labels = set(), {}
    links = {name: {} for name in ("member", "assign", "attach")}
    history = _digest(["ref.history/1", scope])
    prefixes, ids = [], set()
    previous = ()
    for event in events:
        uid, kind, unit, parent, ref = (event[k] for k in ("id", "kind", "unit", "target", "ref"))
        _require(type(parent) is str and uid not in ids)
        for token in (uid, unit, ref) + ((parent,) if parent else ()):
            _require(type(token) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,79}", token))
        ids.add(uid)
        at = event["at"]
        moment = at["gt"], at["os"], at["seq"]
        for number, minimum, maximum in zip(moment, (1, 1, 0), (111, 3, 999999)):
            _require(type(number) is int and minimum <= number <= maximum)
        _require(previous < moment)
        previous = moment
        if kind == "arrive":
            _require(unit not in labels and not parent)
            labels[unit] = unit
            active.add(unit)
        elif kind == "withdraw":
            _require(unit in active and not parent)
            _require(all(unit not in edge and unit not in edge.values() for edge in links.values()))
            active.remove(unit)
        elif kind == "rename":
            _require(unit in active and parent and parent != labels[unit])
            labels[unit] = parent
        else:
            _require(kind in links and unit in active and parent in active and unit not in links[kind])
            links[kind][unit] = parent
            # Reachability includes all three relation types.
            reachable = {parent}
            for _ in range(len(active)):
                reachable |= {dst for edge in links.values() for src, dst in edge.items() if src in reachable}
            _require(unit not in reachable)
        state = _digest([sorted(active), labels, links])
        history = _digest([history, [uid, moment, kind, unit, parent, ref]])
        prefixes.append([state, history])
    _require(prefixes)
    return state, history, _digest(prefixes)


def _projections(meta, values, events):
    notes, opening = meta["projection"], meta["initial_only"]
    _require(len(events) == 7 and len(opening["events"]) == 5)
    _require(notes.keys() == {row["id"] for row in events})
    _require(opening["coverage"] == "GT1_OS1_INITIAL_ONLY" and opening["hold"] == "H02")
    _require(opening["status"] == "REFERENCE_CANDIDATE")
    # The fixed observation IDs name fields, not resolved entities.
    legend, indent, start = "DATELEGEND", "INDENT", "START"
    change, first, second = "TRANSITION", "CW1", "CW2"
    deploy, base, note = "DEPLOY", "RELBASE", "RELNOTE"
    _require(opening["inputs"] == sorted((deploy, base, note)))
    _require(_digest([values[legend], values[indent], values[base][-1], values[note][-2:]]) ==
             "b8997b62b99b58add2098c3e048dd66260eb58de047a0290f43c77d4c75820bb")

    def date(raw):
        stage, turn = raw.split("/")
        return int(turn), int(stage)

    begin = date(values[start][0])
    transition = tuple(map(int, values[change][:2]))
    end = date(values[change][2])
    arrival = date(values[first][1])
    _require(begin < transition < end and date(values[second][1]) == arrival)
    _require(values[first][0] != values[second][0])
    for index, row in enumerate(events, 1):
        projection = notes[row["id"]]
        ref, kind = row["ref"], row["kind"]
        inferred = kind in ("member", "assign")
        _require(projection["inputs"] == [ref, legend] + ([first, second] if inferred else []))
        _require(projection["status"] == ("INFERRED_CANDIDATE" if inferred else "SCHEDULE_CANDIDATE"))
        _require(projection["hold"] == ("H03" if ref in (start, change) else "H02"))
        when = {start: begin, change: end if kind == "withdraw" else transition,
                first: arrival, second: arrival, indent: arrival}[ref]
        _require(row["at"] == dict(gt=when[0], os=when[1], seq=index))
    arrivals = {row["ref"]: row["unit"] for row in events if row["kind"] == "arrive"}
    _require(arrivals.keys() == {start, first, second})
    for row in events:
        if row["kind"] in ("member", "assign"):
            _require(row["ref"] == indent and row["target"] == arrivals[first])
            _require(row["unit"] == arrivals[second])
        elif row["kind"] != "arrive":
            _require(row["ref"] == change and row["unit"] == arrivals[start])

    child, owner, destination, code, _ = values[base]
    other, host, arrival_code, _, _ = values[note]
    deployed, gt, stage = values[deploy]
    _require((int(gt), int(stage)) == (1, 1) and child == other and owner != host)
    _require(code == arrival_code == deployed)
    _require(_digest([child, owner, destination, host]) ==
             "44fe6527ad8156a776cb00668aaa21b8a467a890c53826c5f863434142fd9484")
    rows = opening["events"]
    for index, row in enumerate(rows, 1):
        _require(row["at"] == dict(gt=int(gt), os=int(stage), seq=index))
        _require(row["ref"] in (base, note))
    _require([row["kind"] for row in rows[:3]] == ["arrive"] * 3)
    home, guest, subject = rows[:3]
    _require(home["ref"] == subject["ref"] == base and guest["ref"] == note)
    for row, parent, kind, evidence in zip(rows[3:], (home, guest), ("assign", "attach"), (note, base)):
        _require(row["kind"] == kind and row["unit"] == subject["unit"])
        _require(row["target"] == parent["unit"] and row["ref"] == evidence)


def verify():
    """Check the archived staging evidence and return aggregate commitments only."""
    try:
        meta, observations, events, readers = _load()
        _require(meta["profile"] == "PRIVATE-STAGING" and meta["game_ready"] is False)
        _require(meta["strict"] == "BLOCKED" and all(c["applied"] is False for c in meta["candidates"]))
        values = _audit_sources(meta, observations, readers)
        _projections(meta, values, events)
        opening = meta["initial_only"]
        excluded = {"scope", "history_hash", "state_hash", "initial_only"}
        facts = {key: value for key, value in meta.items() if key not in excluded}
        scope = _digest(dict(facts, observations=observations))
        _require(meta["scope"] == scope and opening["scope"] == _digest([scope, "opening-observation/1"]))
        summary = dict(observations=len(observations), schedule_events=len(events),
                       opening_events=len(opening["events"]))
        for prefix, part, stream in (("", meta, events), ("opening_", opening, opening["events"])):
            state, history, prefixes = _fold(part["scope"], stream)
            _require(state == part["state_hash"] and history == part["history_hash"])
            summary[prefix + "state_hash"] = state
            summary[prefix + "history_hash"] = history
            summary[prefix + "prefix_hash"] = prefixes
        return summary
    except (OSError, TypeError, KeyError, IndexError, AttributeError, ValueError, csv.Error):
        raise ValueError("R1 audit failed") from None
