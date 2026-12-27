"""One writer for bounded land fixtures, with host-only audit and deterministic dice."""
from copy import deepcopy
from hashlib import sha256
import json
from threading import RLock

SIDES = ("AX", "CW")


def require(ok, code):
    if not ok:
        raise ValueError(code)


def integer(x, minimum=0):
    return type(x) is int and x >= minimum


def token(x):
    return type(x) is str and 0 < len(x) <= 96 and x.isprintable() and x.strip() == x


def _shape(x, depth=0):
    require(depth <= 40, "SCHEMA_DEPTH")
    if type(x) is list:
        for item in x:
            _shape(item, depth+1)
    elif type(x) is dict:
        for key, item in x.items():
            require(type(key) is str, "SCHEMA_KEY")
            _shape(item, depth+1)
    else:
        require(x is None or type(x) in (str, int, bool), "SCHEMA_TYPE")


def canonical(x):
    _shape(x)
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(x):
    return sha256(canonical(x)).hexdigest()


class _Dice:
    def __init__(self, seed, index):
        self.seed, self.index, self.draws = seed, index, []

    def __call__(self, faces=6):
        require(integer(faces, 2) and faces <= 256, "FACES")
        for _ in range(256):
            raw = sha256(f"land/v1/{self.seed}/{self.index}".encode("ascii")).digest()[0]
            keep = raw < 256 - 256 % faces
            self.draws.append(dict(index=self.index, raw=raw, faces=faces, accepted=keep))
            self.index += 1
            if keep:
                return 1 + raw % faces
        raise ValueError("UNRESOLVED_DICE_LIMIT")


class Session:
    """The host alone may read state or record. Players use observe/candidates/submit."""

    def __init__(self, domain, initial, seed=0, *, profile="DEV-LAND"):
        require(type(profile) is str and profile == "DEV-LAND", "STRICT_BLOCKED")
        require(integer(seed) and seed < 2**63, "SEED")
        self._lock = RLock()
        # JSON has no shared references. Initial state must have exactly the
        # same aliasing semantics in memory and after a file round trip.
        self._domain, self._state, self._seed = domain, json.loads(canonical(initial)), seed
        self._events, self._ids, self._index = [], set(), 0
        self._root = self._tip = digest([profile, domain.name, seed, self._state])
        domain.validate(self._state)
        for key in getattr(domain, "empty_at_start", ()):
            require(not self._state[key], "REPLAY_ONLY")
        # A continuation of a clocked slice must use replay, with all receipts.
        if hasattr(domain, "validate_initial"):
            domain.validate_initial(self._state)
        # Only a domain with a verified parent may continue its dice stream.
        # The parent commitment is included in the hashed starting state.
        if hasattr(domain, "initial_cursor"):
            self._index = domain.initial_cursor(self._state,seed)
            require(integer(self._index), "DICE_CURSOR")

    @property
    def version(self):
        with self._lock:
            return len(self._events)

    @property
    def state(self):
        with self._lock:
            return deepcopy(self._state)

    def observe(self, actor):
        with self._lock:
            require(actor in SIDES, "SIDE")
            return deepcopy(self._domain.observe(self.state, actor)) | {"version": self.version}

    def candidates(self, actor):
        with self._lock:
            require(actor in SIDES, "SIDE")
            menu = []
            for op, args in self._domain.choices(self.state, actor):
                require(token(op) and type(args) is list, "ORDER")
                require(len(canonical([op, args])) <= 8192, "ORDER_SIZE")
                menu.append([op, deepcopy(args)])
            return menu

    def submit(self, uid, version, actor, action, args):
        with self._lock:
            require(token(uid) and uid not in self._ids, "DUPLICATE_OR_ID")
            require(integer(version) and version == self.version, "STALE_VERSION")
            require(token(actor) and actor in SIDES and token(action) and type(args) is list, "ORDER")
            wanted = canonical([action, args])
            require(len(wanted) <= 8192, "ORDER_SIZE")
            # The caller and the domain must not share the committed argument list.
            action, args = json.loads(wanted)
            require(any(wanted == canonical([op, a])
                        for op, a in self._domain.choices(self.state, actor)), "ILLEGAL_ORDER")
            proposed = self.state
            dice = _Dice(self._seed, self._index)
            self._domain.apply(proposed, actor, action, deepcopy(args), dice)
            self._domain.validate(proposed)
            event = dict(id=uid, version=version, actor=actor, action=action, args=args,
                         before=self._tip, draws=dice.draws, after=digest(proposed))
            tip = digest(event)
            self._state, self._index, self._tip = proposed, dice.index, tip
            self._events.append(event)
            self._ids.add(uid)
            return {"version": version+1}

    def record(self):
        with self._lock:
            return dict(root=self._root, events=deepcopy(self._events), tip=self._tip,
                        cursor=self._index, state=digest(self._state))


def replay(domain, initial, seed, record):
    h = Session(domain, initial, seed)
    require(type(record) is dict and type(record.get("events")) is list, "REPLAY_SHAPE")
    require(record.get("root") == h._root, "REPLAY_ROOT")
    for event in record["events"]:
        require(type(event) is dict and all(k in event for k in
                ("id", "version", "actor", "action", "args")), "REPLAY_EVENT")
        h.submit(event["id"], event["version"], event["actor"], event["action"], event["args"])
        require(canonical(event) == canonical(h._events[-1]), "REPLAY_DIVERGENCE")
    require(canonical(record) == canonical(h.record()), "REPLAY_TIP")
    return h
