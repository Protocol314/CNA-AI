"""BR. Host-only normal scoring comparison after automatic outcomes are excluded."""
from collections import defaultdict
from copy import deepcopy
import re

from . import engine, service, victory
from .calendar import _date
from .kernel import SIDES, digest, require, token
from .schedule import _ids


def scheduled(bundle, *, expected):
    """Recover mandatory absences from the authenticated service trial."""
    game = engine.restore(bundle,expected=expected)
    require(bundle["domain"] == service.name,"BR_DOMAIN")
    s = game.state
    require(s["phase"] == "REVIEWED","BR_INCOMPLETE")
    v = s["source"]
    roster = {k:dict(first=u["first"],physical=u["faces"])
              for k,u in v["units"].items() if not u["hold"]}
    result,open_keys = [],{}
    for e,r in zip(v["events"],s["log"],strict=True):
        for k in r["departed"]+r["lost"]:
            entry = dict(id=k,event=r["id"],start=e["at"],back=None,lost=k in r["lost"])
            require(k not in open_keys and k in roster,"BR_SOURCE")
            result.append(entry)
            open_keys[k] = entry
        for k,key in r["returned"].items():
            entry = open_keys.pop(k)
            require(entry["event"] == key and not entry["lost"],"BR_WRONG_SOURCE")
            entry["back"] = e["at"]
    require(open_keys.keys() == s["away"].keys() | s["lost"].keys(),"BR_BALANCE")
    return roster,result


def _roster(v):
    roster = v["roster"]
    require(type(roster) is dict,"BR_ROSTER")
    faces = set()
    for uid,u in roster.items():
        require(token(uid) and type(u) is dict and set(u) == {"first","physical"} and _date(u["first"]),
                "BR_COUNTER")
        ids = _ids(u["physical"])
        require(ids and not ids & faces,"BR_ALIAS")
        faces.update(ids)
        require(uid not in v["units"] or v["units"][uid]["side"] == "CW","BR_IDENTITY")
    return roster


def _join(v,orders):
    """Check closed intervals at OS boundaries before subtracting any score."""
    roster = _roster(v)
    per_unit,keys,events = defaultdict(list),set(),{}
    for row in v["mandatory"]:
        victory._keys(row,"id event start back lost")
        key,uid = row["event"],row["id"]
        require(token(key) and token(uid) and (key,uid) not in keys and type(row["lost"]) is bool
                and _date(row["start"]) and (row["back"] is None or not row["lost"] and
                _date(row["back"]) and row["back"] > row["start"])
                and events.setdefault(key,row["start"]) == row["start"],"BR_RECEIPT")
        keys.add((key,uid))
        per_unit[uid].append((row["start"],row["back"],True))
    for row in orders:
        per_unit[row["id"]].append((row["start"],row["back"],False))
    for uid,records in per_unit.items():
        end,cooldown = None,None
        for i,(at,back,mandatory) in enumerate(sorted(records,key=lambda r:r[0])):
            require(uid in roster and roster[uid]["first"] <= at and (not i or end and at > end),
                    "BR_OVERLAP")
            if mandatory and cooldown:
                try:
                    victory._elapsed(v["calendar"],cooldown,at,v["config"]["rules"]["months"])
                except ValueError as error:
                    require(str(error) == "BB_COOLDOWN","BR_MONTHS")
                    raise ValueError("UNRESOLVED_BR_COOLDOWN") from error
            if not mandatory:
                cooldown = back
            end = back
        require(end or uid not in v["units"],"BR_ABSENT")


def grade(c,totals):
    """D16 for positive points, explicit D17 preview for known nonpositive totals."""
    require(type(totals) is dict and totals.keys() == set(SIDES)
            and all(type(n) is int for n in totals.values()),"BR_MISSING")
    victory._settings(c)
    if min(totals.values()) > 0:
        winner,level = victory._grade(c,dict(total_half=totals))
        return dict(basis="D16",winner=winner,level=level)
    winner = next((k for k in SIDES if totals[k] > 0),None)
    return dict(basis="D17",winner=winner,level="SMASHING" if winner else "DRAW")


def _credits(c,dates,orders):
    earned,returns = {},0
    price,cap,penalty = c["rules"]["half"]
    for row in orders:
        start,back = row["start"],row["back"]
        left = victory._ordinal(start)
        right = victory._ordinal(back) if back else len(dates)*3
        weeks = [(right-left)//3,max(0,right//3-(left+2)//3)]
        pair = earned.setdefault(row["id"],[0,0])
        for i,w in enumerate(weeks):
            pair[i] = min(cap,pair[i]+w*price)
        returns += int(back is not None)
    values = [sum(p[i] for p in earned.values())-returns*penalty for i in (0,1)]
    return earned,returns,values


def project(v, *, expected, policy):
    require(digest(v) == expected and type(v) is dict and set(v) == {"proof","config","calendar",
            "roster","mandatory","orders","units","production","complete"} and token(v["proof"])
            and v["complete"] is True
            and re.fullmatch("[0-9a-f]{64}",v["proof"]) and policy in ("ELAPSED","WHOLE","COMMON")
            and type(v["mandatory"]) is list and type(v["orders"]) is list
            and all(type(r) is dict and "scheduled" not in r for r in v["orders"]),"BR_SOURCE")
    c = v["config"]
    victory._roster(c,v["units"])
    dates = v["calendar"]
    victory._calendar(dates)
    require(dates and all(w <= 4 for m,w in dates),"BR_CALENDAR")
    orders = [dict(row,scheduled=False) for row in v["orders"]]
    ledger = dict(calendar=dates,withdrawals=orders,complete=v["complete"],replacements=v["production"])
    elapsed = victory._tally(c,v["units"],ledger)
    require({r[0] for r in v["production"].values()} == set(SIDES),"BR_MISSING_PRODUCTION")
    _join(v,orders)
    earned,returns,values = _credits(c,dates,orders)
    require(elapsed["withdrawal_half"] == values[0],"BR_MISMATCH")
    whole = deepcopy(elapsed)
    whole["withdrawal_half"] = values[1]
    whole["total_half"]["CW"] += values[1]-values[0]
    for case in (whole,elapsed):
        case.update(grade(c,case["total_half"]))
    common = elapsed if elapsed == whole and elapsed["basis"] == "D16" else None
    selected = {"ELAPSED":elapsed,"WHOLE":whole,"COMMON":common}[policy]
    return dict(whole=whole,elapsed=elapsed,common=deepcopy(common),selected=deepcopy(selected),
                policy=policy,earned=earned,returns=returns,approved=False,manifest=expected)
