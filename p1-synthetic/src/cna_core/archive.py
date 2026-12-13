"""Write-once evidence. An unfinished directory is never considered a commit."""
from copy import deepcopy
import os
from pathlib import Path

from cna_data.contracts import canonical, digest
from .engine import Engine
from .protocol import run_directory
from .replay import audit_rows


def _write(path, data):
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def publish(base: Path, engine: Engine, checkpoint: dict) -> str:
    """Exclusive directory creation elects the writer. Keep the returned hash separately."""
    meta = engine.manifest()
    directory = run_directory(base, meta["run_id"])
    rows = engine.seal()
    cp = deepcopy(checkpoint)
    report = audit_rows(meta, rows, cp)
    manifest = {"header": meta, "records": [digest(row) for row in rows],
                "checkpoint_seq": cp["seq"], "checkpoint_hash": digest(cp),
                "tip": report["full_tip"], "final_hash": report["full_hash"]}
    directory.mkdir(exist_ok=False)
    _write(directory / "events.jsonl", b"".join(canonical(row) + b"\n" for row in rows))
    _write(directory / "checkpoint.json", canonical(cp) + b"\n")
    # No accepted run without a complete final manifest and an external hash.
    _write(directory / "manifest.json", canonical(manifest) + b"\n")
    return digest(manifest)


def demo(base: Path, run_id: str) -> str:
    """Ten protocol probes, including replay of a pre-checkpoint command ID."""
    run_directory(base, run_id)
    engine = Engine(run_id, seed=17)

    def send(actor, key, version, dest="EAST.GATE", *, seat=None, action="TRANSFER"):
        engine.submit(actor, {"run_id": run_id, "command_id": key, "seat_id": seat or actor,
                              "version": version, "decision_id": f"d{version}",
                              "action": action, "to": dest})

    send("ALPHA", "a", 0)
    send("ALPHA", "old", 0)
    send("BETA", "owner", 1, seat="ALPHA")
    send("ALPHA", "bad", 1, action="PATCH")
    checkpoint = engine.checkpoint()
    send("ALPHA", "a", 0)
    send("BETA", "b", 1, "EAST.DOCK")
    send("GAMMA", "c", 2)
    send("ALPHA", "far", 3, "EAST.DOCK")
    send("BETA", "d", 3, "WEST.HUB")
    send("ALPHA", "e", 4)
    return publish(base, engine, checkpoint)
