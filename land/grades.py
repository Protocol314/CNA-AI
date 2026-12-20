"""BO. Effective organizational size, not authorization to attack or reassign."""
from collections import Counter, defaultdict
import re

from . import hierarchy
from .kernel import digest, integer, require, token


_DOWN = {"division":"brigade","brigade":"battalion","battalion":"company"}
_FIELDS = {"side","level","physical","at","assigned","attached","maximum","current","role","known"}


def _check(v):
    require(type(v) is dict and set(v) == {"units","pair","proof"} and token(v["proof"])
            and re.fullmatch("[0-9a-f]{64}",v["proof"]) and type(v["pair"]) is dict
            and len(v["pair"]) == 2 and all(token(k) and token(f) for k,f in v["pair"].items())
            and len(set(v["pair"].values())) == 2, "BO_SOURCE")
    units,pair = v["units"],v["pair"]
    hierarchy.validate(units)
    require(units,"BO_EMPTY")
    attached,faces = defaultdict(list),set()
    for key,u in units.items():
        require(set(u) == _FIELDS and token(u["physical"]) and u["physical"] not in faces
                and integer(u["maximum"],1) and u["level"] in _DOWN,"BO_COUNTER")
        require(u["known"] is True,"UNRESOLVED_BO_ATTACHMENT")
        face,role,level = u["physical"],u["role"],u["level"]
        faces.add(face)
        if key in pair or face in pair.values() or role == "single":
            require(level == "brigade" and role == "single" and pair.get(key) == face
                    and u["side"] == "AX","BO_SINGLE")
        elif level == "battalion":
            require(role in ("line","artillery"),"BO_TYPE")
        else:
            require(role == "hq","BO_HEAD")
        if role == "hq":
            require(u["current"] is None,"BO_HQ_STRENGTH")
        else:
            require(integer(u["current"],1) and u["current"] <= u["maximum"],"BO_STRENGTH")
        for link in (u["attached"],u["assigned"]):
            if link is not None:
                require(units[link].get("role") == "hq","BO_DUPLICATED_CONTENT")
        if u["attached"] is not None:
            attached[u["attached"]].append(key)
    occupied = Counter(u["assigned"] for u in units.values() if u["assigned"] is not None
                       and u["level"] == _DOWN[units[u["assigned"]]["level"]])
    require(all(n <= units[k]["maximum"] for k,n in occupied.items()),"BO_SLOTS")
    return attached


def _rating(u,count,total):
    slots = u["maximum"]
    if u["level"] == "division":
        return count*2 <= slots
    if slots == 2 and count == 1:
        # The explicit two-battalion exception does not mention surplus bodies.
        return None if total > 2 else total < 2
    return 3*count < 2*slots


def assess(v, *, expected):
    """The host supplies slot counts and live attachments after losses or detachments.

    For a composite counter, maximum/current denote strength. For a HQ,
    maximum denotes normal next-echelon slots, excluding extra attachments.
    """
    require(digest(v) == expected,"BO_MANIFEST")
    attached = _check(v)
    units,results = v["units"],{}
    for level in reversed(_DOWN):
        for uid,u in sorted(units.items()):
            if u["level"] != level:
                continue
            counted,pending = [],[]
            if u["role"] == "single":
                shell = False if u["current"] == u["maximum"] else None
            elif level == "battalion":
                factor = 4 if u["role"] == "artillery" else 2
                shell = factor*u["current"] < u["maximum"]
            else:
                direct = sorted(k for k in attached[uid] if units[k]["level"] == _DOWN[level])
                counted = [k for k in direct if results[k]["shell"] is False]
                pending = [k for k in direct if results[k]["shell"] is None]
                possible = {_rating(u,n,len(direct)) for n in
                            range(len(counted),len(counted)+len(pending)+1)}
                shell = possible.pop() if len(possible) == 1 else None
            size = None if shell is None else _DOWN[level] if shell else level
            results[uid] = dict(shell=shell,effective=size,counted=counted,pending=pending)
    return dict(grades=results,unresolved=sorted(k for k,r in results.items() if r["shell"] is None),
                approved=False,manifest=expected)
