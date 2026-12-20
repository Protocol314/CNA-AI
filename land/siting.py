"""BH. Bind explicit initial evidence to non-playable location candidates.

The host must obtain the input commitment from an independent review.
A parent location is usable only for the listed children. Attachments,
exceptions and detachments are not arrivals and never duplicate a counter.
"""
from collections import Counter

from .initial_roster import _SITE, _location
from .kernel import SIDES, digest, require, token


def _cities(rows, surface, cities, patches):
    require(type(patches) is list and type(cities) is list and type(surface) is dict
            and all(token(c) and _SITE.fullmatch(c) for c in cities)
            and len(set(cities)) == len(cities),"BH_MAP")
    out = {}
    for item in patches:
        require(type(item) is dict and item.keys() == {"row","printed","mapped"},"BH_PATCH")
        r,a,b = (item[k] for k in ("row","printed","mapped"))
        require(r in rows and r not in out and rows[r]["sites"] == [a] and _SITE.fullmatch(a)
                and surface.get(a) == "HOLD" and b in cities and b != a and a[1:] == b[1:]
                and surface.get(b) in ("LAND","COAST"),"BH_CITY")
        out[r] = b
    return out


def _ids(items):
    return type(items) is list and all(map(token,items)) and len(items) == len(set(items))


def _source(uid,person,claim,people,rows,exceptions):
    require(type(claim) is dict and claim.keys() == {"kind","row","host","part"},"BH_CLAIM")
    role,rid,host,part = (claim[k] for k in ("kind","row","host","part"))
    require(rid in rows and token(host) and host != uid and
            (role == "CORRECTION") == (uid in exceptions) and
            (role == "ATTACHED") == bool(person["attachments"]),"BH_BASIS")
    row = rows[rid]
    require(row["side"] == person["side"] and uid not in row["excluded"]
            and uid not in row["direct"] and rid not in person["exclusions"],"BH_EXCLUDED")
    if role in ("MEMBER","SPLIT"):
        require(host in row["direct"] and host in people and people[host]["rows"] == [rid]
                and person["table"] == people[host]["table"],"BH_PARENT")
    elif role == "ATTACHED":
        require(person["attachments"] == [rid] and uid in row["attached"]
                and host in row["groups"]+row["special"]+row["direct"],"BH_ATTACHMENT")
    else:
        require(role in ("GARRISON","CORRECTION") and host in row["special"]
                and (role != "CORRECTION" or exceptions[uid] == host),"BH_SPECIAL")
    if role == "SPLIT":
        require(part in rows and part != rid and rows[part]["side"] == person["side"]
                and uid not in rows[part]["excluded"] and rows[part]["groups"],"BH_DETACHED")
    else:
        require(part is None,"BH_WHOLE")
    return rid,role,host,part


def _resolve(data):
    require(type(data) is dict and data.keys() == {"roster","links","exceptions","surface",
            "cities","corrections"},"BH_INPUT")
    view,claims,exceptions = (data[k] for k in ("roster","links","exceptions"))
    people,rows = view["people"],view["rows"]
    require(view["strict"] == "UNRESOLVED" and view["approved"] is False and type(rows) is dict
            and rows and type(people) is dict and people and type(claims) is dict
            and type(exceptions) is dict and exceptions.keys() <= claims.keys(),"BH_SCOPE")
    require(claims.keys() == {k for k,p in people.items() if not p["rows"]},"BH_POPULATION")
    patch = _cities(rows,data["surface"],data["cities"],data["corrections"])
    forward = {k:[] for k in rows}
    previous = {k:[] for k in rows}
    units,seen,lines = {},set(),set()
    for rid,r in rows.items():
        require(token(rid) and r["side"] in SIDES and _location(r["sites"])
                and all(_ids(r[k]) for k in
                        ("people","excluded","attached","groups","special","direct")),"BH_ROW")
        require(set(r["direct"]) <= set(r["people"]),"BH_DIRECT")
        require(all(k in people and rid in people[k]["attachments"] for k in r["attached"]),
                "BH_GUEST")

    def sites(rid):
        return [patch[rid]] if rid in patch else sorted(rows[rid]["sites"])

    for uid,p in sorted(people.items()):
        physical = p["physical"]
        require(token(uid) and token(physical) and physical not in seen and token(p["oa"])
                and p["oa"] not in lines and token(p["table"]) and p["activated"] is False
                and all(_ids(p[k]) for k in ("rows","sites","attachments","exclusions"))
                and _ids(p.get("hold",[])),
                "BH_PHYSICAL")
        seen.add(physical)
        lines.add(p["oa"])
        require(sorted(p["attachments"]) == sorted(k for k,r in rows.items() if uid in r["attached"])
                and sorted(p["exclusions"]) == sorted(k for k,r in rows.items() if uid in r["excluded"]),
                "BH_ROLES")
        if uid in claims:
            require(p["sites"] == [],"BH_STALE")
            rid,role,host,part = _source(uid,p,claims[uid],people,rows,exceptions)
        else:
            require(len(p["rows"]) == 1 and not p["attachments"],"UNRESOLVED_BH_MULTIPLE")
            rid, = p["rows"]
            require(p["sites"] == sorted(rows[rid]["sites"]),"BH_PRIOR_LOCATION")
            previous[rid].append(uid)
            role,host,part = "PRIOR",None,None
        r = rows[rid]
        require(r["side"] == p["side"] and uid not in r["excluded"],"BH_UNIT")
        forward[rid].append(uid)
        primary = sites(rid)
        missing = any(data["surface"].get(v) == "HOLD" for v in primary+(sites(part) if part else []))
        units[uid] = dict(side=p["side"],physical=physical,row=rid,role=role,host=host,
                          mode="HOLD" if missing else "SPLIT" if part else _location(primary),
                          source_holds=sorted(p.get("hold",[])),primary=primary,
                          printed=sorted(r["sites"]),part=part,detached=sites(part) if part else [])
    require(all(previous[k] == sorted(r["people"]) for k,r in rows.items()),"BH_REVERSE")
    return dict(units=units,rows=forward,corrected=patch,strict="UNRESOLVED",activated=False,
                links=dict(Counter(units[u]["role"] for u in claims)),
                modes=dict(Counter(units[u]["mode"] for u in claims)))


def resolve(data,*,expected):
    """Return a new review. No phases, events or unit strengths are changed."""
    require(digest(data) == expected,"BH_MANIFEST")
    try:
        return _resolve(data) | {"evidence":expected}
    except (TypeError,KeyError,IndexError,AttributeError) as exc:
        raise ValueError("BH_SCHEMA") from exc
