"""AF wear. The host provides one stop, the weather and authenticated prices.

stocks maps a unique lot ID to unit, nation, model, kind, ready, bar, bp and
checked. Use a single lot per type/unit in each roll group. On return, only
the BP ledger is advanced. The host must choose one allocation per rolled
group and transfer the broken amounts before movement resumes.
"""
from bisect import bisect_right
from collections import Counter, defaultdict
from copy import deepcopy
from fractions import Fraction
from itertools import combinations
from math import ceil, comb

from .kernel import integer, require, token


def apportion(counts: dict[str, int], broken: int) -> list[dict[str, int]]:
    """DEV §21.36. Preserve all equal largest-remainder solutions, including zeros."""
    require(type(counts) is dict and all(token(k) and integer(v) for k, v in counts.items())
            and integer(broken) and broken <= sum(counts.values()), "AF_COUNTS")
    require(len(counts) <= 1024, "UNRESOLVED_WEAR_SIZE")
    keys, total = sorted(counts), sum(counts.values())
    if not broken:
        return [dict.fromkeys(keys, 0)]
    quotients = {k: divmod(broken * counts[k], total) for k in keys}
    base = {k: pair[0] for k, pair in quotients.items()}
    extra = broken - sum(base.values())
    if not extra:
        return [base]
    cutoff = sorted((r for _, r in quotients.values()), reverse=True)[extra - 1]
    tied = []
    for k, (_, r) in quotients.items():
        if r > cutoff:
            base[k] += 1
            extra -= 1
        elif r == cutoff:
            tied.append(k)
    require(comb(len(tied), extra) * len(keys) <= 65536, "UNRESOLVED_WEAR_TIES")
    return [base | {k: base[k]+1 for k in subset} for subset in combinations(tied, extra)]


def _options(lots, n):
    choices = apportion({k: x["ready"] for k, x in lots.items()}, n)
    # The printed text calls for proportionality across both axes. Do not
    # silently relax a margin if no joint solution satisfies both at once.
    for axis in (("unit",), ("nation", "kind", "model")):
        labels = {k: tuple(x[v] for v in axis) for k, x in lots.items()}
        index = {v: str(i) for i, v in enumerate(sorted(set(labels.values())))}

        def grouped(counts):
            result = Counter()
            for k, value in counts.items():
                result[index[labels[k]]] += value
            return result

        margins = grouped({k: x["ready"] for k, x in lots.items()})
        allowed = {tuple(sorted(row.items())) for row in apportion(dict(margins), n)}
        choices = [p for p in choices if tuple(sorted(grouped(p).items())) in allowed]
    require(choices, "UNRESOLVED_WEAR_MARGINS")
    return choices


def _number(x):
    require(integer(x) or token(x), "AF_FRACTION")
    try:
        value = Fraction(x)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("AF_FRACTION") from exc
    require(value >= 0 and str(value) == str(x), "AF_FRACTION")
    return value


def _journey(legs, table):
    require(type(legs) is list and legs, "AF_JOURNEY")
    cost = storm = bp = Fraction()
    weather = set()
    for l in legs:
        require(type(l) is dict and {"cp", "bp", "weather", "road"} <= l.keys()
                and l["weather"] in ("normal", "rain", "sand", "hot")
                and type(l["road"]) is bool, "AF_LEG")
        weather.add(l["weather"])
        cp, base = _number(l["cp"]), _number(l["bp"])
        cost += cp
        if l["weather"] == "sand":
            storm += cp
        if l["road"] and l["weather"] == "rain":
            base = _number(l.get("track"))
        bp += base + _number(l.get("crossing", 0))
    if "hot" in weather:
        require(len(weather) == 1, "UNRESOLVED_WEAR_MIXED_HEAT")
        return bp, table["hot"]
    if "sand" in weather:
        threshold = _number(table.get("sand_share"))
        require(cost > 0 and 0 < threshold <= 1 and integer(table.get("sand_shift"), 1),
                "UNRESOLVED_WEAR_SAND")
        if storm >= cost * threshold:
            return bp, table["sand_shift"]
    return bp, 0


def _chart(table):
    """Expand ordered die intervals and reject holes or conflicting cells."""
    err = "UNRESOLVED_WEAR_TABLE"
    require(type(table) is dict and {"faces", "lower", "bar", "bar_range", "rows",
            "hot", "single_ignore", "alternate"} <= table.keys(), err)
    faces, lower, bars = table["faces"], table["lower"], table["bar_range"]
    require(integer(faces, 2) and faces < 10 and integer(table["hot"], 1)
            and type(lower) is list and len(lower) > 1 and lower[0] == 0
            and all(integer(v) for v in lower) and lower == sorted(set(lower))
            and type(bars) is list and len(bars) == 2 and all(type(v) is int for v in bars)
            and bars[0] <= bars[1] and type(table["bar"]) is dict
            and all(type(table["bar"].get(k)) is int for k in ("truck", "recon")), err)
    pairs = [10*a+b for a in range(1, faces+1) for b in range(1, faces+1)]
    result = [dict() for _ in lower]
    rates = set()
    require(type(table["rows"]) is list and len(table["rows"]) <= 101, err)
    for entry in table["rows"]:
        require(type(entry) is list and len(entry) == 2, err)
        rate, cells = entry
        require(integer(rate) and rate <= 100 and rate not in rates
                and type(cells) is list and len(cells) == len(lower), err)
        rates.add(rate)
        for column, interval in zip(result, cells):
            if interval is None:
                continue
            require(type(interval) is list and len(interval) == 2
                    and all(integer(v) and v in pairs for v in interval)
                    and interval[0] <= interval[1], err)
            for code in pairs:
                if interval[0] <= code <= interval[1]:
                    require(code not in column, err)
                    column[code] = rate
    alt = table["alternate"]
    require(all(len(col) == len(pairs) for col in result) and not any(result[0].values())
            and integer(table["single_ignore"]) and table["single_ignore"] in rates
            and type(alt) is dict and integer(alt.get("percent")) and alt["percent"] in rates
            and 0 < _number(alt.get("ratio")) < 1, err)
    return result


def stop(stocks, legs, table, roll):
    """Process one moving stack on a Session draft using its private roll callback.

    The input follows the P2-C ordered-pair table format. Weather effects are
    quoted per leg. A rain road takes its track BP while crossing BP is separate.
    """
    require(type(stocks) is dict and stocks and callable(roll), "AF_STOP")
    chart = _chart(table)
    delta, shift = _journey(legs, table)
    groups = defaultdict(dict)
    out = deepcopy(stocks)
    for k, x in out.items():
        require(token(k) and type(x) is dict and integer(x.get("ready"), 1)
                and all(token(x.get(key)) for key in ("unit", "model", "nation"))
                and type(x.get("bar")) is int and type(x.get("checked")) is int
                and x["checked"] >= -1, "AF_STOCK")
        kind, bar = x.get("kind"), x["bar"]
        if kind in ("truck", "recon"):
            require(bar == table["bar"][kind], "AF_BAR")
            family = kind
        else:
            require(kind in ("tank", "sp")
                    and table["bar_range"][0] <= bar <= table["bar_range"][1], "AF_BAR")
            family = "rated"
        prior = _number(x.get("bp"))
        require(x["checked"] <= bisect_right(table["lower"], ceil(prior))-1, "AF_PREMATURE")
        bp = prior + delta
        x["bp"] = str(bp)
        raw = bisect_right(table["lower"], ceil(bp)) - 1
        require(raw >= x["checked"], "AF_REGRESSION")
        if not raw or raw == x["checked"]:
            continue
        x["checked"] = raw
        if raw + bar + shift > 0:
            groups[family, bar, raw][k] = x
    checks = []
    for (family, bar, raw), lots in sorted(groups.items()):
        require(len(lots) == len({(x["unit"], x["nation"], x["kind"], x["model"])
                                   for x in lots.values()}), "AF_DUPLICATE_LOT")
        column = min(len(chart)-1, raw + bar + shift)
        dice = [roll(table["faces"]) for _ in range(2)]
        require(all(integer(v, 1) and v <= table["faces"] for v in dice), "AF_DIE")
        rate = chart[column][10*dice[0]+dice[1]]
        total = sum(x["ready"] for x in lots.values())
        n = ceil(Fraction(total * rate, 100))
        if total == 1 and rate == table["single_ignore"]:
            n = 0
        elif rate == table["alternate"]["percent"]:
            require(n == ceil(total * _number(table["alternate"]["ratio"])),
                    "UNRESOLVED_WEAR_ROUNDING")
        checks.append(dict(family=family, bar=bar, raw=raw, column=column, dice=dice,
                           percent=rate, broken=n, choices=_options(lots, n)))
    return out, checks
