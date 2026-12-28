"""Private initiative comparison for a single attempt, including a tied attempt.

Only the engine supplies the cursor and board flags. German presence counts
eligible on-board combat units only. The caller retains the seed privately.
The returned JSON record is a fresh snapshot with no shared mutable state.
"""
from hashlib import sha256
from struct import pack


STREAM = "CNA-AI/initiative/sha256-byte/v1"
_DOMAIN = STREAM.encode("ascii") + b"\0"
_LIMIT = 1 << 64
_MAX_TRIES = 64  # Stop the fixture on exhaustion. Never substitute a die.


def _require(ok):
    if not ok:
        raise ValueError("INITIATIVE_INPUT")


def _inputs(seed, index, gt, rules, leader, german, preset):
    _require(type(seed) is int and 0 <= seed < 2**63)
    _require(type(index) is int and 0 <= index < _LIMIT)
    _require(type(gt) is int and 1 <= gt <= 111)
    _require(type(leader) is bool and type(german) is bool)
    _require(type(preset) is str and preset in ("", "AX", "CW"))
    _require(not preset or (gt == 1 and index == 0))
    _require(type(rules) is dict and type(rules.get("faces")) is int and rules["faces"] == 6)
    cw, ax = rules.get("cw"), rules.get("ax")
    _require(type(ax) is dict and all(type(ax.get(k)) is int for k in ("leader", "german", "other")))
    _require(type(cw) is list and cw)
    previous = 0
    for row in cw:
        _require(type(row) is list and len(row) == 3 and all(type(n) is int for n in row))
        start, end, _ = row
        _require(previous < start <= end <= 111)
        previous = end
    _require(any(start <= gt <= end for start, end, _ in cw))


def roll(seed: int, index: int, gt: int, rules: dict, *, leader: bool,
         german: bool, preset: str = "") -> tuple[str, int, dict]:
    """Consume AX then CW raw indices, returning the next unused index.

    Hash the domain, seed and index (both unsigned big-endian 64-bit).
    Keep only the first byte. Values below 252 give 42 outcomes per face.
    """
    _inputs(seed, index, gt, rules, leader, german, preset)
    draws, scores = [], {}
    start = index
    winner = preset
    if not preset:
        ax = rules["ax"]["leader" if leader else "german" if german else "other"]
        cw = next(value for lo, hi, value in rules["cw"] if lo <= gt <= hi)
        for side, rating in (("AX", ax), ("CW", cw)):
            for _ in range(_MAX_TRIES):
                if index + 1 >= _LIMIT:
                    raise ValueError("INITIATIVE_CURSOR")
                raw = sha256(_DOMAIN + pack(">QQ", seed, index)).digest()[0]
                accepted = raw < 252
                draws.append(dict(side=side, index=index, raw=raw, accepted=accepted))
                index += 1
                if accepted:
                    die = 1 + raw % 6
                    scores[side] = dict(rating=rating, die=die, total=rating + die)
                    break
            else:
                raise ValueError("INITIATIVE_DRAW_LIMIT")
        difference = scores["AX"]["total"] - scores["CW"]["total"]
        winner = "AX" if difference > 0 else "CW" if difference < 0 else "TIE"
    return winner, index, dict(stream=STREAM, gt=gt, start=start, end=index,
                               preset=preset, winner=winner, faces=6, draws=draws, scores=scores)


def _match(actual, expected):
    """Exact JSON type and content comparison, including bool vs integer."""
    if type(actual) is not type(expected):
        raise ValueError("INITIATIVE_TYPE")
    if type(expected) is dict:
        if actual.keys() != expected.keys():
            raise ValueError("INITIATIVE_KEYS")
        for key, value in expected.items():
            _match(actual[key], value)
    elif type(expected) is list:
        for a, b in zip(actual, expected, strict=True):
            _match(a, b)
    elif actual != expected:
        raise ValueError("INITIATIVE_MISMATCH")


def check_roll(record: dict, seed: int, index: int, gt: int, rules: dict, *,
               leader: bool, german: bool, preset: str = "") -> None:
    """Independently reproduce the scalar draws, accepted scores and result."""
    _inputs(seed, index, gt, rules, leader, german, preset)
    cursor = index
    expected_draws, expected_scores = [], {}
    result = preset
    if not preset:
        totals = []
        prefix = (STREAM + "\0").encode("ascii") + seed.to_bytes(8, "big")
        for side in ("AX", "CW"):
            if side == "CW":
                rating, = [value for lo, hi, value in rules["cw"] if gt in range(lo, hi + 1)]
            else:
                key = "other"
                if german:
                    key = "german"
                if leader:
                    key = "leader"
                rating = rules["ax"][key]
            stop = min(cursor + _MAX_TRIES, _LIMIT - 1)
            while cursor < stop:
                octet = int(sha256(prefix + cursor.to_bytes(8, "big")).hexdigest()[:2], 16)
                quotient, remainder = divmod(octet, rules["faces"])
                valid = quotient < 256 // rules["faces"]
                expected_draws.append({"side": side, "raw": octet, "index": cursor, "accepted": valid})
                cursor += 1
                if valid:
                    totals.append(rating + remainder + 1)
                    expected_scores[side] = {"die": remainder + 1, "total": totals[-1], "rating": rating}
                    break
            else:
                raise ValueError("INITIATIVE_NO_DRAW")
        result = "TIE"
        if totals[0] != totals[1]:
            result = ("AX", "CW")[totals[1] > totals[0]]
    _match(record, {"stream": STREAM, "gt": gt, "start": index, "end": cursor,
                    "faces": rules["faces"], "preset": preset, "winner": result,
                    "draws": expected_draws, "scores": expected_scores})
