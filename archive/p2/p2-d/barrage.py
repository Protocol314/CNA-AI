"""Reproducible low-band outcomes on the authenticated line-only targets."""
from collections import Counter
from hashlib import sha256
from struct import pack

from board import require
from bridge import lookup

STREAM = b"CNA-AI/land-barrage/sha256-byte/v1\0"


def roll(seed, index, faces):
    """Two ordered pairs, auditing every byte, including rejection samples."""
    require(type(seed) is int and 0 <= seed < 2**63 and type(index) is int and
            0 <= index < 2**64-256 and faces == 6, "BARRAGE_STREAM")
    dice, raw = [], []
    for _ in range(256):
        byte = sha256(STREAM+pack(">QQ",seed,index)).digest()[0]
        raw.append(byte)
        index += 1
        if byte < 256 - 256 % faces:
            dice.append(1 + byte % faces)
        if len(dice) == 4:
            return index, dice, raw
    raise ValueError("DRAW_LIMIT")


def strengths(start, rows, table):
    cards = {t.key:t for t in start.traits}
    totals = Counter()
    for k, foe, amount in rows:
        src, dst = start.segment.unit(k), start.segment.unit(foe)
        require(cards[foe].kind=="line" and not dst.motor and not
                start.grid.edge(src.at,dst.at).obstacle and all(
                    start.grid.tiles[h].land=="clear" and not
                    (start.grid.tiles[h].rain or start.grid.tiles[h].mine)
                    for h in (src.at,dst.at)), "UNRESOLVED_BARRAGE_TARGET")
        totals[foe] += cards[k].barrage * amount
    result = {}
    for foe in sorted(totals):
        power,rem = divmod(totals[foe],table["divisor"])
        require(not rem and 0 < power <= table["columns"][-1][1], "UNRESOLVED_BARRAGE_POWER")
        result[foe] = power
    return result


def resolve(start, rows, table, index):
    # All plans use the same pre-result snapshot. Pin effects are published
    # together only after the final target. No truck loads in this population.
    rolls = []
    for key,power in strengths(start,rows,table).items():
        index,dice,raw = roll(start.seed,index,table["faces"])
        result = lookup(table,power,dice[0]*10 + dice[1])
        rolls.append(dict(unit=key,points=power,dice=dice,raw=raw,result=result))
    return index,tuple(r["unit"] for r in rolls if r["result"]=="PIN"),rolls
