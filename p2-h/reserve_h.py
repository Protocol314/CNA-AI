"""Land p. 28 §§18.23–24. Voluntary offense by released line counters.

The host authenticates the stage, target legality, ledger and incremental CP
quotes. This check is independent of the assignment fixture. It grants no
privilege to attack, move, or spend CP. Forced roles, held activity and
formations are outside this profile.
"""
from collections import Counter
from dataclasses import replace
from fractions import Fraction

import board
from board import require, token
from costs import Charge
import points
import reserve_g


def _roles(rows,own,*,current):
    require(type(rows) is tuple,"RESERVE_ROLES")
    released = []
    for row in rows:
        require(type(row) is tuple and len(row)==3 and all(map(token,row)),"RESERVE_ROLE")
        key,kind,_ = row
        require(key in own and kind in reserve_g.OFFENSE,"RESERVE_ACTION")
        marker = own[key].reserve
        if current and not marker:
            continue  # Ordinary participants retain their existing rules.
        require(marker in reserve_g.RELEASED,"RESERVE_NOT_RELEASED")
        released.append(row)
    if current:
        require(len(released)==len(set(released)),"DUPLICATE_RESERVE_ROLE")
    return tuple(released)


def _quotes(rows,own):
    require(type(rows) is tuple,"RESERVE_QUOTES")
    costs = {}
    for q in rows:
        require(type(q) is Charge and token(q.unit) and q.unit in own and q.unit not in costs
                and type(q.cp) is int and q.cp>=0,"RESERVE_QUOTE")
        costs[q.unit] = Fraction(q.cp)
    return costs


def authorize(seg,active,roles,charges,rules,*,prior=(),strict=True):
    """Return (immutable segment after extra DP, released-role history).

    roles has one (counter, kind, target hex) per voluntary role in this
    window. charges contains one net costs.Charge per affected active unit,
    including any idle neighbors. Only released volunteers consume this
    authorization. Their accounts include earlier CP from both sides of
    the same OS. The host posts the new CP once at ordinary settlement.

    Pass the returned history as prior in the next window of this OS only.
    Its DP has already been applied. Strict mode preserves P2-G's mixed
    R2 hold. Development mode (strict=False) interprets §18.24's additional
    DP as a single per-counter, per-OS consequence of any voluntary offense.
    Both modes count each ASSAULT or PROBE target separately under §18.23–24.
    """
    require(type(active) is str and active in board.SIDES and type(strict) is bool
            and type(seg) is board.Segment and type(seg.units) is tuple and seg.units
            and all(type(u) is board.Unit for u in seg.units)
            and len({u.key for u in seg.units})==len(seg.units),"RESERVE_SCOPE")
    own = {u.key:u for u in seg.units if u.side==active}
    earlier = _roles(prior,own,current=False)
    new = _roles(roles,own,current=True)
    due = _quotes(charges,own)
    history = earlier+tuple(sorted(new))
    close = Counter(k for k,kind,_ in history if kind in reserve_g.CLOSE)
    require(all(n<=1 for n in close.values()),"RESERVE_ASSAULT")
    counts = Counter(k for k,_,_ in history)
    if strict:
        require(all(own[k].reserve!="R2" or n==1 for k,n in counts.items()),
                "UNRESOLVED_RESERVE_MIXED")

    # One consolidated cost per participant, independent of role or target order.
    prior_ids = {k for k,_,_ in earlier}
    changed = {}
    for k in sorted({k for k,_,_ in new}):
        u = own[k]
        reserve_g._independent(seg,u)
        require(k in due,"RESERVE_QUOTE")
        require(u.account.spent+due[k]<=reserve_g._limit(u),"RELEASE_LIMIT")
        account = u.account
        if u.reserve=="R2" and k not in prior_ids:
            account = replace(account,cohesion=account.cohesion-1)
            changed[k] = replace(u,account=account)
        points.validate_activity(account,rules,"ATTACK")
    if changed:
        seg = replace(seg,units=tuple(changed.get(u.key,u) for u in seg.units))
    return seg,history
