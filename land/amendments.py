"""AY. Read-only H05 cross-checks. Output contains only aggregate evidence.

Archive authentication is external. Pass the older register to verify parent
hashes, and a previously authenticated anchor to pin the full reviewed set.
No disposition, including a private field change, grants strict approval.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import re

from .kernel import canonical, digest, integer, require, token


_STATES = ("APPLIED_PRIVATE", "SUPPORTED", "SPLIT", "HOLD", "OUT_OF_SCOPE",
           "NO_EDIT", "RETAIN_PROJECTED", "PROFILE_ONLY")


def _hash(value):
    # P1 used literal UTF-8 in candidate identifiers, unlike the session codec.
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode("utf8")).hexdigest()


def _hex(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


def _index(rows, key="id"):
    require(type(rows) is list, "AY_ROWS")
    result = {}
    for row in rows:
        require(type(row) is dict and token(row.get(key)) and row[key] not in result,
                "AY_DUPLICATE_OR_MISSING")
        result[row[key]] = row
    return result


def _members(items, expected):
    require(type(items) is list and all(token(k) for k in items)
            and len(items) == len(expected) and set(items) == expected, "AY_REVERSE")


def _review(row, ruling, disposition, old):
    require(set(row) == {"id","strict","priority","prior","reviewed","applied","status"}
            and row["strict"] == "UNRESOLVED" and row["status"] in _STATES
            and row["applied"] is (row["status"] == "APPLIED_PRIVATE") and _hex(row["prior"])
            and (row["priority"] is None or integer(row["priority"], 1)), "AY_REGISTER")
    if old is not None:
        require(set(old) == set(row) and _hash(old) == row["prior"]
                and old.get("strict") == "UNRESOLVED"
                and _hex(old.get("prior")) and type(old.get("reviewed")) is bool
                and (old.get("priority") is None or integer(old["priority"], 1))
                and (old.get("status") != "PENDING" or old["reviewed"] is False)
                and old.get("applied") is row["applied"] and old.get("priority") == row["priority"]
                and (old.get("status") == row["status"] or
                     old.get("status") == "PENDING" and row["reviewed"] is True),
                "AY_PARENT")
    population = ("PRIVATE_APPLIED" if row["applied"] else
                  "UNAPPROVED" if row["priority"] is not None else "OTHER_DISPOSITION")
    expected = dict(id=row["id"], status=row["status"], priority=row["priority"],
                    population=population, sha256=_hash(row))
    require(canonical(disposition) == canonical(expected), "AY_DISPOSITION")
    require(set(ruling) == {"id","register_hash","versions","dependencies","slots","proposals",
                            "propagate"} and ruling["register_hash"] == expected["sha256"]
            and ruling["propagate"] is False and type(ruling["versions"]) is list,
            "AY_RULING")
    stages = []
    for version in ruling["versions"]:
        require(type(version) is dict and set(version) == {"stage","sha256"}
                and type(version["stage"]) is int and _hex(version["sha256"]), "AY_VERSION")
        stages.append(version["stage"])
    require(stages == sorted(set(stages)) and all(7 <= n <= 11 for n in stages)
            and (not stages if row["priority"] is None else
                 len(stages) >= 2 and stages[0] == 7)
            and row["reviewed"] is (11 in stages)
            and (old is None or old["reviewed"] is (10 in stages)), "AY_REVIEW")
    return stages


def _dependencies(uid, items, rows):
    require(type(items) is list, "AY_EDGES")
    required, seen = 0, set()
    for e in items:
        require(type(e) is dict and set(e) == {"source","target","reference","reviewed_as",
                "propagate","required","applied"} and e.get("source") == uid and token(e.get("target"))
                and e["target"] in rows and e["target"] not in seen and e["target"] != uid,
                "AY_REFERENCE")
        seen.add(e["target"])
        target = rows[e["target"]]
        require(e.get("reference") == _hash(target) and e.get("propagate") is False
                and type(e.get("required")) is bool and e.get("applied") is target.get("applied")
                and e.get("reviewed_as") == target.get("status"), "AY_DEPENDENCY")
        if e["required"]:
            require(not rows[uid]["applied"] and not target["applied"], "AY_REQUIRED")
            required += 1
    return required


def _field(f, rows):
    base = {"id","slot","link","target","before","value","proof","local_applied","strict_approved"}
    scoped = {"face","guard","page","propagate","scope"}
    require(set(f) in (base, base | scoped), "AY_FIELD_SCHEMA")
    require(all(token(v) or (type(v) is list and len(v) == 2
                             and all(type(x) is int for x in v))
                for v in (f["before"], f["value"]))
            and type(f["before"]) is type(f["value"])
            and (f.get("face") is None or token(f["face"])), "AY_FIELD_VALUE")
    require(token(f.get("link")) and f["link"] in rows and _hex(f["slot"])
            and _hex(f.get("proof")) and token(f.get("target"))
            and f.get("strict_approved") is False and f.get("propagate", False) is False
            and "value" in f and "before" in f
            and f.get("local_applied") is (canonical(f["value"]) != canonical(f["before"]))
            and f["local_applied"] is rows[f["link"]]["applied"], "AY_FIELD")
    if "scope" in f:
        require(f.get("propagate") is False and token(f.get("page")) and token(f.get("guard"))
                and token(f["scope"]) and f["slot"] == _hash([f["page"], f["target"]])
                and f["id"] == f["link"] + "/" + f["slot"], "AY_SCOPE")
        if f["scope"] == "UNDIRECTED_EDGE":
            require(f["guard"] == "NO_DIRECTION", "AY_EDGE")


def _proposal(p, rows, rulings, stages):
    require(token(p.get("link")) and p["link"] in rows and not rows[p["link"]]["applied"]
            and p.get("approved") is False and p.get("applied") is False
            and p.get("strict") == "UNRESOLVED" and type(p.get("stage")) is int
            and p["stage"] in stages[p["link"]] and p["stage"] in (9,10,11)
            and token(p.get("before")) and token(p.get("proposed"))
            and p["before"] != p["proposed"], "AY_PROPOSAL")
    base = {"id","stage","link","approved","applied","strict","before","proposed"}
    extra = {9: {"prior","second","source","target","scope"},
             10: {"page","page_hash","field","face","form"},
             11: {"page","page_hash","field"}}
    require(set(p) == base | extra[p["stage"]], "AY_PROPOSAL_SCHEMA")
    if p["stage"] == 9:
        require(all(token(p[k]) for k in ("source", "target", "scope"))
                and type(p["second"]) is str and p["second"].strip(), "AY_PROPOSAL_REVIEW")
        require(p.get("prior") == rulings[p["link"]]["versions"][0]["sha256"]
                and p["id"] == _hash({k:v for k,v in p.items() if k not in ("id","stage")}),
                "AY_PROPOSAL_PRIOR")
    else:
        require(p["stage"] != 10 or token(p["form"]), "AY_PROPOSAL_FORM")
        require(token(p.get("page")) and token(p.get("field")) and _hex(p.get("page_hash"))
                and p["id"] == _hash([p["page"],p["field"]]), "AY_PROPOSAL_ID")
        if p.get("face") is not None:
            face = p["face"]
            require(type(face) is dict and set(face) == {"id","status","subject"}
                    and all(token(v) for v in face.values()), "AY_FACE")


def audit(register, rulings, fields, proposals, final, dispositions, *, prior=None, anchor=None):
    """Validate closed R12/R13 populations without exposing their identifiers."""
    reg, decisions, last, groups = map(_index, (register, rulings, final, dispositions))
    previous = _index(prior) if prior is not None else None
    require(reg and reg.keys() == decisions.keys() == groups.keys()
            and canonical(reg) == canonical(last)
            and (previous is None or previous.keys() == reg.keys()), "AY_COVERAGE")
    stages, required, dependencies = {}, 0, 0
    for uid, row in reg.items():
        d = decisions[uid]
        stages[uid] = _review(row, d, groups[uid], previous[uid] if previous else None)
        required += _dependencies(uid, d["dependencies"], reg)
        dependencies += len(d["dependencies"])
    slots, changes = _index(fields, "slot"), _index(proposals)
    require(not (slots.keys() & changes.keys()) and not (_index(fields).keys() & changes.keys()),
            "AY_COLLISION")
    linked, suggested, applied = defaultdict(set), defaultdict(set), set()
    for slot, field in slots.items():
        _field(field, reg)
        linked[field["link"]].add(slot)
        if field["local_applied"]:
            applied.add(field["link"])
    require(applied == {k for k,v in reg.items() if v["applied"]}, "AY_APPLIED")
    for key, proposal in changes.items():
        _proposal(proposal, reg, decisions, stages)
        suggested[proposal["link"]].add(key)
    for uid, d in decisions.items():
        _members(d["slots"], linked[uid])
        _members(d["proposals"], suggested[uid])
    actual = digest([reg, decisions, slots, changes, last, groups])
    require(anchor is None or anchor == actual, "AY_ANCHOR")
    counts = Counter(v["population"] for v in groups.values())
    changed = sum(f["local_applied"] for f in fields)
    return dict(references=len(reg), applied_links=len(applied), applied_fields=changed,
                preserved_fields=len(fields)-changed, proposals=len(changes),
                unapproved=counts["UNAPPROVED"], other=counts["OTHER_DISPOSITION"],
                required=required, dependencies=dependencies, prior_checked=previous is not None,
                strict="UNRESOLVED", anchor=actual)
