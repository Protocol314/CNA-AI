"""Single-writer, bounded synthetic sample ledger."""
from copy import deepcopy
from fractions import Fraction
import hashlib
from threading import Lock

from cna_data.contracts import digest, load_dataset
from .protocol import MAX_REQUESTS, RNG, command_copy, header

_UNIT = Fraction(1, 3)


class Engine:
    """One instance serializes all submissions for a local run.

    actor is supplied by the trusted caller, never derived from a submitted seat.
    Invalid envelopes raise ValueError before entering the command stream.
    """

    def __init__(self, run_id: str, seed: int):
        dataset = load_dataset()
        self._index = dataset.index
        self._lock = Lock()
        self._state = {
            "version": 0, "draws": 0, "seen": [],
            "balances": {k: "1" if k == "WEST.HUB" else "0" for k in self._index.neighbors},
        }
        self._header = header(run_id, seed, dataset.data_hash, digest(self._state))
        self._tip = digest(self._header)
        self._records = []
        self._sealed = False

    def manifest(self) -> dict:
        return self._header.copy()

    def snapshot(self) -> dict:
        with self._lock:
            return deepcopy(self._state)

    def checkpoint(self) -> dict:
        with self._lock:
            return {"seq": len(self._records), "tip": self._tip,
                    "state": deepcopy(self._state), "state_hash": digest(self._state)}

    def records(self) -> list:
        with self._lock:
            return deepcopy(self._records)

    def seal(self):
        """Freeze the producer before creating an immutable local evidence bundle."""
        with self._lock:
            self._sealed = True
            return deepcopy(self._records)

    @classmethod
    def replay_checkpoint(cls, base, run_id, anchor):
        """Use the producer on an authenticated suffix, without reopening the writer."""
        from .replay import IntegrityError, _verified_bundle

        meta, rows, cp, report = _verified_bundle(base, run_id, anchor)
        engine = cls(run_id, meta["seed"])
        engine._state, engine._tip = cp["state"], cp["tip"]
        engine._records = rows[:cp["seq"]]
        for seq, row in enumerate(rows[cp["seq"]:], cp["seq"] + 1):
            generated = engine.submit(row["actor"], row["command"])
            if digest(generated) != digest(row):
                raise IntegrityError(seq, "ENGINE_RESUME")
        result = engine.checkpoint()
        if result["state_hash"] != report["full_hash"] or result["tip"] != report["full_tip"]:
            raise IntegrityError(len(rows), "ENGINE_FINAL")
        return result

    def _check(self, actor, cmd):
        if cmd["run_id"] != self._header["run_id"]:
            return "RUN"
        if actor != cmd["seat_id"] or actor not in self._index.active:
            return "OWNER"
        if cmd["command_id"] in self._state["seen"]:
            return "DUPLICATE"
        if cmd["version"] != self._state["version"]:
            return "STALE"
        if cmd["decision_id"] != f"d{self._state['version']}":
            return "DECISION"
        if cmd["action"] != "TRANSFER":
            return "FORBIDDEN"
        try:
            target = self._index.canonical(cmd["to"])
        except ValueError:
            return "UNKNOWN_CELL"
        origin = self._index.active[actor]
        if target not in self._index.neighbors[origin]:
            return "NOT_ADJACENT"
        if Fraction(self._state["balances"][origin]) < _UNIT:
            return "INSUFFICIENT"
        return "ACCEPTED"

    def _transfer(self, actor, cmd):
        old = self._state
        origin = self._index.active[actor]
        target = self._index.canonical(cmd["to"])
        balances = old["balances"].copy()
        balances[origin] = str(Fraction(balances[origin]) - _UNIT)
        balances[target] = str(Fraction(balances[target]) + _UNIT)
        draw = old["draws"]
        stream = f"{RNG}:{self._header['seed']}:{draw}".encode("ascii")
        bit = hashlib.sha256(stream).digest()[0] >> 7
        event = {"source": origin, "target": target, "amount": str(_UNIT),
                 "draw_index": draw, "bit": bit}
        return {"balances": balances, "version": old["version"] + 1, "draws": draw + 1,
                "seen": old["seen"] + [cmd["command_id"]]}, event

    def submit(self, actor: str, command: dict) -> dict:
        cmd = command_copy(actor, command)
        with self._lock:
            if self._sealed:
                raise ValueError("SEALED")
            if len(self._records) >= MAX_REQUESTS:
                raise ValueError("LOG_LIMIT")
            code = self._check(actor, cmd)
            state, event = self._state, None
            if code == "ACCEPTED":
                state, event = self._transfer(actor, cmd)
            record = {"seq": len(self._records) + 1, "previous_event_hash": self._tip,
                      "actor": actor, "command": cmd, "status": code, "event": event,
                      "before": digest(self._state), "after": digest(state)}
            tip = digest(record)
            reply = deepcopy(record)
            self._records.append(record)
            self._state, self._tip = state, tip
            return reply
