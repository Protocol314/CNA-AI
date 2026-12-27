"""AK. Pure fire lookups and loss menus for host-certified exposure pools.

The engine constructs the simultaneous fire plan and supplies ordered dice.
Only the owner may choose from allocate() after both sides' results are known.
"""
from .kernel import integer, require, token


def _pair(table, raw, dice):
    require(type(table) is dict and integer(table.get("faces"), 2) and table["faces"] < 10
            and integer(table.get("divisor"), 1), "UNRESOLVED_FIRE_TABLE")
    require(integer(raw, 1) and type(dice) is list and len(dice) == 2
            and all(integer(d, 1) and d <= table["faces"] for d in dice), "AK_FIRE")
    return 10*dice[0] + dice[1]


def _band(rows, point, code):
    """Require ordered, disjoint intervals and an explicit matching row."""
    require(type(rows) is list and rows, code)
    match, end = None, -1
    for i, row in enumerate(rows):
        require(type(row) is list and len(row) == 3
                and integer(row[0]) and integer(row[1]) and end < row[0] <= row[1], code)
        if row[0] <= point <= row[1]:
            match = i
        end = row[1]
    require(match is not None, code)
    return match


def barrage(table, raw, dice, *, shift=0):
    """P2-D's line-target bands only. No extrapolation or fractional column."""
    pair = _pair(table, raw, dice)
    require(table.get("target", "line") == "line" and
            table.get("dice", "LARGE_DIE_FIRST") == "LARGE_DIE_FIRST",
            "UNRESOLVED_BARRAGE_PROFILE")
    power, remainder = divmod(raw, table["divisor"])
    require(not remainder, "UNRESOLVED_BARRAGE_POWER")
    i = _band(table.get("columns"), power, "UNRESOLVED_BARRAGE_POWER")
    require(type(shift) is int and shift <= 0, "AT_BARRAGE_SHIFT")
    i += shift
    if i < 0:
        return "NONE"
    rows = table["columns"][i][2]
    j = _band(rows, pair, "UNRESOLVED_BARRAGE_CELL")
    result = rows[j][2]
    require(result in ("NONE", "PIN"), "UNRESOLVED_BARRAGE_CELL")
    return result


def anti(table, raw, dice, phasing, *, shift=0):
    """P2-E ordered anti-armour lookup. Preserve the disputed low-strength gap."""
    pair = _pair(table, raw, dice)
    require(type(phasing) is bool, "AK_PHASING")
    require(integer(table.get("zero_raw_max")) and type(table.get("phasing_shift")) is int
            and table["phasing_shift"] <= 0, "UNRESOLVED_ANTI_PROFILE")
    divisor = table["divisor"]
    if raw <= table["zero_raw_max"]:
        actual = 0
    else:
        require(2*raw > divisor, "UNRESOLVED_ANTI_ROUNDING")
        actual = (2*raw + divisor) // (2*divisor)
    i = _band(table.get("rows"), pair, "UNRESOLVED_ANTI_PAIR")
    rows = table["rows"]
    if phasing:
        i = max(0, i + table["phasing_shift"])
    cells = rows[i][2]
    require(type(cells) is list and cells and all(
        type(row[2]) is list and len(row[2]) == len(cells) for row in rows),
        "UNRESOLVED_ANTI_COLUMNS")
    require(type(shift) is int and shift <= 0, "AT_ANTI_SHIFT")
    require(not shift or actual < len(cells), "UNRESOLVED_AT_OVERFLOW_ORDER")
    loss = cells[max(0, min(actual, len(cells)-1) + shift)]
    require(integer(loss), "UNRESOLVED_ANTI_CELL")
    return loss


def allocate(points, targets, *, limited=frozenset(), cap=0):
    """All irredundant loss vectors, keyed by exposed ID. Never truncate ties.

    A vector may exceed the requirement only when removing any single loss
    would leave too few absorbed points. Saturate at the attainable value.
    All slots in limited draw on one shared loss budget.
    """
    require(integer(points) and type(targets) is dict and all(
        token(k) and type(v) is list and len(v) == 2 and integer(v[0]) and integer(v[1], 1)
        for k, v in targets.items()), "AK_EXPOSURE")
    require(len(targets) <= 128, "UNRESOLVED_ANTI_SIZE")
    require(type(limited) in (set,frozenset) and limited<=targets.keys() and integer(cap),
            "AK_SHARED")
    keys = sorted(targets)
    suffix = [0] * (len(keys)+1)
    ranked = [()] * (len(keys)+1)
    for i in reversed(range(len(keys))):
        n, rate = targets[keys[i]]
        suffix[i],ranked[i] = suffix[i+1],ranked[i+1]
        if keys[i] in limited:
            ranked[i] = tuple(sorted((*ranked[i],(rate,n)),reverse=True))
        else:
            suffix[i] += n*rate

    def capacity(i,left):
        # Spend the remaining quota on the greatest protection values first.
        total = suffix[i]
        for rate,n in ranked[i]:
            if not left:
                break
            used = min(n,left)
            total += used*rate
            left -= used
        return total

    required = min(points, capacity(0,cap))
    taken, choices = dict.fromkeys(keys, 0), []
    visits = 0

    def search(index, absorbed, smallest, left):
        nonlocal visits
        visits += 1
        require(visits <= 50000 and len(choices)*max(len(keys), 1) <= 131072,
                "UNRESOLVED_ANTI_SEARCH")
        if absorbed >= required:
            if smallest is None or absorbed - smallest < required:
                choices.append(taken.copy())
            return
        if absorbed+capacity(index,left)<required:
            return
        key = keys[index]
        available, rate = targets[key]
        shared = key in limited
        if shared:
            available = min(available,left)
        gap = required - absorbed
        # Skip branches that cannot absorb enough even with the entire suffix.
        minimum = max(0, (gap - capacity(index+1,left) + rate-1)//rate)
        maximum = min(available, (gap + rate-1)//rate)
        for amount in range(minimum, maximum+1):
            taken[key] = amount
            least = rate if amount and (smallest is None or rate < smallest) else smallest
            search(index+1, absorbed + amount*rate, least,left-amount if shared else left)
        taken[key] = 0

    search(0, 0, None,cap)
    return choices
