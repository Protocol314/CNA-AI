"""BD. Independently check the external clock of a nonempty DEV command prefix.

No imports from the engine. Locations and dice are absent from this projection,
so the host must separately verify tactical legality, reaction triggers,
initiative rolls and victory predicates. The counters count completed boundaries.
"""

_SIDES = ("AX", "CW")
_FIELDS = {"actor", "action", "args", "before", "after", "holder", "first", "active", "status"}
_MOVE = ("MARCH", "ATTACK", "FINISH_MOVES")
_PROBES = ("MARCH", "PASS", "REACT", "ASSAULT")
_LAST = (111, 3)


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def _date(value):
    _check(type(value) is list and len(value) == 2 and all(type(n) is int for n in value)
           and 1 <= value[0] <= _LAST[0] and 1 <= value[1] <= _LAST[1], "BD_CLOCK_DATE")
    return tuple(value)


def _key(value):
    return type(value) is str and 0 < len(value) <= 96 and value.isprintable() and value == value.strip()


def _payload(op, args):
    _check(type(args) is list, "BD_CLOCK_ARGS")
    if op == "FIRST":
        valid = len(args) == 1 and args[0] in _SIDES
    elif op in ("HOLD", "RELEASE"):
        valid = len(args) == 1 and _key(args[0])
    elif op in ("ATTACK", "ASSAULT"):
        valid = len(args) == 2 and all(map(_key, args)) and args[0] != args[1]
    elif op in ("MARCH", "REACT"):
        valid = (len(args) == 2 and _key(args[0]) and type(args[1]) is list and args[1]
                 and all(type(step) is list and len(step) == 2 and _key(step[0])
                         and step[1] in ("", "road", "track", "rail") for step in args[1])
                 and len({step[0] for step in args[1]}) == len(args[1]))
    else:
        valid = not args
    _check(valid, "BD_CLOCK_ARGS")


def _other(side):
    return "CW" if side == "AX" else "AX"


class _Clock:
    def __init__(self, start, stop, holder, policy=None):
        self.policy = policy
        self.at, self.stop, self.holder = start, stop, holder
        self.stages = self.portions = self.turns = 0
        self.status = "RUNNING"
        self.first = self.active = ""
        self.next = ("FIRST",) if holder else ("INITIATIVE",)
        self.held, self.moved = set(), set()
        self.attack = None

    def _command(self, op, args):
        if op == "INITIATIVE":
            # The first later command is the earliest independent observation
            # of the winner. Empty initiative is never carried into FIRST.
            self.holder = None
            self.next = ("FIRST",)
        elif op == "FIRST":
            self.first = self.active = args[0]
            self.next = ("DETERMINE",)
        elif op in ("DETERMINE", "HOLD"):
            if op == "HOLD":
                _check(args[0] not in self.held, "BD_CLOCK_HOLD")
                self.held.add(args[0])
            self.next = ("HOLD", "START")
        elif op in ("MARCH", "REACT", "PASS", "START", "AGAIN"):
            if op == "AGAIN":
                self.moved.clear()
            if op in ("MARCH", "REACT"):
                _check(args[0] not in self.moved, "BD_CLOCK_MOVED")
                self.moved.add(args[0])
            self.next = _MOVE + ("PASS", "REACT") if op == "MARCH" else _MOVE
        elif op == "ATTACK":
            self.attack = args
            self.next = ("ASSAULT",)
        elif op == "FINISH_MOVES":
            # Presence of a mandatory opponent is a separate map check.
            self.next = ("ASSAULT", "END")
        elif op == "ASSAULT":
            _check(self.attack is None or self.attack == args, "BD_CLOCK_ASSAULT")
            self.attack = None
            self.next = ("RELEASE", "LOCK", "END")
        elif op == "RELEASE":
            _check(args[0] in self.held, "BD_CLOCK_RELEASE")
            self.held.remove(args[0])
            self.next = ("RELEASE", "LOCK")
        elif op == "LOCK":
            self.next = ("AGAIN", "END")
        elif op == "END":
            self.next = ("HANDOFF",)

    def _handoff(self, after):
        gt, os = self.at
        self.portions += 1
        self.held.clear()
        self.moved.clear()
        if self.active == self.first:
            _check(after == self.at and self.status == "RUNNING", "BD_CLOCK_SWAP")
            self.active = _other(self.active)
            self.next = ("HOLD", "START")
            return
        self.stages += 1
        self.turns += int(os == 3)
        successor = (gt+1, 1) if os == 3 else (gt, os+1)
        if self.status == "BLOCKED":
            # End-of-turn adjudication can fail before or after the date
            # changes. In either case both portions have already closed.
            _check(os == 3 and after in (self.at, successor), "BD_CLOCK_BLOCKED")
        elif self.at == self.stop:
            expected = "TERMINAL" if self.stop == _LAST and self.policy is None else "SHORT_COMPLETE"
            _check(after == self.at and self.status == expected, "BD_CLOCK_END")
        elif self.status == "TERMINAL":
            _check(os == 3 and after in (self.at, successor), "BD_CLOCK_EARLY")
        else:
            _check(after == successor and self.status == "RUNNING", "BD_CLOCK_ADVANCE")
        self.at = after
        self.first = self.active = ""
        if os == 3:
            self.holder = ""
        if self.policy is not None and self.status == "RUNNING":
            slot = self.policy[self.stages]
            if slot != "NORMAL":
                self.holder = "" if slot == "ROLL" else slot
        self.next = ("FIRST",) if self.holder else ("INITIATIVE",)

    def read(self, row):
        _check(self.status == "RUNNING", "BD_CLOCK_CLOSED")
        _check(type(row) is dict and row.keys() == _FIELDS and
               all(type(row[k]) is str for k in ("actor","action","holder","first","active","status"))
               and row["actor"] in _SIDES and row["holder"] in ("", *_SIDES), "BD_CLOCK_ROW")
        before, after = _date(row["before"]), _date(row["after"])
        _check(self.at == before and after <= self.stop, "BD_CLOCK_CHAIN")
        if self.holder is None:
            _check(row["holder"] in _SIDES, "BD_CLOCK_INITIATIVE")
            self.holder = row["holder"]
        _check((row["holder"], row["first"], row["active"]) ==
               (self.holder, self.first, self.active), "BD_CLOCK_ROLES")
        op, args = row["action"], row["args"]
        _check(op in self.next, "BD_CLOCK_ORDER")
        owner = self.active
        if op == "INITIATIVE":
            owner = "AX"
        elif op in ("FIRST", "DETERMINE"):
            owner = self.holder
        elif op in ("PASS", "REACT"):
            owner = _other(self.active)
        _check(row["actor"] == owner, "BD_CLOCK_ACTOR")
        _payload(op, args)
        self.status = row["status"]
        _check(self.policy is None or self.status != "TERMINAL","BE_CLOCK_EARLY")
        if op == "HANDOFF":
            self._handoff(after)
        else:
            _check(after == before and (self.status in ("RUNNING", "BLOCKED")
                   or self.status == "TERMINAL" and op in _PROBES), "BD_CLOCK_RESULT")
            self._command(op, args)


def audit(events, *, start=[1, 1], stop=[111, 3], policy=None):
    """Return the clock immediately after the last accepted event.

    A leading handoff closes one portion. A trailing handoff closes a stage,
    and closing OS3 also closes a turn, including a blocked end-of-turn
    adjudication. At the configured stop the clock stays in place.
    """
    first, last = _date(start), _date(stop)
    _check(first <= last and type(events) is list and events and type(events[0]) is dict,
           "BD_CLOCK_INPUT")
    holder = events[0].get("holder")
    if policy is not None:
        length = 3*(last[0]-first[0])+last[1]-first[1]+1
        _check((first,last) != ((1,1),_LAST) and type(policy) is list and len(policy) == length
               and all(k in (*_SIDES,"ROLL","NORMAL") for k in policy)
               and policy[0] != "NORMAL", "BE_CLOCK_POLICY")
        holder = "" if policy[0] == "ROLL" else policy[0]
    state = _Clock(first, last, holder, policy)
    for row in events:
        state.read(row)
    return dict(stages=state.stages, portions=state.portions, turns=state.turns,
                at=list(state.at), status=state.status)
