"""Reference identities and provenance for a single scan family. No game state."""
from collections import Counter
import re

from lineage import exact, digest
from schedules import date
from timeline import Moment
from provenance import LAND, AIR, AX, CW

PROFILES = ("SPI79", "SPI79_SEP_REVIEW")
SLOTS = {
    "A0": ("loc", AIR, [31]*4), "A1": ("oa", AX, [6,6,7,10]),
    "A2": ("oa", AX, [10,9,7,8,9]), "A3": ("gt", AX, [2]*5),
    "C0": ("loc", AIR, [31]*5), "C1": ("oa", CW, [6,6,6,18,18]),
    "C2": ("oa", CW, [6,6,18,18,14,14,15,8]), "C3": ("gt", CW, [3]*6),
    "C4": ("gt", CW, [3]*9), "C5": ("gt", CW, [4]*7), "C6": ("exception", CW, [3,3,3,4,3,3]),
    "D0": ("gt", None, [2,2,2,3,3]), "D1": ("oa", None, [19,19,19,10]),
    "D2": ("context", None, [9,10,41,41]),
}
MULTI = {"D0": [AX]*3+[CW]*2, "D1": [AX]*3+[CW], "D2": [LAND,LAND,AIR,AIR]}
LOC = r"[A-E](?:0[1-9]|[1-5][0-9]|60)(?:0[1-9]|[12][0-9]|3[0-4])"


def stable(side, slot):
    if side not in ("AX", "CW") or type(slot) is not str or not re.fullmatch(r"[A-Za-z0-9._-]{1,48}", slot):
        raise ValueError("ID")
    # Source slots survive a change to a date, spelling or reading. They are never reused.
    return "ref79-"+side+"-"+digest(["R3/oob/v1", side, slot])[:20]


def normal(value, kind):
    return date(value, kind)


def valid_time(at):
    if type(at) is not list or len(at) != 2:
        raise ValueError("TIME")
    Moment(*at, 0)


def decide(edition, oa, scheduled, identified, *, direct=False):
    if (edition not in PROFILES or identified is not True or direct is not False
            or oa is None or scheduled is None):
        return None
    valid_time(oa)
    valid_time(scheduled)
    return scheduled.copy()


def check_history(ops):
    state, last = "UNSEEN", [0,0]
    for kind, at in ops:
        valid_time(at)
        if at <= last:
            raise ValueError("ORDER")
        if kind in ("arrive", "initial") and state == "UNSEEN":
            if kind == "initial" and at != [1,1]:
                raise ValueError("INITIAL")
            state = "ACTIVE"
        elif kind == "withdraw" and state == "ACTIVE":
            state = "WITHDRAWN"
        elif kind == "return" and state == "WITHDRAWN":
            state = "ACTIVE"
        else:
            raise ValueError("LIFETIME")
        last = at
    return state


def validate_cell(v, role, index):
    if type(v) is not str or not 1 <= len(v) <= 16:
        raise ValueError("CELL")
    if v in ("?", "NONE"):
        return
    if role == "loc":
        choices = v.split("|")
        if (not 1 <= len(choices) <= 2 or len(set(choices)) != len(choices)
                or not all(re.fullmatch(LOC, item) for item in choices)):
            raise ValueError("LOCATION")
    elif role == "oa":
        if v != "D":
            normal(v, "OA")
    elif role == "gt":
        normal(v, "GT")
    elif role == "exception":
        if v not in ("EXCLUDED", "NOT_LISTED"):
            raise ValueError("EXCEPTION")
    elif v not in (("SCHEDULE", "OA") if index < 2 else ("60", "61")):
        raise ValueError("CONTEXT")


def observations(first, second, pins):
    for reader, who in ((first, "R"), (second, "O")):
        if reader["reader"] != who or reader["hashes"] != {k:pins[k] for k in (AX,CW,LAND,AIR)}:
            raise ValueError("IDENTITY_SOURCE")
        exact(reader["rows"], SLOTS)
    out = {}
    for k, (role, source, pages) in SLOTS.items():
        a, b = first["rows"][k], second["rows"][k]
        if any(type(r) is not list or len(r) != len(pages) for r in (a,b)):
            raise ValueError("SHAPE")
        for i,(x,y,page) in enumerate(zip(a,b,pages)):
            validate_cell(x,role,i)
            validate_cell(y,role,i)
            out[f"{k}.{i}"] = {"source_id": source or MULTI[k][i], "pdf_page": page,
                              "role": role, "R": x, "O": y,
                              "value": x if x == y and x not in ("?", "NONE") else None}
    return out


def dates(values, old, editions):
    if ([values["D2."+str(i)] for i in range(4)] != ["SCHEDULE","SCHEDULE","60","61"]
            or any(code not in editions[k] for k,code in
                   [(LAND,"214P11"),(AIR,"214P12"),(AX,"214P63"),(CW,"214P64"),
                    ("errata-1979-09","1979-09")])):
        raise ValueError("EDITION")
    pairs = [("AX3.1","AX4.1"),("AX3.2","AX4.2"),("AX3.3","AX4.3"),("CW1.4","CW3.1")]
    conflicts = [x["refs"] for x in old["checks"] if x["status"] == "DATE_CONFLICT"]
    if conflicts != [list(x) for x in pairs]:
        raise ValueError("CONFLICT_SET")
    result = []
    for i,(oa,gt) in enumerate(pairs):
        k,l = f"D1.{i}",f"D0.{i}"
        a,b = normal(values[oa],"OA"),normal(values[gt],"GT")
        identified = (values[k] == values[oa] and values[l] == values[gt] and a != b)
        if i == 3:
            identified = (identified and values["D0.4"] == values["CW3.0"] and
                          normal(values["CW3.0"],"GT") == a)
        picks = {edition:decide(edition,a,b,identified) for edition in PROFILES}
        result.append({"entity":stable("AX",oa) if i < 3 else stable("CW",gt),
                       "refs":[oa,gt,k,l], "oa":a, "schedule":b, "by_profile":picks,
                       "rule":"D05-R3", "authority":"PROJECT", "strict":"UNRESOLVED",
                       "scope":"DIRECT" if i < 3 else "FORMATION_ONLY",
                       "status":("SCHEDULE_FIRST" if i < 3 else "FORMATION_ONLY")
                       if identified else "IDENTITY_HOLD"})
    return result


def index(first, second, old, pins, editions):
    scanned = observations(first, second, pins)
    v = {k:r["value"] for k,r in scanned.items()}
    # R2 is verified byte-for-byte in lineage.sources. Its slot IDs and the
    # R3 grammar have disjoint names. No reader supplies an entity or event ID.
    if old["A"] != old["B"] or old["disputed"]:
        raise ValueError("PREVIOUS_DATA")
    for group, row in old["A"].items():
        for i, x in enumerate(row):
            k = group+"."+str(i)
            if k in v:
                raise ValueError("REF_COLLISION")
            v[k] = x
    choices = dates(v, old, editions)
    decisions = {r["refs"][0]: r for r in choices}
    entities, events, holds = {}, [], []
    markers = {k:row for k,row in v.items() if k.startswith(("CW7.","CW8."))}

    def register(slot, *, loc=None, match=None, origin="oa", conditional=False):
        side = "AX" if slot.startswith("A") else "CW"
        uid = stable(side, slot)
        if uid in entities or slot in (e["slot"] for e in entities.values()):
            raise ValueError("DUPLICATE_ID")
        options = []
        if loc and v[loc] not in (None,"NONE","DETACHED"):
            options = v[loc].split("|")
        item = {"id":uid,"side":side,"slot":slot,"location_options":options,
                "level":"FORMATION_REFERENCE" if slot in FORMATIONS else "NAMED_REFERENCE",
                "propagates_to_components":False,
                "status":"CONDITIONAL" if conditional else "REFERENCE",
                "component_id":None,"refs":[k for k in [slot,loc,match] if k]}
        entities[uid] = item
        value = v[slot]
        if value is None or (loc and not options) or (match and v[match] is None):
            item["status"] = "HOLD"
            holds.append({"entity":uid,"ref":slot,"reason":"MISSING_DATA"})
            return uid
        if origin == "gt":
            when, kind, basis = normal(value,"GT"),"arrive","NAMED_SCHEDULE"
        elif value == "D":
            when, kind, basis = [1,1],"initial","OPENING_PAIR" if loc else "OA_DEPLOYED"
        else:
            when, kind, basis = normal(value,"OA"),"arrive","OA_ONLY"
        if loc and kind != "initial":
            raise ValueError("INCONSISTENT_OPENING")
        if match:
            other = normal(v[match],"GT")
            if slot in decisions:
                decision = decisions[slot]
                if decision["status"] != "SCHEDULE_FIRST" or match != decision["refs"][1]:
                    item["status"] = "HOLD"
                    holds.append({"entity":uid,"ref":slot,"reason":"IDENTITY_HOLD"})
                    return uid
                item["refs"].extend(decision["refs"][2:])
                when, basis = decision["by_profile"]["SPI79"],"D05-R3"
            elif other != when:
                item["status"] = "HOLD"
                holds.append({"entity":uid,"ref":slot,"reason":"DATE_CONFLICT"})
                return uid
            else:
                basis = "R2_D08" if conditional else "OA_AND_SCHEDULE"
        events.append({"entity":uid,"kind":kind,"at":when,"basis":basis,"refs":item["refs"]})
        return uid

    def follow(uid, kind, ref, *, requires_withdrawal=False, d08=False):
        if entities[uid]["status"] == "HOLD" or v[ref] is None or requires_withdrawal:
            holds.append({"entity":uid,"ref":ref,"kind":kind,
                          "reason":"NO_EXPLICIT_PREVIOUS_WD" if requires_withdrawal else "MISSING_DATA"})
            return
        when = normal(v[ref],"GT")
        refs = [ref]
        if d08:
            if entities[uid]["status"] != "CONDITIONAL":
                raise ValueError("SUPPLEMENT")
            refs.append("SEP-006-1")
        else:
            tag = ("WD@" if kind=="withdraw" else "RTN@")+v[ref]
            marker, = (k for k, token in markers.items() if token == tag)
            refs.append(marker)
        events.append({"entity":uid,"kind":kind,"at":when,
                       "basis":"R2_D08" if d08 else "NAMED_MARKER","refs":refs})

    # A heading/HQ row can corroborate the named formation, never all of its
    # constituent pieces. These keys do not represent a physical counter.
    FORMATIONS = {"AX1.0","AX1.1","AX1.2","A1.1","A1.2","A1.3",
                  "A2.0","A2.1","A2.2","A2.3","A2.4","CW1.0","CW1.1","CW1.2",
                  "CW1.3","CW1.6","CW3.1","CW3.0","C1.3","C1.4","C2.0","C2.1",
                  "C2.2","C2.3","C2.4","C2.5","C2.6","C3.5"}
    # Only explicit intersections of source rows. No generative fan-out from a parent.
    for i in range(2):
        register(f"AX1.{i}", loc=f"AX0.{i}")
    register("AX1.2",match="AX2.0")
    for i in range(6):
        register(f"AX3.{i}",match=f"AX4.{i}")
    for i in range(4):
        register(f"A1.{i}",loc=f"A0.{i}")
    for i in range(5):
        register(f"A2.{i}",match=f"A3.{i}")
    holds.append({"entity":stable("AX","AX3.0"),"ref":"AX3.6","reason":"REPLACEMENT_NOT_ARRIVAL"})

    register("CW1.0",loc="CW0.0")
    sub = register("CW1.1",loc="CW0.1")
    follow(sub,"withdraw","CW2.4")
    follow(sub,"return","CW2.5")
    detached = register("CW1.2",match="CW2.0")
    follow(detached,"withdraw","CW2.1")
    follow(detached,"return","CW2.2")
    follow(detached,"withdraw","CW4.1")
    follow(register("CW1.3"),"withdraw","CW2.3")
    # The schedule names the formation. The OA observation names its headquarters.
    # No second arrival and no inference about individual members or HQ timing.
    if decisions["CW1.4"]["status"] != "FORMATION_ONLY":
        raise ValueError("FORMATION_IDENTITY")
    group22 = register("CW3.1", origin="gt")
    holds.append({"entity":group22, "ref":"CW1.4", "reason":"HQ_DATE_NOT_INFERRED"})
    guard = register("CW3.0",origin="gt")
    follow(guard,"withdraw","C5.6")
    if not all(p["status"] == "CANDIDATE" for p in old["supplement"]["proposals"]):
        raise ValueError("D08_NOT_REVIEWED")
    extra = register("CW1.5",match="CW5.0",conditional=True)
    follow(extra,"withdraw","CW4.4")
    follow(extra,"return","CW4.5")
    extra = register("CW1.6",conditional=True)
    follow(extra,"withdraw","CW5.1",d08=True)
    follow(extra,"return","CW4.2")
    for i in range(3):
        register(f"C1.{i}",loc=f"C0.{i}")
    nz = register("C1.3",loc="C0.3")
    follow(nz,"withdraw","C4.3")
    follow(nz,"return","C4.4")
    follow(nz,"withdraw","C5.0")
    follow(nz,"return","C5.1")
    b4 = register("C1.4",loc="C0.4")
    follow(b4,"withdraw","C4.2")
    register("C2.0",match="C3.0")
    arm = register("C2.1")
    follow(arm,"withdraw","C4.0")
    follow(arm,"return","C4.1")
    b5 = register("C2.2",match="C3.1")
    b6 = register("C2.3",match="C3.2")
    follow(b6,"return","C4.5",requires_withdrawal=True)
    ninth = register("C2.4",match="C3.3")
    follow(ninth,"withdraw","C4.6")
    follow(ninth,"return","C5.2")
    follow(ninth,"withdraw","C5.3")
    follow(register("C2.5",match="C3.4"),"withdraw","C4.7")
    follow(register("C2.6"),"return","C4.8",requires_withdrawal=True)
    r44 = register("C2.7")
    follow(r44,"withdraw","C5.4")
    follow(r44,"return","C5.5")
    parent = register("C3.5",origin="gt")
    notes = []
    for i, (owner,child,ref) in enumerate([(nz,b4,"C4.3"),(nz,b5,"C4.3"),(nz,b6,"C4.3"),
                                           (nz,b4,"C5.0"),(parent,stable("CW","CW1.5"),"C3.5"),
                                           (parent,r44,"C3.5")]):
        reason = "C6."+str(i)
        notes.append({"group":owner,"subject":child,"event_ref":ref,"exception_ref":reason,
                      "reading":v[reason] or "UNRESOLVED","propagated":False})
    for event in events:
        event["id"] = digest([event["entity"],event["kind"],event["refs"]])[:24]
        event["status"] = entities[event["entity"]]["status"]
        event["applied"] = False
    validate_graph(entities, events, notes)
    coverage = []
    for ref,token in markers.items():
        used = [e["id"] for e in events if ref in e["refs"]]
        held = [h["ref"] for h in holds if h.get("kind") == "return" and
                v[h["ref"]] is not None and token == "RTN@"+v[h["ref"]]]
        coverage.append({"ref":ref,"token":token,"event_ids":used,"held_refs":held,
                         "status":"LINKED_SAMPLE" if used else "HELD" if held else "UNLINKED"})
    return {"observations":scanned, "dates":choices, "entities":list(entities.values()),"events":events,
            "marker_coverage":coverage, "held_exception_refs":[x["exception_ref"] for x in notes
                                                               if x["reading"] == "UNRESOLVED"],
            "exceptions":notes,"held":holds,"scope":"FULL_START_SAMPLE_ONLY","strict":"BLOCKED",
            "legend":{"R2":"AX0-AX6/CW0-CW8","R3":"A0-A3/C0-C6/D0-D2","index_base":0}}


def validate_graph(entities, events, notes):
    seen, used, history = set(), set(), {uid:[] for uid in entities}
    for uid, item in entities.items():
        if (uid != item["id"] or uid != stable(item["side"],item["slot"])
                or item["propagates_to_components"] is not False or item["component_id"] is not None):
            raise ValueError("ENTITY")
    for event in events:
        uid = event["entity"]
        if (uid not in entities or event["id"] in seen or event["applied"] is not False
                or not event["refs"] or event["refs"][0] in used
                or event["id"] != digest([uid,event["kind"],event["refs"]])[:24]
                or event["status"] != entities[uid]["status"]):
            raise ValueError("EVENT")
        seen.add(event["id"])
        used.add(event["refs"][0])
        history[uid].append((event["kind"],event["at"]))
    for uid, ops in history.items():
        if (not ops) != (entities[uid]["status"] == "HOLD"):
            raise ValueError("HOLD")
        check_history(ops)
    for item in notes:
        if (item["group"] not in entities or item["subject"] not in entities
                or item["group"] == item["subject"] or item["propagated"] is not False):
            raise ValueError("PROPAGATION")


def summary(data):
    return {"agreed":sum(v["value"] is not None for v in data["observations"].values()),
            "uncertain":[k for k,v in data["observations"].items() if v["value"] is None],
            "date_review":dict(Counter(d["status"] for d in data["dates"])),
            "ids":dict(Counter(x["side"] for x in data["entities"])),
            "id_status":dict(Counter(x["status"] for x in data["entities"])),
            "events":dict(Counter(x["kind"] for x in data["events"])),
            "conditional_events":sum(x["status"]=="CONDITIONAL" for x in data["events"]),
            "cw_marker_coverage":dict(Counter(x["status"] for x in data["marker_coverage"])),
            "mixed_coverage":sum(bool(r["event_ids"] and r["held_refs"]) for r in data["marker_coverage"]),
            "held":dict(Counter(r["reason"] for r in data["held"])),
            "automatic_propagations":0}
