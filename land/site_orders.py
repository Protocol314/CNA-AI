"""BK. Private opening position proposals, without force or occupation grants."""
from copy import deepcopy
from hashlib import sha256
import json
import re

from .initial_roster import _SITE, _location
from .kernel import SIDES, canonical, digest, integer, require, token

name = "BK/site-selection-v1"
_CARD = {"physical","side","row","options","reserve","training","sample","holds"}


def _site(k):
    return token(k) and _SITE.fullmatch(k) and not (k[3:] == "34" and int(k[1:3]) % 2 == 0)


def _ids(xs):
    return type(xs) is list and all(map(token,xs)) and len(xs) == len(set(xs))


def distance(k,t):
    require(_site(k) and _site(t) and k[0] == t[0], "BK_SHEET")
    (r,c),(s,d) = [(int(v[1:3]),int(v[3:])) for v in (k,t)]
    dx,dy = abs(r-s),abs(2*(c-d)-r%2+s%2)
    return dx + max(0,dy-dx)//2


def _disk(at, radius, surface):
    require(_site(at) and 1 <= radius <= 33, "BK_RADIUS")
    disk = [k for k in surface if k[0] == at[0] and distance(k,at) <= radius]
    require(len(disk) == 1+3*radius*(radius+1), "UNRESOLVED_BK_RADIUS")
    return disk


def _menu(v, u):
    sites, mode = u["primary"], u["mode"]
    require(_ids(sites) and sites and (_location(sites) == mode or
            mode == "SPLIT" and len(sites) == 1 and _site(sites[0])), "BK_SOURCE")
    choices, partial = set(),False
    for k in sites:
        if _site(k):
            choices.add(k)
        elif k in v["names"]:
            values = v["names"][k]
            choices.update(["BOX/"+k] if values == ["BOX"] else values)
        elif k in v["areas"]:
            choices.update(v["areas"][k])
            partial = True
        elif re.fullmatch("[A-E]",k):
            part = [s for s in v["surface"] if s[0] == k]
            require(part, "UNRESOLVED_BK_REGION")
            choices.update(part)
            partial = True
        elif _site(k[:5]) and re.fullmatch(r"\+[1-9][0-9]*", k[5:]):
            choices.update(_disk(k[:5],int(k[6:]),v["surface"]))
        else:
            raise ValueError("UNRESOLVED_BK_NAME")
    require(choices and all(k in v["surface"] or k.startswith("BOX/") for k in choices),
            "BK_LOCATION")
    return sorted(choices),partial


def _compile(v):
    require(type(v) is dict and set(v) == {"roster","surface","names","areas","split","train","proof"}
            and token(v["proof"]) and re.fullmatch("[0-9a-f]{64}",v["proof"])
            and all(type(v[k]) is dict for k in ("roster","surface","names","areas","split"))
            and not v["names"].keys() & v["areas"].keys(), "BK_HEADER")
    src, surface = v["roster"],v["surface"]
    require(src.get("activated") is False and src.get("strict") == "UNRESOLVED"
            and type(src.get("units")) is dict and src["units"] and type(src.get("rows")) is dict
            and all(_site(k) and s in ("LAND","COAST") for k,s in surface.items()), "BK_SOURCES")
    for k,xs in (v["areas"] | v["names"]).items():
        require(token(k) and _location([k]) == "NAME" and _ids(xs) and xs
                and (k in v["names"] and xs == ["BOX"] or all(s in surface for s in xs)), "BK_INDEX")
    rows,units = src["rows"],src["units"]
    require(_ids(v["train"]) and all(rows.get(r) for r in v["train"])
            and all(token(r) and _ids(ls) and all(uid in units and units[uid]["row"] == r for uid in ls)
                    for r,ls in rows.items()), "BK_ROWS")
    for ls in rows.values():
        require(all(all(units[uid][k] == units[ls[0]][k] for k in ("side","primary"))
                    for uid in ls), "BK_DISAGREEMENT")
    require(set(v["split"]) == {i for i,u in units.items() if u["mode"] == "SPLIT"}, "BK_SPLIT")
    cards = {}
    for uid,u in sorted(units.items()):
        options,sample = _menu(v,u)
        require(uid in rows.get(u["row"], []) and
                ("role" not in u or (u["role"] == "SPLIT") == (u["mode"] == "SPLIT")),
                "BK_MEMBERSHIP")
        reserve = None
        if u["mode"] == "SPLIT":
            data = v["split"][uid]
            require(type(data) is list and len(data) == 4 and integer(data[0],1)
                    and integer(data[3],1) and data[1] != data[2] and options == [data[1]]
                    and u["detached"] == [data[2]] and _site(data[2]) and data[2] in surface
                    and token(u["part"]) and u["part"] in rows and u["row"] != u["part"]
                    and all(units[s]["side"] == u["side"] and units[s]["primary"] == u["detached"]
                            for s in rows[u["part"]]), "BK_PART")
            reserve = dict(at=data[2],companies=data[0],total=data[3],points=None)
        else:
            require(u["part"] is None and u["detached"] == [], "BK_UNLISTED_PART")
        cards[uid] = dict(side=u["side"],physical=u["physical"],row=u["row"],options=options,
                          reserve=reserve,training=u["row"] in v["train"],sample=sample,
                          holds=deepcopy(u["source_holds"]))
    return cards


def _checked(v):
    try:
        return _compile(v)
    except (TypeError, KeyError, IndexError, AttributeError) as e:
        raise ValueError("BK_SCHEMA") from e


def opening(v, *, expected):
    """External commitment covers all map evidence, not just the selected labels."""
    require(digest(v) == expected, "BK_MANIFEST")
    cards = _checked(v)
    state = dict(cards=cards, manifest=expected, seal=digest([expected,cards]), picks={},
                 source=canonical(v).decode("ascii"))
    validate(state)
    return state


def _pending(s, actor):
    for uid,card in sorted(s["cards"].items()):
        if card["side"] == actor and len(card["options"]) > 1 and uid not in s["picks"]:
            return uid
    return None


def validate(s):
    require(type(s) is dict and set(s) == {"manifest","cards","seal","picks","source"}
            and token(s["manifest"]) and re.fullmatch("[0-9a-f]{64}",s["manifest"])
            and type(s["source"]) is str and sha256(s["source"].encode()).hexdigest() == s["manifest"]
            and type(s["cards"]) is dict and s["cards"]
            and s["seal"] == digest([s["manifest"],s["cards"]])
            and type(s["picks"]) is dict and s["picks"].keys() <= s["cards"].keys(),
            "BK_STATE")
    pending, seen = set(),set()
    for uid,c in sorted(s["cards"].items()):
        require(token(uid) and type(c) is dict and set(c) == _CARD and token(c["row"])
                and c["side"] in SIDES and token(c["physical"]) and c["physical"] not in seen
                and _ids(c["options"]) and c["options"] and sorted(c["options"]) == c["options"]
                and all(_site(x) or x.startswith("BOX/") and token(x[4:]) for x in c["options"])
                and type(c["training"]) is bool and type(c["sample"]) is bool and _ids(c["holds"]),
                "BK_CARD")
        seen.add(c["physical"])
        reserve = c["reserve"]
        if reserve is not None:
            require(type(reserve) is dict and set(reserve) == {"at","companies","total","points"}
                    and _site(reserve["at"]) and integer(reserve["companies"],1)
                    and integer(reserve["total"],1) and reserve["points"] is None
                    and len(c["options"]) == 1 and _site(c["options"][0])
                    and reserve["at"] not in c["options"], "BK_COMPANY")
        if uid in s["picks"]:
            require(c["side"] not in pending and len(c["options"]) > 1 and
                    s["picks"][uid] in c["options"], "BK_CHOICE")
        elif len(c["options"]) > 1:
            pending.add(c["side"])


def validate_initial(s):
    require(s["picks"] == {}, "BK_REPLAY_ONLY")
    _verify_source(s)


def _verify_source(s):
    v = json.loads(s["source"])
    require(digest(v) == s["manifest"] and canonical(_checked(v)) == canonical(s["cards"]),
            "BK_COMPILE")


def observe(s, actor):
    return dict(picks={u:k for u,k in s["picks"].items() if s["cards"][u]["side"] == actor},
                next=_pending(s,actor))


def choices(s, actor):
    uid = _pending(s,actor)
    if uid is not None:
        for k in s["cards"][uid]["options"]:
            yield "prefer", [uid,k]


def apply(s, actor, op, args, dice):
    require((op,args) in choices(s,actor), "BK_ORDER")
    s["picks"][args[0]] = args[1]


def status(s):
    return "SELECTING" if any(_pending(s,a) for a in SIDES) else "PROPOSED"


def summary(s):
    """For a live host or verified restoration. Choices require the event history."""
    validate(s)
    _verify_source(s)
    require(status(s) == "PROPOSED", "BK_INCOMPLETE")
    return {uid:dict(main=s["picks"].get(uid,c["options"][0]),
                     **{k:deepcopy(v) for k,v in c.items() if k != "options"})
            for uid,c in s["cards"].items()}
