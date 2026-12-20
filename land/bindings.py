"""BL. Reconcile claims without promoting a schedule or moving physical pieces."""
from fractions import Fraction
import re

from .kernel import SIDES, digest, integer, require, token
from .schedule import _date, _ids


def classify(r):
    """A spelling correction, a row-local match, or a retained identity hold."""
    require(type(r) is dict and set(r) == {"uid","face","table","at","side","mention",
            "physical","printed","basis","scheduled","distinct"}
            and all(token(r[k]) for k in ("uid","face","table"))
            and r["side"] in SIDES and type(r["physical"]) is list and len(r["physical"]) == 3
            and all(integer(n,1) for n in r["physical"]), "BL_IDENTITY")
    _date(r["at"])
    _date(r["scheduled"])
    require(r["at"] == r["scheduled"] and type(r["printed"]) is list and len(r["printed"]) == 5,
            "BL_TIMING")
    name,abbr,face,schedule,note = r["printed"]
    require(all(integer(i,1) for i in (name,abbr,face)) and (schedule is None or integer(schedule,1))
            and type(note) is bool and type(r["distinct"]) is list, "BL_SIGNS")
    basis = r["basis"]
    scope = "LOCAL"
    if basis == "MISPRINT_FOOTNOTE":
        require(note and name == abbr == schedule != face, "BL_FOOTNOTE")
        scope = "SPELLING"
    elif basis == "CONFLICTING_ORDINAL":
        require(not note and name == abbr != face and schedule is None, "BL_ORDINAL")
        scope = "PARENT_ONLY"
    elif basis == "ABBREVIATION_WITHIN_PARENT":
        require(not note and name != abbr == face == schedule, "BL_ABBR")
    elif basis == "PARENT_LEVEL_AND_TIME":
        require(not note and name == abbr != face == schedule and r["distinct"], "BL_PARENT")
        ids = set()
        for q in r["distinct"]:
            require(type(q) is dict and set(q) == {"uid","at","other_arm"} and token(q["uid"])
                    and q["uid"] != r["uid"] and q["uid"] not in ids and q["other_arm"] is True
                    and q["at"] != r["at"], "BL_COLLISION")
            _date(q["at"])
            ids.add(q["uid"])
    else:
        raise ValueError("BL_BASIS")
    require(not r["distinct"] or basis == "PARENT_LEVEL_AND_TIME", "BL_COLLISION")
    require(token(r["mention"]) if scope == "LOCAL" else r["mention"] is None, "BL_REFERENCE")
    return dict(scope=scope, face=r["face"], table=r["table"], side=r["side"],
                at=None if scope == "PARENT_ONLY" else r["at"][:], basis=basis,
                approved=False)


def directive(g):
    """A set has no positional bijection between its mentions and physical members."""
    require(type(g) is dict and set(g) == {"id","side","kind","at","parent","mentions","refs",
            "event","count","omit","issued"} and g["issued"] is False and g["side"] in SIDES
            and all(token(g[k]) for k in ("id","event","parent")), "BL_GROUP")
    _date(g["at"])
    refs, mentions, omit = (_ids(g[k]) for k in ("refs","mentions","omit"))
    kind,n = g["kind"],g["count"]
    require(mentions and g["id"] not in refs | omit and not refs & omit
            and (kind not in ("CHOICE","RELATION","SCOPE") or g["side"] == "CW")
            and (kind == "EXCLUDE_SET" or not omit)
            and (kind == "CHOICE" or n is None), "BL_OVERLAP")
    result = dict(kind=kind, event=g["event"], at=g["at"][:], side=g["side"], parent=g["parent"],
                  add=[], omit=[], required=[], count=n)
    if kind in ("SET","EXCLUDE_SET"):
        require(len(refs) == len(mentions), "BL_SET")
        if kind == "SET":
            result["add"] = sorted(refs)
        else:
            result["omit"] = sorted(refs | omit)
    elif kind == "SCOPE":
        require(len(mentions) == 1 and refs, "BL_ASSIGNMENTS")
    elif kind == "RELATION":
        require(len(mentions) == len(refs) == 1, "BL_RELATION")
        result["required"] = sorted(refs)
    elif kind == "CHOICE":
        require(integer(n,1) and n == len(mentions) and not refs, "BL_QUOTA")
    else:
        raise ValueError("BL_UNKNOWN")
    return result


def bind(v, *, expected):
    require(digest(v) == expected and type(v) is dict and set(v) == {"proof","pending","issues","groups"}
            and token(v["proof"]) and re.fullmatch("[0-9a-f]{64}",v["proof"])
            and type(v["issues"]) is list and type(v["groups"]) is list, "BL_INPUT")
    aliases,targets,claims = {},{},{}
    faces,positions = set(),set()
    for r in v["issues"]:
        resolution = classify(r)
        uid,f,pos = r["uid"],r["face"],tuple(r["physical"])
        require(uid not in aliases and f not in faces and pos not in positions
                and r["mention"] not in claims, "BL_REUSED")
        faces.add(f)
        positions.add(pos)
        aliases[uid] = resolution
        if r["mention"] is not None:
            claims[r["mention"]] = uid
    events,seen,quotas = {},{},set()
    for g in v["groups"]:
        item = directive(g)
        require(g["id"] not in targets and g["id"] not in aliases
                and not set(g["mentions"]) & claims.keys(), "BL_DUPLICATE")
        targets[g["id"]] = item
        claims.update({m:g["id"] for m in g["mentions"]})
        key = g["event"]
        context = [g["side"],g["parent"],g["at"],g["kind"] in ("SET","EXCLUDE_SET")]
        if g["kind"] == "CHOICE":
            require(key not in quotas,"BL_DUPLICATE_QUOTA")
            quotas.add(key)
        occupied = seen.setdefault(key,set())
        current = set(g["refs"]+g["omit"])
        require(events.setdefault(key,context) == context and not occupied & current
                and all(aliases[k]["side"] == g["side"] for k in current & aliases.keys()),
                "BL_INCOMPATIBLE")
        occupied.update(current)
    require(all(not group & targets.keys() for group in seen.values()), "BL_NOT_A_MEMBER")
    require(_ids(v["pending"]) == claims.keys(), "BL_INCOMPLETE")
    return dict(aliases=aliases, directives=targets, mentions=claims, events=[], activated=False,
                proof=expected)


def _current(g,kind,at,roster):
    _date(at)
    d = directive(g)
    require(d["kind"] == kind and at == d["at"] and type(roster) is dict, "BL_CHECKPOINT")
    physical = set()
    for uid,u in roster.items():
        require(token(uid) and type(u) is dict and u.get("side") in SIDES
                and type(u.get("active")) is bool and u.keys() <=
                {"side","active","assigned","strength","full","kind","size","committed","physical"},
                "BL_UNIT")
        face = u.get("physical",uid)
        require(token(face) and face not in physical, "BL_PHYSICAL")
        physical.add(face)
        if u["side"] == d["side"] and u["active"]:
            yield uid,u


def assigned(g, roster, *, at):
    """The caller supplies a complete authenticated snapshot of current assignments."""
    actual,links = [],{}
    for uid,u in _current(g,"SCOPE",at,roster):
        require(u.get("assigned") == "" or token(u.get("assigned")), "UNRESOLVED_BL_ASSIGNMENT")
        parent = u["assigned"]
        require(parent != uid and (parent not in roster or type(roster[parent]) is dict
                and roster[parent].get("side") == u["side"]), "BL_PARENT_SIDE")
        links[uid] = parent
        if u["assigned"] == g["parent"]:
            actual.append(uid)
    checked = set()
    for uid in links:
        path = set()
        while uid in links and uid not in checked:
            require(uid not in path, "BL_ASSIGNMENT_CYCLE")
            path.add(uid)
            uid = links[uid]
        checked.update(path)
    return sorted(actual)


def nominate(g, roster, selection, *, at):
    """Check a host's nomination. No strength, status or replacement is written."""
    candidates = {}
    for uid,u in _current(g,"CHOICE",at,roster):
        require(token(u.get("kind")) and token(u.get("size")) and type(u.get("committed")) is bool,
                "BL_CLASS")
        if u["committed"] or u["kind"] != "infantry" or u["size"] != "battalion":
            continue
        require(integer(u.get("strength"),1) and integer(u.get("full"),1)
                and u["strength"] <= u["full"], "BL_STRENGTH")
        candidates[uid] = (u["strength"],Fraction(u["strength"],u["full"]))
    chosen = _ids(selection)
    require(chosen <= candidates.keys() and len(chosen) == g["count"], "BL_SELECTION")
    ready = {k for k,(_,pct) in candidates.items() if pct >= Fraction(3,4)}
    short = chosen-ready
    require(not short or ready <= chosen, "BL_PREFERENCE")
    if short:
        pool = candidates.keys()-ready
        n = len(short)
        limits = [sorted((candidates[k][i] for k in pool),reverse=True)[n-1] for i in (0,1)]
        allowed = {k for k in pool if all(candidates[k][i] >= limits[i] for i in (0,1))}
        required = {k for k in pool if any(candidates[k][i] > limits[i] for i in (0,1))}
        require(required <= allowed and len(required) <= n <= len(allowed),
                "UNRESOLVED_BL_PRIORITY")
        require(required <= short <= allowed, "BL_RANK")
    return dict(selected=sorted(chosen),short=sorted(short))
