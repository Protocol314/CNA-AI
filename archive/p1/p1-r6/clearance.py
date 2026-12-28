"""Exhaustive decisions and a read-only, all-or-nothing private transcription preview."""
from collections import defaultdict
from copy import deepcopy

from source6 import check, digest, ANCHOR, READERS

PROFILE="R6-PRIVATE-TRANSCRIPTION"
# The action is part of the approval. This is not a search-and-replace dictionary.
SCOPES={
    6:"D08_ALREADY_LINKED",
    23:"CONFLICT_WITH_11_34_AND_11_35",
    28:"15_26_LINE_4_REFERENCES_ONLY",
    42:"20_62_END_EXAMPLE_ONLY",
    44:"20_72_FIRST_CLAUSE_ONLY",
    45:"20_83_PARENTHETICAL_REFERENCE_ONLY",
    52:"25_15_REFERENCE_ONLY",
    55:"27_88_PLACEHOLDER_ONLY",
    56:"28_17_DIGIT_ON_LINE_4_ONLY",
    62:"30_58_LINE_2_REFERENCE_ONLY",
    63:"30_59_CHART_POINTER_ONLY",
    71:"40_93_SPELLING_ONLY",
    74:"41_35_ROUNDING_DIRECTION_ONLY",
    75:"41_46_TWO_REFERENCES_TOGETHER",
    77:"41_65B_SINGLE_WORD_RECON_ONLY",
    105:"D06_SINGLE_ALIAS_ALREADY_LINKED",
}
SCOPE={f"SEP-{n:03}-1":v for n,v in SCOPES.items()}
PROJECTED={"SEP-006-1","SEP-105-1"}
STOP="SEP-023-1"
NO_EDIT={"SEP-083-1","SEP-087-1","SEP-104-1","OA-6","COUNTER-6"}
OMIT={"SEP-008-1","SEP-027-1","SEP-039-1","SEP-086-1"}|{
    f"SEP-{n:03}-{i}" for n in range(108,114) for i in range(1,3 if n in (110,112) else 2)}
BATCH_PIN="980be601c136cee7c26c23ba615d2b8c3cec9690928f3c07d7f315da0bc59326"


def cross_references(items):
    incoming=defaultdict(set)
    outgoing={}
    for key,r in items.items():
        ids=set(r["depends_on"]+r["related"])
        if isinstance(r["context"],dict):
            ids.update(v for v in r["context"]["refs"] if not v.startswith("§"))
        check(key not in ids and ids<=items.keys(),"DANGLING")
        outgoing[key]=sorted(ids)
        for ref in ids:
            incoming[ref].add(key)
    return outgoing,{k:sorted(v) for k,v in incoming.items()}


def reason(r,opinion):
    k=r["id"]
    if k in PROJECTED:
        check(opinion=="PROJECTED" and "ALREADY_PROJECTED_IN_R4" in r["blockers"],"PROJECTED")
        return "RETAIN_PROJECTED"
    if k==STOP:
        check(opinion=="HOLD","OPERATOR")
        return "DEFER"
    if k in SCOPE:
        check(opinion=="TOKEN" and not r["depends_on"] and r["source"]=="errata-1979-09"
              and r["target"] in ("land-rules","air-logistics-rules"),"UNREVIEWED")
        return "LOCAL_APPROVED"
    if k in NO_EDIT:
        check(r["review"] in ("ALREADY_PRESENT","INDEX_ONLY","CONTEXT_ONLY"),"NO_CHANGE")
        return "NO_EDIT"
    if k in OMIT:
        check(r["review"] in ("CONTEXT_ONLY","OTHER_START"),"PROFILE")
        return "OUT_OF_SCOPE"
    return "DEFER"


def adjudicate(prev,raw,pages):
    items={r["id"]:r for r in prev["errata"]}
    pre={r["id"]:r for r in prev["checks"]}
    expert=raw["E/decisions"]["rows"]
    opinions={k:(advice,note) for k,advice,note in expert if note}
    check(len(items)==len(prev["errata"])==152 and len(pre)==len(prev["checks"])==19,"COVERAGE")
    check(len(expert)==len(opinions)==16 and opinions.keys()==SCOPE.keys()==
          {r["id"] for r in items.values() if r["operations"]},"REVIEW_SET")
    outbound,inbound=cross_references(items)
    decisions=[]
    plan=[]
    for k,entry in items.items():
        opinion,note=opinions.get(k,(None,None))
        status=reason(entry,opinion)
        approve=status=="LOCAL_APPROVED"
        check(not entry["approved"] and not entry["applied"] and entry["strict"]=="UNRESOLVED","PREV")
        evidence=[[s,n,pages[s][str(n)]] for s,n in entry["evidence"]]
        extra={"SEP-052-1":[("land-rules",35)],"SEP-055-1":[("land-rules",38)],
               "SEP-062-1":[("air-logistics-rules",27),("air-logistics-rules",28)],
               "SEP-063-1":[("air-logistics-rules",28),("charts-shared",15)],
               "SEP-028-1":[("land-rules",19)]}
        evidence.extend([s,n,pages[s][str(n)]] for s,n in extra.get(k,[]))
        scope=SCOPE.get(k,entry["review"])
        context=sorted(set(outbound[k]+inbound.get(k,[])))
        decision=dict(id=k,locator=entry["locator"],prior=digest(entry),prior_review=entry["review"],
                      disposition=status,source=entry["source"],target=entry["target"],
                      source_hash=entry["source_hash"],target_hash=entry["target_hash"],
                      evidence=evidence,operations=entry["operations"],scope=scope,opinion=opinion,
                      note=note,follow=outbound[k],reverse=inbound.get(k,[]),no_propagation=context,
                      depends_on=entry["depends_on"],profile=PROFILE,local_approved=approve,
                      blocked_by=entry["blockers"] if status=="DEFER" else [],
                      applies_to_rules=False,strict_approved=False,applied=False,hold="H05")
        decisions.append(decision)
        for op in entry["operations"]:
            token=pre.pop(op)
            check(token["link"]==k and token["route_hash"]==entry["route_hash"]
                  and token["binding"]==digest({n:v for n,v in token.items() if n!="binding"})
                  and token["before"]!=token["after"] and not token["applied"],"BINDING")
            identity=[entry["target"],entry["target_hash"],entry["locator"],token["target"]]
            plan.append(dict(id=op,link=k,slot=digest(identity),target=token["target"],
                             before=token["before"],after=token["after"],action=scope,
                             decision_hash=digest(decision),proof=token["binding"],approved=approve,
                             profile=PROFILE,applied=False))
    check(not pre and len({p["slot"] for p in plan})==len(plan),"DUPLICATE")
    return decisions,plan


def approved_batch(decisions,plan):
    by_id={d["id"]:d for d in decisions}
    confirmed=[p for p in plan if p["approved"]]
    check(len(confirmed)==14 and len({p["link"] for p in confirmed})==13 and
          len({p["slot"] for p in confirmed})==14,"SCOPE")
    for p in confirmed:
        d=by_id[p["link"]]
        check(d["local_approved"] and not d["strict_approved"] and not d["applied"] and
              p["decision_hash"]==digest(d) and p["id"] in d["operations"],"DECISION")
    return dict(profile=PROFILE,previous=ANCHOR,review=READERS["E/decisions"],
                decisions=digest(decisions),plan=digest(plan),operations=confirmed)


def preview(batch,values,seen):
    """Reject edited decisions, missing occurrences, previous applications and stale input."""
    check(type(seen) in (set,frozenset) and all(type(k) is str for k in seen),"SEEN")
    seen=frozenset(seen)
    check(digest(batch)==BATCH_PIN and batch["profile"]==PROFILE,"NOT_AUTHORIZED")
    ops=batch["operations"]
    check(type(values) is dict and set(values)=={p["slot"] for p in ops},"SLOTS")
    for op in ops:
        check(seen.isdisjoint((op["slot"],op["id"],op["link"],op["target"])),"REPEAT")
        check(digest(values[op["slot"]])==digest(op["before"]),"STALE")
    return {op["slot"]:deepcopy(op["after"]) for op in ops}


def exercise(batch):
    before={op["slot"]:op["before"] for op in batch["operations"]}
    initial=digest(before)
    projected=preview(batch,before,set())
    check(digest(before)==initial and projected.keys()==before.keys()
          and all(projected[k]!=before[k] for k in before),"PREVIEW")
    return dict(batch=digest(batch),before=initial,after=digest(projected),
                changes=len(projected),persisted=False,profile=PROFILE)
