"""Versioned reference history, independent of player commands and game phases."""
from dataclasses import dataclass, astuple, replace
from hashlib import sha256
import json
import re
from threading import Lock
from types import MappingProxyType
from typing import Mapping

_TOKEN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,79}")
_LINKS = ("member", "assign", "attach")
_REMOVE = {"unmember": "member", "unassign": "assign", "detach": "attach"}
_LIMIT = 32768


def _hash(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _token(value):
    if type(value) is not str or not _TOKEN.fullmatch(value):
        raise ValueError("TOKEN")
    return value


@dataclass(frozen=True, order=True, slots=True)
class Moment:
    gt: int
    os: int
    seq: int

    def __post_init__(self):
        for n, low, high in ((self.gt, 1, 111), (self.os, 1, 3), (self.seq, 0, 999999)):
            if type(n) is not int or not low <= n <= high:
                raise ValueError("TIME")


@dataclass(frozen=True, slots=True)
class Event:
    id: str
    at: Moment
    kind: str
    unit: str
    target: str
    ref: str

    def checked(self):
        if type(self.at) is not Moment or type(self.target) is not str:
            raise ValueError("EVENT")
        for item in (self.id, self.kind, self.unit, self.ref):
            _token(item)
        if self.kind in ("arrive", "withdraw", "return"):
            if self.target:
                raise ValueError("TARGET")
        elif self.kind in _LINKS or self.kind in _REMOVE or self.kind == "rename":
            _token(self.target)
        else:
            raise ValueError("KIND")
        return Event(self.id, Moment(self.at.gt, self.at.os, self.at.seq),
                     self.kind, self.unit, self.target, self.ref)


@dataclass(frozen=True, slots=True)
class Snapshot:
    version: int
    active: frozenset[str]
    labels: Mapping[str, str]
    member: Mapping[str, str]
    assign: Mapping[str, str]
    attach: Mapping[str, str]
    state_hash: str
    tip: str


def _would_cycle(links, child, parent):
    todo = [parent]
    seen = set()
    while todo:
        node = todo.pop()
        if node == child:
            return True
        if node not in seen:
            seen.add(node)
            todo.extend(edges[node] for edges in links.values() if node in edges)
    return False


def _fold(scope, events, base=None):
    # Copy before mutation so a late failure cannot commit half of a batch.
    active = set(base.active) if base else set()
    labels = dict(base.labels) if base else {}
    links = {k: dict(getattr(base, k)) if base else {} for k in _LINKS}
    tip = base.tip if base else _hash(["ref.history/1", scope])
    for e in events:
        k, child, parent = e.kind, e.unit, e.target
        if k == "arrive":
            if child in labels or len(labels) >= 8192:
                raise ValueError("APPEARANCE")
            active.add(child)
            labels[child] = child
        elif k == "return":
            if child not in labels or child in active:
                raise ValueError("RETURN")
            active.add(child)
        elif child not in active:
            raise ValueError("INACTIVE")
        elif k == "withdraw":
            if any(child in edges or child in edges.values() for edges in links.values()):
                raise ValueError("OPEN_RELATION")
            active.remove(child)
        elif k == "rename":
            if labels[child] == parent:
                raise ValueError("UNCHANGED_LABEL")
            labels[child] = parent
        elif k in _REMOVE:
            edges = links[_REMOVE[k]]
            if edges.get(child) != parent:
                raise ValueError("RELATION_MISMATCH")
            del edges[child]
        else:
            if parent not in active or child in links[k]:
                raise ValueError("PARENT")
            if _would_cycle(links, child, parent):
                raise ValueError("CYCLE")
            links[k][child] = parent
        tip = _hash([tip, astuple(e)])
    return Snapshot((base.version if base else 0) + len(events), frozenset(active),
                    MappingProxyType(labels), *(MappingProxyType(links[k]) for k in _LINKS),
                    _hash([sorted(active), labels, links]), tip)


class Ledger:
    """Trusted importer only. A lock and an expected version serialize local writers."""
    def __init__(self, scope):
        self._scope = _token(scope)
        self._state = _fold(scope, ())
        self._events = ()
        self._ids = frozenset()
        self._lock = Lock()

    def append(self, expected_version, batch):
        if type(batch) not in (list, tuple) or not 1 <= len(batch) <= _LIMIT:
            raise ValueError("BATCH")
        batch = tuple(batch)
        with self._lock:
            if type(expected_version) is not int or expected_version != self._state.version:
                raise ValueError("STALE")
            if not batch or expected_version + len(batch) > _LIMIT:
                raise ValueError("CAPACITY")
            last = self._events[-1].at if self._events else None
            new, ids = [], set()
            for item in batch:
                if type(item) is not Event:
                    raise ValueError("EVENT")
                e = item.checked()
                if e.id in self._ids or e.id in ids:
                    raise ValueError("DUPLICATE")
                if last is not None and e.at <= last:
                    raise ValueError("ORDER")
                last = e.at
                ids.add(e.id)
                new.append(e)
            state = _fold(self._scope, new, self._state)
            # A frozen slotted dataclass still has a pickle restoration hook.
            # Never return the object kept as the next commit's base.
            result = replace(state, **{name: MappingProxyType(dict(getattr(state, name)))
                                      for name in ("labels", *_LINKS)})
            self._events, self._ids, self._state = self._events + tuple(new), self._ids | ids, state
            return result

    def records(self):
        with self._lock:
            return tuple(e.checked() for e in self._events)

    def at(self, cutoff):
        if type(cutoff) is not Moment:
            raise ValueError("TIME")
        with self._lock:
            past = tuple(e for e in self._events if e.at <= cutoff)
        return _fold(self._scope, past)


def replay(scope, events, expected_tip):
    """Rebuild a committed history with the same fold. Not a rules oracle."""
    log = Ledger(scope)
    if type(events) in (tuple, list) and not events:
        result = log.at(Moment(1, 1, 0))
    else:
        result = log.append(0, events)
    if result.tip != expected_tip:
        raise ValueError("HISTORY_HASH")
    return result
