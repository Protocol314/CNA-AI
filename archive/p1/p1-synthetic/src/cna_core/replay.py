"""Independent verification. Never calls the producer or its transition logic."""
import hashlib
from pathlib import Path

from cna_data.contracts import canonical, digest, load_dataset, parse, read_file
from .protocol import MAX_REQUESTS, command_copy, header, run_directory


class IntegrityError(ValueError):
    """seq=0 denotes the run header, directory or missing commit marker."""
    def __init__(self, seq, reason):
        self.seq = seq
        self.reason = reason
        super().__init__(f"{reason} at record {seq}")


def _require(ok, seq, reason):
    if not ok:
        raise IntegrityError(seq, reason)


def _decode(line, seq):
    try:
        value = parse(line)
        if type(value) is dict and canonical(value) + b"\n" == line:
            return value
    except ValueError:
        pass
    raise IntegrityError(seq, "ENCODING")


def _file(path, seq, limit=65536):
    try:
        return read_file(path, limit)
    except ValueError:
        raise IntegrityError(seq, "ARTIFACT") from None


def _balance(thirds):
    # Independent integer arithmetic, in thirds, including serialization.
    return str(thirds) + "/3" if thirds % 3 else str(thirds // 3)


class _Audit:
    def __init__(self, meta, index, checkpoint=None):
        self.meta = meta
        self.index = index
        self.tip = digest(meta)
        self.seen = []
        self.units = {cell: 3 if cell == "WEST.HUB" else 0 for cell in index.neighbors}
        if checkpoint is not None:
            # Called only after the complete, independently derived prefix matched.
            self.tip = checkpoint["tip"]
            self.seen = list(checkpoint["state"]["seen"])
            values = checkpoint["state"]["balances"]
            self.units = {k: int(v[:-2]) if v.endswith("/3") else 3 * int(v)
                          for k, v in values.items()}

    def snapshot(self):
        return {"balances": {k: _balance(v) for k, v in self.units.items()},
                "version": len(self.seen), "draws": len(self.seen), "seen": list(self.seen)}

    def step(self, row, seq, *, recorded):
        _require(row.get("previous_event_hash") == self.tip, seq, "LINK")
        try:
            actor = row["actor"]
            cmd = command_copy(actor, row["command"])
        except (KeyError, ValueError):
            raise IntegrityError(seq, "COMMAND") from None
        count = len(self.seen)
        source = self.index.active.get(actor)
        dest = self.index.aliases.get(cmd["to"], cmd["to"])
        checks = (
            ("RUN", cmd["run_id"] == self.meta["run_id"]),
            ("OWNER", source is not None and cmd["seat_id"] == actor),
            ("DUPLICATE", cmd["command_id"] not in self.seen),
            ("STALE", cmd["version"] == count),
            ("DECISION", cmd["decision_id"] == "d" + str(count)),
            ("FORBIDDEN", cmd["action"] == "TRANSFER"),
            ("UNKNOWN_CELL", dest in self.units),
            ("NOT_ADJACENT", dest in self.index.neighbors.get(source, ())),
            ("INSUFFICIENT", self.units.get(source, 0) > 0),
        )
        code = next((reason for reason, passes in checks if not passes), "ACCEPTED")
        before = digest(self.snapshot())
        event = None
        if code == "ACCEPTED":
            raw = "slice-bit/1:{}:{}".format(self.meta["seed"], count).encode("ascii")
            expected_bit = int(hashlib.sha256(raw).hexdigest()[0], 16) // 8
            if recorded:
                payload = row.get("event")
                _require(type(payload) is dict and payload.get("bit") == expected_bit
                         and payload.get("draw_index") == count, seq, "DRAW")
                bit = payload["bit"]
            else:
                bit = expected_bit
            event = {"source": source, "target": dest, "amount": "1/3",
                     "bit": bit, "draw_index": count}
            self.units[source] -= 1
            self.units[dest] += 1
            self.seen.append(cmd["command_id"])
        _require(sum(self.units.values()) == 3 and min(self.units.values()) >= 0, seq, "BALANCE")
        expected = {"seq": seq, "actor": actor, "command": cmd, "status": code,
                    "previous_event_hash": self.tip, "before": before,
                    "after": digest(self.snapshot()), "event": event}
        _require(canonical(row) == canonical(expected), seq, "TRANSITION")
        self.tip = digest(expected)


def audit_rows(meta, rows, cp):
    _require(type(cp) is dict, 0, "CHECKPOINT")
    report, _ = _audit(meta, iter(rows), len(rows), cp.get("seq"), lambda: cp)
    return report


def _audit(meta, records, count, split, load_checkpoint):
    """Recompute the entire prefix before allowing any checkpoint to seed state."""
    dataset = load_dataset()
    fresh = _Audit(meta, dataset.index)
    try:
        expected = header(meta["run_id"], meta["seed"], dataset.data_hash, digest(fresh.snapshot()))
    except (KeyError, TypeError, ValueError):
        raise IntegrityError(0, "HEADER") from None
    _require(canonical(meta) == canonical(expected), 0, "HEADER")
    _require(type(split) is int and 0 < split < count <= MAX_REQUESTS, 0, "SPLIT")
    resumed = None
    for seq in range(1, count + 1):
        record = next(records, None)
        _require(record is not None, seq, "MISSING")
        fresh.step(record, seq, recorded=False)
        if seq == split:
            cp = load_checkpoint()
            state = fresh.snapshot()
            expected_cp = {"seq": seq, "tip": fresh.tip, "state": state, "state_hash": digest(state)}
            _require(canonical(cp) == canonical(expected_cp), seq, "CHECKPOINT")
            resumed = _Audit(meta, dataset.index, cp)
        elif seq > split:
            resumed.step(record, seq, recorded=True)
            _require(resumed.tip == fresh.tip, seq, "RESUME")
    _require(next(records, None) is None, count + 1, "EXTRA")
    full_hash = digest(fresh.snapshot())
    resumed_hash = digest(resumed.snapshot())
    _require(full_hash == resumed_hash, count, "FINAL")
    return {"status": "PASS", "accepted": len(fresh.seen), "draws": len(fresh.seen),
            "rejected": count - len(fresh.seen), "checkpoint_seq": split,
            "full_hash": full_hash, "resumed_hash": resumed_hash,
            "full_tip": fresh.tip, "resumed_tip": resumed.tip}, cp


def _verified_bundle(base: Path, run_id: str, anchor: str):
    directory = run_directory(base, run_id)
    manifest = _decode(_file(directory / "manifest.json", 0), 0)
    _require(digest(manifest) == anchor, 0, "ANCHOR")
    _require(manifest.keys() == {"header", "records", "checkpoint_seq", "checkpoint_hash",
                                "tip", "final_hash"}, 0, "MANIFEST")
    meta, hashes, split = manifest["header"], manifest["records"], manifest["checkpoint_seq"]
    _require(type(meta) is dict and meta.get("run_id") == run_id, 0, "IDENTITY")
    _require(type(hashes) is list and type(split) is int and
             0 < split < len(hashes) <= MAX_REQUESTS, 0, "COUNT")
    rows = []

    def records():
        raw = _file(directory / "events.jsonl", 1, MAX_REQUESTS * 2048)
        for seq, line in enumerate(raw.splitlines(keepends=True), 1):
            _require(seq <= len(hashes) and len(line) <= 2048, seq, "EXTRA_OR_OVERSIZE")
            record = _decode(line, seq)
            _require(digest(record) == hashes[seq - 1], seq, "RECORD_DIGEST")
            rows.append(record)
            yield record

    def checkpoint():
        cp = _decode(_file(directory / "checkpoint.json", split), split)
        _require(digest(cp) == manifest["checkpoint_hash"], split, "CHECKPOINT_DIGEST")
        return cp

    # Finish digest, transition and checkpoint checks for each sequence number
    # before looking at the next one. Later damage must not mask earlier damage.
    report, cp = _audit(meta, records(), len(hashes), split, checkpoint)
    _require(report["full_tip"] == manifest["tip"] and report["full_hash"] == manifest["final_hash"],
             len(rows), "FINAL_DIGEST")
    return meta, rows, cp, report


def verify(base: Path, run_id: str, anchor: str) -> dict:
    """anchor must come from a trusted copy outside the archive."""
    return _verified_bundle(base, run_id, anchor)[-1]
