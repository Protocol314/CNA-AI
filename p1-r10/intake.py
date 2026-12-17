from collections import Counter
from pathlib import Path
import sys

import custody as store
from custody import check, digest, unique

BASE = Path(__file__).resolve().parent
NUM = 10
LOCAL = store.LOCAL/"p1-r10"
DEST = store.directory(NUM)
PARENT = "2f04cf3ab8bf49bd18a8af4c3a4effc854ebcb87c64ab7c77f17ab52146406aa"
PINS = {
    "A": "38d8286bd3cc389a282300036849bb45dd2d3bc877588f20b97d7ee8c64bef48",
    "L": "1c853748377f436ada524f6ac510c3e858023616f05bf3b131a24f555bdd6311",
    "R": "ebb89c1affaa22187296a8ffe75e2a7c1bb043f64321258650d513d41f88ff6d"
}
CONTENT = "af4485a2afea4ae9d16eb98239cab08f2b83ee61449ad909e1d4e1edca0bb3da"

TABLES = ("decisions","candidates","register")


def coverage(notes):
    ids = [r[0] for k in notes for r in notes[k]]
    check(set(notes)==set(PINS) and len(ids)==len(set(ids))==64,"COVERAGE")
    for k,v in notes.items():
        check([r[0] for r in v]==sorted(r[0] for r in v),"ORDER")
    check({k:len(v) for k,v in notes.items()}=={"A":21,"L":23,"R":20},"SPLIT")


def target(item,refs,seen):
    page,field,before,after = item
    key = digest([page,field])
    check(page in refs and key not in seen and all(type(v) is str and v.strip() for v in item)
          and before!=after,"CANDIDATE")
    seen.add(key)
    return key


def build():
    base = store.baseline()
    prior = store.table(9,"register")
    queue = unique(store.table(7,"queue"))
    selected = {r["id"] for r in prior if r["priority"]==2 and r["previous"]==r["ruling"]=="RETAIN"}
    check(Counter(queue[k]["verdict"] for k in selected)==
          {"SPECIFY":37,"CHECK_CELLS":18,"PREPARE_EDIT":9},"ORDER")
    raw = store.notes(sys.modules[__name__])
    coverage(raw)
    index = store.pages()
    seen = {r["slot"] for r in store.table(9,"transcript")}
    faces = {tuple(r["position"]):r for r in store.table(4,"faces") if "position" in r}
    findings,changes = [],[]
    for owner,group in raw.items():
        for k,status,reason,limit,refs,items in group:
            q = queue[k]
            check(k in selected and status in ("SUPPORTED","SPLIT","HOLD") and reason.strip()
                  and limit.strip(),"SCOPE")
            pages = store.evidence(index,refs)
            source,p,h = q["prior_pages"][0]
            check(pages.get(f"{source}:{p}")==h,"INSTRUCTION")
            slots = []
            for item in items:
                key = target(item,pages,seen)
                page,field,before,after = item
                face = None
                if page.startswith("counters:"):
                    row,col,_ = field.split("/")
                    f = faces[int(page.split(":")[1]),int(row),int(col)]
                    check(f["subject"] and f["status"] in ("AGREE","REVIEW_MATCH"),"FACE")
                    face = dict(id=f["id"],subject=f["subject"],status=f["status"])
                changes.append(dict(id=key,link=k,field=field,page=page,page_hash=pages[page],
                                    before=before,proposed=after,face=face,approved=False,applied=False,
                                    form="DESCRIPTION" if any("가"<=c<="힣" for c in before+after)
                                    else "TOKEN_OR_LABEL",strict="UNRESOLVED"))
                slots.append(key)
            findings.append(dict(id=k,rank=q["rank"],owner=owner,prior=digest(q),kind=q["verdict"],
                                 adr=q["adr"],related=q["related"],depends_on=q["depends_on"],
                                 outcome=status,finding=reason,limit=limit,pages=pages,slots=slots,
                                 approved=False,applied=False,strict="UNRESOLVED"))
    findings.sort(key=lambda r:r["rank"])
    cases = unique(findings)
    check(set(cases)==selected and len(changes)==39,"COMPLETE")
    one_prior = unique(store.table(7,'register'))
    register = []
    for r in prior:
        k = r["id"]
        prev = r["previous"] if r["ruling"]=="RETAIN" else r["ruling"]
        status = ("APPLIED_PRIVATE" if r["local_applied"] else cases[k]["outcome"] if k in cases
                  else "PENDING" if k in queue and prev=="RETAIN" else prev if k in queue
                  else one_prior[k]["verdict"])
        register.append(dict(id=k,priority=r["priority"],prior=digest(r),status=status,
                             applied=r["local_applied"],reviewed=k in cases,strict="UNRESOLVED"))
    summary = dict(references=len(register),reviewed=len(cases),outcomes=dict(Counter(
        r["outcome"] for r in findings)),candidate_links=len({r["link"] for r in changes}),
        candidate_fields=len(changes),unreviewed=sum(r["status"]=="PENDING" for r in register),
        unapproved=sum(bool(r["priority"]) and not r["applied"] for r in register))
    return store.envelope(sys.modules[__name__],base,summary=summary,decisions=findings,
                          candidates=changes,register=register)


def references(doc):
    return {p for r in doc["decisions"] for p in r["pages"]}


def views(doc):
    return {"review.csv":store.csv_bytes(
        ["R7 순번","참조","구분","판정","근거","한계","면","후보 수","적용"],
        ([r["rank"],r["id"],r["kind"],r["outcome"],r["finding"],r["limit"],
          " ".join(r["pages"]),len(r["slots"]),0] for r in doc["decisions"])),
        "candidates.csv":store.csv_bytes(
        ["참조","대상 면","필드","선행","제안","성격","승인"],
        ([r["link"],r["page"],r["field"],r["before"],r["proposed"],r["form"],0]
         for r in doc["candidates"]))}
