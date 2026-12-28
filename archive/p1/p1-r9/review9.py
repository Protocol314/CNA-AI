"""Release only the pinned R8 field corrections. Keep evidence and rules separate."""
from collections import Counter
from copy import deepcopy

import source9 as src
from source9 import check, digest

TABLES = ("transcript","journal","register","decisions","roster")
REVIEWERS = {"L": "ADD-01 ADD-03 ADD-04 ADD-05 ADD-07 ADD-12".split(),
             "S": "SEP-065-1 SEP-067-1 SEP-099-1 SEP-103-1".split(),
             "O": ["OA-1"]}
CONTENT = "deeebb7600418ea2abbe81173a8bc4cd60170fd1b2a8c8024a5cce1d7ec07271"


def one(rows,**criteria):
    result = [r for r in rows if all(r[k]==v for k,v in criteria.items())]
    check(len(result)==1,"IDENTITY")
    return result[0]


def start(r7,r8):
    check(digest(r8)==src.fixed["content"] and digest(r7)==r8["parent_content"],"CHAIN")
    check(digest(r7["values"])==r8["values_hash"] and digest(r7["journal"])==r8["journal_hash"],
          "R7_HISTORY")
    batch = r8["approvals"]
    candidates = r7["candidates"]
    before = {r["id"]:r["before"] for r in candidates}
    check(len(before)==len(batch)==len(candidates)==12 and
          not set(before).intersection(r["slot"] for r in r7["transcript"]),"SLOTS")
    check(src.review8.preview(batch,before,set())==r8["preview"],"APPROVED_BATCH")
    return r7["values"]|before


def reverse(values,journal):
    state = values.copy()
    check(len(journal)==len({r["slot"] for r in journal})==12,"INCOMPLETE")
    for n,r in enumerate(reversed(journal),1):
        key = r["slot"]
        check(r["n"]==len(journal)+1-n and r["post"]==digest(state)
              and state.get(key)==r["after"],"POST")
        state[key] = r["before"]
        check(r["pre"]==digest(state),"PRE")
    return state


def validate_targets(r7,r8,state):
    """Check every field and its grouping, independently of the envelope hashes."""
    allowed = {d["id"]:d for d in r8["decisions"] if d["approved"]}
    check(len(allowed)==9 and not set(allowed).intersection(
        r["id"] for r in r8["register"] if r["local_applied"]),"AUTHORITY")
    check(len(r7["candidates"])==len(r8["approvals"])==12,"COUNT")
    positions = {}
    for n,(candidate,a) in enumerate(zip(r7["candidates"],r8["approvals"],strict=True),1):
        key,k = a["id"],a["link"]
        check(k in allowed and key in state and key not in positions,"IDENTITY")
        d = allowed[k]
        check((candidate|{"approved":True}).items()<=a.items() and a["prior"]==digest(candidate)
              and a["sequence"]==n and a["agreed"] and not a["applied"]
              and a["authority"]=="PRIVATE_TRANSCRIPTION_ONLY" and a["parent"]==r8["previous"]
              and d["ruling"]=="APPROVE_PRIVATE" and d["finding"]==a["guard"] and not d["pending"]
              and d["limit"]==a["restriction"] and not d["applied"] and not d["depends_on"]
              and key==digest([a["page"],a["field"]]) and key in d["fields"]
              and a["before"]==state[key]!=a["proposed"],"FIELD")
        positions[key] = k
    check(all(d["fields"]==[slot for slot,link in positions.items() if link==k]
              for k,d in allowed.items()),"PAIR")
    return allowed


def apply_batch(r7,r8,current,seen):
    baseline = start(r7,r8)
    check(not seen and current==baseline,"STALE_OR_DUPLICATE")
    state = current.copy()
    allowed = validate_targets(r7,r8,state)
    journal = []
    transcript = deepcopy(r7["transcript"])
    changes = {}
    for n,a in enumerate(r8["approvals"],1):
        key,k = a["id"],a["link"]
        d = allowed[k]
        pre = digest(state)
        state[key] = changes[key] = a["proposed"]
        op = dict(n=n,slot=key,link=k,page=a["page"],field=a["field"],face=a["face"],
                  scope=a["scope"],guard=a["guard"],restriction=a["restriction"],propagate=False,
                  before=a["before"],after=state[key],approval=digest(a),decision=digest(d),
                  pre=pre,post=digest(state),strict_approved=False)
        journal.append(op)
        transcript.append(dict(id=k+"/"+key,slot=key,link=k,target=a["field"],page=a["page"],
                               face=a["face"],value=state[key],before=a["before"],proof=digest(a),
                               scope=a["scope"],guard=a["guard"],propagate=False,
                               local_applied=True,strict_approved=False))
    check(digest(changes)==r8["preview"]["after"] and reverse(state,journal)==baseline
          and r7["values"].items()<=state.items(),"REPLAY")
    return dict(values=state,journal=journal,transcript=transcript,pre=digest(baseline),
                post=digest(state),delta=digest(changes),r7_journal=digest(r7["journal"]))


def roster(old,events,r7):
    # A formation entry covers its table. Attachment mentions must never add arrivals.
    keys = r7["bindings"]["OA-1"]
    rows = [r for r in old["oa"] if r["id"] in keys]
    check([r["id"] for r in rows]==keys and len(rows)==len({r["subject"] for r in rows})==43,
          "SUPPLEMENT")
    groups = {}
    linked = []
    for r in rows:
        subject = r["subject"]
        table = r["table"]
        entry = one(old["entries"],id=subject)
        face = one(old["faces"],subject=subject)
        same = [s for s in old["oa"] if s["subject"]==subject]
        original = one(same,alias=None)
        check(not entry["applied"] and entry["face"]==face["id"] and face["status"]=="AGREE"
              and entry["oa"]==original["id"] and entry["at"]==r["at"]==original["at"]
              and original["printed"]==r["printed"]==entry["printed"],"CANONICAL")
        if table not in groups:
            parent = one(old["subjects"],id=table)
            check(parent["scope"]=="TABLE" and not parent["propagate"],"TABLE")
            groups[table] = one(events["arrivals"],subject=table)
        event = groups[table]
        source = one(old["rows"],id=event["row"])
        check(event["at"]==r["at"]==source["at"] and not event["applied"]
              and not event["inherit_members"] and event["kind"]==source["kind"].lower()
              and event["kind"] in {"initial","arrive"},"DATE")
        attachments = [a for a in events["arrivals"] if a["subject"]==subject]
        attachment = None
        if r["alias"] is not None:
            check(len(same)==2 and original["key"]==r["alias"] and len(attachments)==1,"ALIAS")
            att = attachments[0]
            mention = one(old["mentions"],id=att["mention"])
            check(mention["role"]=="ATTACHED" and mention["subject"]==subject and
                  mention["row"]==event["row"]==att["row"] and att["at"]==event["at"]
                  and att["kind"]=="attach" and "NOT_ARRIVAL" in att["flags"]
                  and not att["applied"],"ATTACHMENT")
            attachment = att["id"]
        else:
            check(len(same)==1 and not attachments,"REDUNDANT")
        linked.append(dict(oa=r["id"],subject=subject,face=face["id"],original=original["id"],
                           table=table,event=event["id"],kind=event["kind"],at=r["at"],
                           attachment=attachment,applied=False))
    check(Counter(r["kind"] for r in linked)=={"initial":29,"arrive":14}
          and len(groups)==len({r["event"] for r in linked})==3
          and len({r["face"] for r in linked})==43
          and len({r["attachment"] for r in linked if r["attachment"]})==2,"ROSTER")
    return linked


# These synthetic examples check the stated boundaries, without a game state or seat API.
def relationship_keys(rows):
    check(all(tag in ("attach","assign") for _,_,tag in rows),"RELATION")
    return set(rows)


def project(sample,reason):
    allowed = {"summary":"total","estimate":"estimate"}.get(reason)
    if allowed is None or type(sample.get(allowed)) is not int:
        return {}
    return {allowed:sample[allowed]}


def count_records(records,markers):
    check(all(ref in records for group in markers for ref in group),"MISSING_RECORD")
    return sum(records.values())


def examples():
    record = {"private":7,"composition":[1,2],"total":3,"estimate":4}
    keys = relationship_keys([("a","parent","attach"),("a","parent","assign")])
    check(len(keys)==2 and not project(record,"other") and
          project(record,"summary")=={"total":3} and project(record,"estimate")=={"estimate":4},
          "PROJECTION")
    count = count_records({"a":2,"b":3},[["a","b"],["a"]])
    check(count==5,"DOUBLE_COUNT")
    return dict(profile="SYNTHETIC_ONLY",relationships=len(keys),count=count,
                default_fields=[],summary_fields=list(project(record,"summary")),
                estimate_fields=list(project(record,"estimate")))


def review(r7,r8,notes):
    check(digest(notes)==digest(src.readings()),"READINGS")
    reg = {r["id"]:r for r in r8["register"]}
    queue = {q["id"]:q for q in r7["queue"]}
    pending = [q for q in r7["queue"] if reg[q["id"]]["ruling"]=="RETAIN"]
    selected = [q for q in pending if q["priority"]==1]
    check(len(pending)==90 and len(selected)==11 and
          {q["id"] for q in selected}=={k for ids in REVIEWERS.values() for k in ids},"SCOPE")
    index = src.page_index()
    by_id = {}
    for owner,ids in REVIEWERS.items():
        check([row[0] for row in notes[owner]]==ids,"ASSIGNMENT")
        for k,outcome,reason,limit,refs in notes[owner]:
            q = queue[k]
            pages = {s:index[s] for s in refs}
            check(outcome in {"SUPPORTED","SPLIT","HOLD"} and reason.strip() and limit.strip()
                  and len(pages)==len(refs) and all(s.split(":")[0] in r8["pins"] for s in refs)
                  and all(pages.get(f"{s}:{n}")==h for s,n,h in q["prior_pages"][:2])
                  and q["inspected"].items()<=pages.items() and not q["depends_on"],"EVIDENCE")
            by_id[k] = dict(id=k,rank=q["rank"],prior=digest(q),adr=q["adr"],owner=owner,
                            previous=q["verdict"],related=q["related"],outcome=outcome,
                            finding=reason,limit=limit,pages=pages,approved=False,applied=False,
                            strict="UNRESOLVED")
    prerequisite = by_id["SEP-067-1"]
    dependent = one(r8["decisions"],id="SEP-068-1")
    check(dependent["pending"]==dependent["depends_on"]==[prerequisite["id"]]
          and dependent["id"] in prerequisite["related"] and not dependent["approved"]
          and dependent["pages"].items()<=prerequisite["pages"].items(),"PRECEDENCE")
    relation = dict(requires=prerequisite["id"],dependent=dependent["id"],prior=digest(dependent),
                    evidence=digest(prerequisite),pending=dependent["pending"],ready=False,
                    applied=False,strict="UNRESOLVED")
    # A separate second reading localizes a spelling discrepancy. It confers no authority.
    k,before,after,why,refs = notes["C"]
    spelling = by_id[k]
    check(k=="SEP-103-1" and before!=after and before in spelling["finding"]
          and after in spelling["finding"] and why.strip()
          and len(refs)==len(set(refs))==2 and set(refs)<=spelling["pages"].keys(),"SPELLING")
    candidate = dict(link=k,scope="EXISTING_EXPANSION_ONLY",before=before,proposed=after,
                     second=why,source=refs[1],target=refs[0],prior=digest(queue[k]),
                     approved=False,applied=False,strict="UNRESOLVED")
    return dict(decisions=[by_id[q["id"]] for q in selected],dependency=relation,
                candidate=candidate,examples=examples())


def assemble(old,events,r7,r8,notes):
    changes = apply_batch(r7,r8,start(r7,r8),set())
    findings = review(r7,r8,notes)
    links = roster(old,events,r7)
    decisions = {r["id"]:r for r in findings["decisions"]}
    priorities = {q["id"]:q["priority"] for q in r7["queue"]}
    register = []
    for row in r8["register"]:
        key = row["id"]
        ops = [r["slot"] for r in changes["journal"] if r["link"]==key]
        check(bool(ops)==row["approved_next"] and not (ops and row["local_applied"]),"REGISTER")
        disposition = ("APPLIED_PRIVATE" if ops else
                       decisions[key]["outcome"] if key in decisions else "RETAIN")
        register.append(dict(id=key,prior=digest(row),previous=row["ruling"],ruling=disposition,
                             priority=priorities.get(key),applied_r7=row["local_applied"],
                             local_applied=row["local_applied"] or bool(ops),new_slots=ops,
                             approved_next=False,strict_approved=False,applies_to_rules=False,
                             strict="UNRESOLVED"))
    return dict(format="p1-r9/1",profile="PRIVATE_TRANSCRIPTION",previous=src.ANCHOR,
                parent_content=digest(r8),r7=r8["previous"],preview=r8["preview"],
                source_lock=r8["source_lock"],rights=r8["rights"],pins=r8["pins"],
                page_index=r8["page_index"],readers=src.PINS.copy(),distribution="EXCLUDED",
                strict=r8["strict"],holds=r8["holds"],new_approvals=0,strict_approvals=0,
                rules_applied=0,game_ready=False,engine_input=False,register=register,
                roster=links,**findings,**changes)


def build():
    return assemble(*src.parents(),src.readings())


def summary(doc):
    reg = doc["register"]
    cases = doc["decisions"]
    left = Counter(str(r["priority"]) for r in reg if r["priority"] is not None
                   and r["ruling"]==r["previous"]=="RETAIN")
    return {**{k:doc[k] for k in ("profile","previous","strict","holds","engine_input","game_ready",
                                 "distribution","strict_approvals","rules_applied","new_approvals",
                                 "pre","post","delta")},
            "references":len(reg),"positions":len(doc["transcript"]),
            "preserved":sum(not r["local_applied"] for r in doc["transcript"]),
            "added_links":sum(bool(r["new_slots"]) for r in reg),"added_fields":len(doc["journal"]),
            "applied_links":sum(r["local_applied"] for r in reg),"applied_fields":len(doc["values"]),
            "reviewed":len(cases),"outcomes":dict(Counter(r["outcome"] for r in cases)),
            "outside_review":dict(left),"still_unapproved":sum(
                r["priority"] is not None and not r["local_applied"] for r in reg)}
