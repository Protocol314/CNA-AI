"""R8 reviews a fixed set of references. No source or game mutation API."""
from collections import Counter
from itertools import product

import source8 as src
from source8 import check, digest

ASSIGNMENTS = {
    "N": "ADD-18 COUNTER-1 OA-2 OA-3 OA-5 SEP-084-1 SEP-106-1 SEP-107-1".split(),
    "S": "SEP-001-1 SEP-016-1 SEP-040-1 SEP-061-1 SEP-066-1 SEP-068-1 SEP-078-1".split(),
    "R": "ADD-13 SEP-023-1 SEP-032-1 SEP-048-1 SEP-057-1 SEP-058-1".split(),
}
HOLDS = {k for ids in ASSIGNMENTS.values() for k in ids}
TABLES = ("register","decisions","approvals")
BATCH = "c192832c8477b4e2ab54ff959aa2ecd762d73f1b7d4eb17df9e5a5aa0eabae3c"
CONTENT = "ad3b4e86fd740d532f33dece2f3f94ec607ae4a366ae562b173d5b06cc319d32"


def page_evidence(parent,index,names):
    check(len(names)==len(set(names)) and all(n in index and n.split(":")[0] in parent["pins"]
                                              for n in names),"PAGES")
    return {n:index[n] for n in names}


def compare(parent,raw):
    check(digest(parent)==src.fixed["content"],"R7_CHANGED")
    targets = parent["candidates"]
    queue = {q["id"]:q for q in parent["queue"] if q["verdict"]=="CONFIRM_TARGET"}
    guards = raw["controls"]["guards"]
    check(set(guards)==set(queue)=={t["link"] for t in targets} and len(queue)==9
          and len(targets)==len(raw["X"])==len(raw["Y"])==len({t["id"] for t in targets})==12,
          "CANDIDATES")
    index = src.page_index()
    approvals = []
    for n,t in enumerate(targets,1):
        k = t["link"]
        q = queue[k]
        guard,restriction,extra = guards[k]
        check(not q["depends_on"] and not q["local_approved"] and not t["applied"]
              and not t["approved"] and t["id"]==digest([t["page"],t["field"]])
              and t["source_hash"]==q["prior_pages"][0][2]
              and t["page_hash"]==index[t["page"]] and t["before"]!=t["proposed"],"TARGET")
        s,p,h = q["prior_pages"][0]
        names = [t["page"],f"{s}:{p}"]
        check(index[names[1]]==h,"CORRECTION")
        notes = {}
        exact = True
        for who in ("X","Y"):
            number,before,after,comment,refs = raw[who][n-1]
            check(number==n and refs==names and before==t["before"] and comment.strip(),"READ")
            if after!=t["proposed"]:
                check(n==1 and k=="MAP-D" and who=="X" and after.isascii()
                      and after==t["proposed"].lower(),"DISAGREEMENT")
                exact = False
            notes[who] = dict(before=before,proposed=after,finding=comment)
        approvals.append(t | dict(sequence=n,prior=digest(t),approved=True,agreed=True,
                                  exact=exact,readings=notes,guard=guard,restriction=restriction,
                                  authority="PRIVATE_TRANSCRIPTION_ONLY",parent=src.ANCHOR,
                                  pages=page_evidence(parent,index,names+extra)))
    check([a["face"] for a in approvals if a["link"]=="COUNTER-8"]==
          parent["bindings"]["COUNTER-8"],"FACES")
    return approvals


def rehear(parent,raw):
    queue = {q["id"]:q for q in parent["queue"]}
    held = {k:q for k,q in queue.items() if q["verdict"].startswith("HOLD_")}
    check(set(held)==HOLDS and len(held)==21 and all(q["priority"]==1 for q in held.values())
          and Counter(q["verdict"] for q in held.values())==
          {"HOLD_CONFLICT":15,"HOLD_DEPENDENCY":6},"POPULATION")
    index = src.page_index()
    findings = {}
    for owner,assigned in ASSIGNMENTS.items():
        check([r[0] for r in raw[owner]]==assigned,"COVERAGE")
        for k,tag,finding,limit,refs in raw[owner]:
            q = held[k]
            pages = page_evidence(parent,index,refs)
            check(tag in ("SUPPORTED","SPLIT","HOLD") and finding.strip() and limit.strip()
                  and all(pages.get(f"{s}:{n}")==h for s,n,h in q["prior_pages"][:2]),"FINDING")
            required = ["SEP-067-1"] if k=="SEP-068-1" else []
            check(q["depends_on"]==required,"EXPLICIT_DEPENDENCIES")
            for dep in q["depends_on"]:
                check(queue[dep]["rank"]<q["rank"] and not queue[dep]["local_approved"]
                      and queue[dep]["inspected"].items()<=pages.items(),"PREREQUISITE")
            findings[k] = dict(owner=owner,ruling=tag,finding=finding,limit=limit,pages=pages,
                               approved=False,fields=[],pending=list(q["depends_on"]))
    return findings


def one(rows,**criteria):
    matches = [r for r in rows if all(r[key]==value for key,value in criteria.items())]
    check(len(matches)==1,"IDENTITY")
    return matches[0]


def bind(old,prev,parent,spec):
    links = parent["bindings"]
    origin = links["OA-3-origin"]
    reading = spec["oa3"]
    oa = one(old["oa"],locator=reading["locator"])
    start = one(prev["arrivals"],subject=oa["subject"])
    os,gt = map(int,reading["read"].split("/"))
    check(origin["quarantine"] and origin["sha256"]==digest(oa) and oa["id"]==origin["id"]
          and origin["printed"]==oa["printed"]!=reading["read"] and reading["at"]==[gt,os]
          and [oa["subject"]]==links["OA-3"] and start["id"]==origin["start"]
          and start["kind"]=="initial" and start["at"]==[1,1],"OBSERVATION")
    observation = dict(**reading,version="R8",origin=origin,initial=start["id"],
                       subject=oa["subject"],applied=False)
    exceptions = [r for r in old["exceptions"] if r["source"]=="OA-2"]
    check(len(exceptions)==2 and {r["id"] for r in exceptions}==set(links["OA-2"])
          and all(r["rule"]=="D07" and not r["applied"] and r["until"] is None
                  for r in exceptions),"EXCEPTIONS")
    distinct = []
    for key,pos in spec["pairs"]:
        subject = one(old["oa"],key=key)["subject"]
        face = one(old["faces"],position=pos,subject=subject)
        check(face["observed"]==[key,key],"HEADQUARTERS")
        distinct.append(dict(subject=subject,face=face["id"]))
    chains = []
    for key,date,flag in spec["returns"]:
        subject = one(old["oa"],key=key)["subject"]
        entry = one(prev["arrivals"],subject=subject)
        leave = one(prev["schedule"],subject=subject,kind="withdraw")
        back = one(prev["schedule"],subject=subject,kind="return")
        check(entry["kind"]=="arrive" and entry["flags"]==[flag] and
              entry["at"]==date and leave["at"]==spec["withdraw"] and back["at"]==spec["return"]
              and date<leave["at"]<back["at"] and leave["predecessors"]==[entry["id"]]
              and back["predecessors"]==[leave["id"]] and back["requires_actual_withdrawal"]
              and all(not r["applied"] for r in (entry,leave,back)),"HISTORY")
        chains.append({"subject":subject,"arrival":entry["id"],"withdraw":leave["id"],
                       "return":back["id"],"requires_actual_withdrawal":True})
    check(len({r["subject"] for r in distinct+chains})==4,"DISTINCT")
    return dict(observation=observation,exceptions=links["OA-2"],separate=distinct,returns=chains,
                faces=links["COUNTER-8"],aliases=links["COUNTER-8-oa"])



def calendar(spec):
    weeks = spec["weeks"]
    year,month,week = spec["start"]
    dates = []
    for _ in range(spec["turns"]):
        dates.append([year,month,week])
        week += 1
        if week>weeks:
            month,week = month+1,1
        if month>12:
            year,month = year+1,1
    check(dates[-1]==spec["end"],"TRACK")

    def turns(window):
        a,b = window
        return {i for i,d in enumerate(dates,1) if a<=d[1:]<=b}

    a,b,c,d = spec["bounds"]
    primary = turns(spec["spring"])
    delta = sorted(primary^turns(spec["alternative"]))
    check(a<b<c<d and primary==set(range(a,b+1))|set(range(c,d+1)) and
          delta==spec["difference"],"SEASONS")
    return delta


def controls(spec,batch):
    # Only evidence checks. No RNG calls or game state.
    def hits(ranges):
        pairs = [tuple(map(int,s.split("-"))) for s in ranges]
        return [sum(lo<=10*a+b<=hi for lo,hi in pairs)
                for a,b in product(range(1,7),repeat=2)]

    target = one(batch,link="SEP-034-1")
    ranges = spec["intervals"].copy()
    before = hits(ranges)
    check(ranges[3]==target["before"] and before.count(2)==6 and min(before)==1,"INTERVAL")
    ranges[3] = target["proposed"]
    after = hits(ranges)
    check(after==[1]*36,"DICE")
    dice = dict(outcomes=len(after),overlap=before.count(2),
                after_overlap=sum(n>1 for n in after),missing=after.count(0))

    def percent(text):
        return int(text.removesuffix("%"))

    cells = spec["adjacent"].copy()
    for i,r in zip((1,-2),[a for a in batch if a["link"]=="SEP-097-1"],strict=True):
        check(cells[i]==percent(r["before"]),"CELL")
        cells[i] = percent(r["proposed"])
    check(cells==sorted(cells) and cells[1]==cells[0] and cells[-2]==cells[-1],"NEIGHBORS")
    rate = one(batch,link="SEP-013-1")
    examples = spec["examples"]
    check(len(examples)==len({x for x,_ in examples})==2 and
          all(x*percent(rate["proposed"])==100*y!=x*percent(rate["before"]) for x,y in examples),
          "PERCENT")
    factor = spec["factor"]
    formula = spec["formula"]
    matches = [sum(fn(x)==y for x,y in formula) for fn in
               (lambda x:x+factor,lambda x:x*factor,lambda x:(2*x+factor)//(2*factor))]
    check(matches==[0,0,2] and len(formula)==len({x for x,_ in formula})==2,"OPERATOR")
    drops = spec["drops"]
    check([a-b for a,b,_ in drops]==list(range(len(spec["bonus"]))) and
          all(spec["bonus"][a-b]==award for a,b,award in drops)
          and len({n for _,b,n in drops if b==drops[0][1]})>1,"CHANGE_VS_LEVEL")
    return dict(dice=dice,formula_matches=matches,boundary_disagreements=calendar(spec),
                drops=len(drops),examples=len(examples),preserved_cells=len(cells)-2)


def preview(batch,values,seen):
    check(digest(batch)==BATCH and not seen,"AUTHORITY")
    check(values=={r["id"]:r["before"] for r in batch},"STALE")
    after = {r["id"]:r["proposed"] for r in batch}
    return dict(batch=BATCH,before=digest(values),after=digest(after),persisted=False)


def assemble(old,prev,parent,raw):
    batch = compare(parent,raw)
    spec = raw["controls"]
    reviewed = rehear(parent,raw)
    for k,(guard,limit,_) in spec["guards"].items():
        group = [r for r in batch if r["link"]==k]
        reviewed[k] = dict(owner="X+Y",ruling="APPROVE_PRIVATE",finding=guard,limit=limit,
                           pages={n:h for r in group for n,h in r["pages"].items()},
                           approved=True,fields=[r["id"] for r in group],pending=[])
    decisions = [dict(id=q["id"],rank=q["rank"],priority=q["priority"],adr=q["adr"],
                      prior=digest(q),previous=q["verdict"],related=q["related"],
                      depends_on=q["depends_on"],applied=False,strict="UNRESOLVED",
                      **reviewed[q["id"]]) for q in parent["queue"] if q["id"] in reviewed]
    check(len(decisions)==len(reviewed)==30,"DECISIONS")
    register = []
    for r in parent["register"]:
        decision = reviewed.get(r["id"])
        register.append(dict(id=r["id"],prior=digest(r),previous=r["verdict"],
                             ruling=decision["ruling"] if decision else "RETAIN",
                             approved_next=bool(decision and decision["approved"]),
                             local_applied=r["local_applied"],applies_to_rules=False,
                             strict_approved=False,strict="UNRESOLVED"))
    return dict(format="p1-r8/1",profile="PRIVATE_REVIEW_ONLY",previous=src.ANCHOR,
                parent_content=digest(parent),source_lock=parent["source_lock"],
                rights=parent["rights"],pins=parent["pins"],page_index=parent["page_index"],
                sources=src.PINS.copy(),values_hash=digest(parent["values"]),
                existing_fields=len(parent["journal"]),journal_hash=digest(parent["journal"]),
                register=register,decisions=decisions,approvals=batch,
                preview=preview(batch,{r["id"]:r["before"] for r in batch},set()),
                bindings=bind(old,prev,parent,spec),controls=controls(spec,batch),
                strict=parent["strict"],holds=parent["holds"],engine_input=False,game_ready=False,
                distribution="EXCLUDED",strict_approvals=0,rules_applied=0,new_applied=0)


def build():
    return assemble(*src.parent(),src.readings())


def summary(doc):
    register = doc["register"]
    approvals = doc["approvals"]
    decisions = doc["decisions"]
    return {**{k:doc[k] for k in ("profile","previous","strict","holds","engine_input","game_ready",
                                 "distribution","strict_approvals","rules_applied","new_applied",
                                 "existing_fields","values_hash")},
            "references":len(register),"untouched":sum(r["ruling"]=="RETAIN" for r in register),
            "other_deferred":120-len(decisions),"reheard":sum(not r["approved"] for r in decisions),
            "rulings":dict(Counter(r["ruling"] for r in decisions if not r["approved"])),
            "approved_links":sum(r["approved_next"] for r in register),
            "approved_fields":len(approvals),"exact":sum(a["exact"] for a in approvals),
            "agreed":sum(a["agreed"] for a in approvals),
            "existing_links":sum(r["local_applied"] for r in register)}
