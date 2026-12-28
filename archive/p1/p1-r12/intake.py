from collections import Counter
from pathlib import Path
import json
import sys

import custody as store
from custody import check, digest, unique

BASE = Path(__file__).resolve().parent
NUM = 12
LOCAL = store.LOCAL/"p1-r12"
DEST = store.directory(NUM)
PARENT = "107ded60bbea4d91410f2ffefb233c961333ce2834a5f27151f27adf12e8658e"
PINS = {}
CONTENT = "99e5d50138ca000bf9a12d76f269711b68eee21eac4fc26bfceaaf8ae6f469e4"

R10 = "47acda7a037875918259bad595636d2e4b0fd0952786eebafb6c12c2c19039ee"
SEAMS = "a87658a6df4e215ab28600a4996cb81d2e7efbd58548fb1c1437b10b88ac94f9"
MAPS = "a9c9dee15929c5e31e86facb3a7035e270abc7121aefe66a4d0245ac14d85446"
TABLES = ("seams","subjects","faces","oa","contexts","mentions","events","relations",
          "scopes","exceptions","members","register","fields","proposals","rulings")


def index(n,key):
    return unique(store.table(n,key))


def seam_index(rows):
    return unique([dict(r,id=r["seam"]+str(r["row"]).zfill(2)) for r in rows])


def geography(edges):
    raw = store.pinned(store.directory(2)/"seams.jsonl",SEAMS)
    two = seam_index([json.loads(l) for l in raw.splitlines()])
    maps = json.loads(store.pinned(store.directory(3)/"maps.json",MAPS))
    three = seam_index(maps["groups"])
    four,five,six = index(4,"edges"),unique(edges),index(6,"borders")
    check(set(two)=={s+f"{r:02}" for s in ("AB","BC","CD","DE") for r in range(1,61)}
          and set(three)=={k for k,r in two.items() if r["status"] in
                            ("CHECK_CLOSURE","UNREADABLE")} and
          set(four)=={k for k,r in three.items() if r["review"]=="HOLD"} and
          set(five)=={k for k,r in four.items() if r["review"]=="UNRESOLVED"} and
          set(six)=={k for k,r in five.items() if r["decision"] not in
                     ("KEEP_SEPARATE","CLOSED_PAIR")},"SEAMS")
    rows = []
    for k,r in sorted(two.items()):
        if k in three:
            check(three[k]["prior"]==r["status"],"MAP_PARENT")
        if k in five:
            check(five[k]["prior_hash"]==digest(four[k]),"MAP_PARENT")
        if k in six:
            check(six[k]["prior"]==digest(five[k]) and
                  not any(six[k][f] for f in ("alias_applied","create_cell","placement","movement")),
                  "MAP_PARENT")
        history = [layer[k] for layer in (two,three,four,five,six) if k in layer]
        last = len(history)+1
        decision = history[-1][{2:"status",5:"decision"}.get(last,"review")]
        slots = [k[0]+k[2:]+"33",k[0]+k[2:]+"34",k[1]+k[2:]+"01"]
        rows.append(dict(id=k,last=last,history=history,decision=decision,slots=slots,
                         probes={s:maps["probes"][s] for s in slots if s in maps["probes"]},
                         movement=False,placement=False,create_cell=False,merge=False,
                         strict="UNRESOLVED",hold="H01"))
    check(len(maps["probes"])==sum(len(r["probes"]) for r in rows)==50,"PROBES")
    return rows


def identify(entry,oa,faces):
    k = entry["id"]
    check(entry["face"] in faces and faces[entry["face"]]["subject"]==k,"FACE")
    check(entry["oa"] in oa and oa[entry["oa"]]["subject"]==k and
          oa[entry["oa"]]["side"]==entry["side"] and not entry["applied"],"ENTRY")


def chronology(event,events):
    gt,os = event["at"]
    check(type(gt) is int and type(os) is int and 1<=gt<=111 and 1<=os<=3,"DATE")
    prior = event.get("predecessors",[])
    check(len(set(prior))==len(prior) and all(k in events and events[k]["at"]<event["at"]
          for k in prior),"PREDECESSOR")
    if event["kind"]=="return":
        check(event["requires_actual_withdrawal"] and prior and
              all(events[k]["kind"]=="withdraw" for k in prior),"RETURN")
    if event["kind"]=="attach":
        check("NOT_ARRIVAL" in event["flags"],"ATTACHMENT")
    check(not event["applied"] and not event["inherit_members"],"PROPAGATION")


def timeline(subjects):
    old = index(4,"history")
    current = unique(store.table(5,"arrivals")+store.table(5,"schedule"))
    contexts,source = index(5,"contexts"),index(4,"rows")
    mentions,scopes,links = index(4,"mentions"),index(5,"scopes"),index(5,"links")
    check(contexts.keys()==source.keys() and len(contexts)==315,"CONTEXT")
    for k,r in contexts.items():
        check(not r["propagate"] and not r["applied"] and all(
              r[f]==source[k][f] for f in ("side","at","locator","kind")),"ROW")
        r["location"] = source[k]["location"]
        r["marker"] = source[k]["marker"]
        for m in r["mentions"]:
            a = mentions[m]
            check(a["row"]==k and a["at"]==r["at"] and a["side"]==r["side"] and
                  (a["subject"] in subjects or (a["subject"] is None and
                                               a["status"]=="AMBIGUOUS")),"MENTION")
        for e in r["events"]:
            check(current[e]["row"]==k,"MEMBERSHIP")
        for m,subject in r["row_exclusions"].items():
            check(m in r["mentions"] and subject in subjects,"EXCLUSION")
    check(Counter(m for r in contexts.values() for m in r["mentions"])==
          Counter(mentions.keys()),"MENTION_SET")
    for scope in scopes.values():
        check(scope["row"] in contexts and not scope["applied"] and
              all(k in subjects for k in scope["members"]) and
              all(k in current for k in scope["repeat_context"]),"SCOPE")
    removed = [r for k,r in old.items() if k not in current]
    check(len(removed)==1 and removed[0]["superseded_by"] in current,"SUPERSEDED")
    events = []
    for k,r in current.items():
        previous = old[k]
        chronology(r,current)
        check(r["subject"] in subjects and all(previous[f]==r[f] for f in
              ("at","kind","mention")),"EVENT")
        rebound = r["subject"]!=previous["subject"]
        if rebound:
            check("HQ_ONLY" in r["flags"],"REBIND")
        if r["row"] is not None:
            ctx = contexts[r["row"]]
            m = mentions[r["mention"]]
            check(k in ctx["events"] and m["id"] in ctx["mentions"] and ctx["at"]==r["at"]
                  and m["subject"]==previous["subject"] and
                  subjects[r["subject"]]["side"]==ctx["side"],"ROW_LINK")
        else:
            check(r["mention"] is None and (r.get("review")=="AFTER_REPLACEMENT" or
                  set(r.get("flags",[])) & {"OA_ONLY","OA_DEPLOYED","R2_D08"}),"NO_ROW")
        if k in links:
            link = links[k]
            check(all(link[f]==r[f] for f in ("at","subject","predecessors")) and
                  not link["inherit_members"] and not link["applied"],"GROUP")
        events.append(dict(r,prior=digest(previous),prior_subject=previous["subject"],
                           rebound=rebound,side=subjects[r["subject"]]["side"],group=links.get(k),
                           strict="UNRESOLVED"))
    check(len(events)==525 and sum(r["rebound"] for r in events)==2 and
          set(links)<=current.keys(),"EVENT_SET")
    events.sort(key=lambda r:(r["at"],r["id"]))
    relations = store.table(6,"relations")
    for r in relations:
        check(r["subject"] in subjects and not r["create_event"] and
              not r["scenario_as_event"] and r["independent_return"] is None and
              all(k in current for k in r["events"]+r.get("other_events",[])),"RELATION")
        if r["id"]=="NZ":
            check(r["requires_actual_withdrawal"] and
                  scopes[r["scope_id"]]["repeat_context"]==r["events"],"REPEAT")
        else:
            check(r["id"]=="HQ" and r["return_at"] is None,"HQ")
    return dict(events=events,contexts=list(contexts.values()),mentions=list(mentions.values()),
                scopes=list(scopes.values()),superseded=removed,relations=relations)


def roster(subjects,times,fields):
    oa,faces = index(4,"oa"),index(4,"faces")
    old,entries = index(4,"entries"),index(5,"entries")
    entities = unique(store.table(5,"entities"),"subject")
    identities = unique(store.table(6,"identities"),"subject")
    members = index(6,"members")
    events = unique(times["events"])
    observed = store.header(8)["bindings"]["observation"]
    links = unique(store.table(9,"roster"),"oa")
    check(len(oa)==len({tuple(r["locator"]) for r in oa.values()})==1033 and
          set(old)==set(entries)=={k for k,v in subjects.items() if v["scope"]=="ROW_REFERENCE"}
          and entities.keys()=={k for k,v in old.items() if entries[k]!=v},"ENTRY_SET")
    check(len(faces)==len({tuple(r["position"]) for r in faces.values()})==1014 and
          len(unique(list(entries.values()),"face"))==1011,"POSITIONS")
    for k,r in subjects.items():
        check(not r["propagate"],"INHERIT")
        r.update(entry=entries.get(k),original_entry=old.get(k),entity_review=entities.get(k),
                 identity=identities.get(k),oa_ids=[],face_ids=[],event_ids=[],strict="UNRESOLVED")
    for r in times["events"]:
        subjects[r["subject"]]["event_ids"].append(r["id"])
    for k,e in entries.items():
        identify(e,oa,faces)
        if e["start"]:
            start = events[e["start"]]
            check(start["kind"] in ("initial","arrive") and start["subject"]==k
                  and start["at"]==e["at"],"START")
        if k in entities:
            check(entities[k]["prior_hash"]==digest(old[k]),"ENTRY_PARENT")
        if k in identities:
            r = identities[k]
            check(not r["create_event"] and r["independent_arrival"] is None and
                  all(r[f]==e[f] for f in ("oa","face")) and
                  all(i in events for i in r["history"]),"IDENTITY")
    for k,r in members.items():
        check(not r["create_event"] and r["individual_at"] is None and
              r["oa"]==entries[k]["oa"] and oa[r["oa"]]["at"]==r["original_at"] and
              events[r["event"]]["at"]==r["project_parent_at"] and
              events[r["event"]]["row"]==r["context"],"MEMBER")
    for k,r in oa.items():
        s = r["subject"]
        check(r["table"] in subjects and r["side"]==subjects[r["table"]]["side"],"TABLE")
        if s is not None:
            check(s in entries and bool(r["alias"])==(entries[s]["oa"]!=k),"ALIAS")
            subjects[s]["oa_ids"].append(k)
        r["role"] = "NO_SUBJECT" if s is None else "ALIAS" if r["alias"] else "PRIMARY"
        if k==observed["origin"]["id"]:
            check(observed["subject"]==s and observed["origin"]["printed"]==r["printed"] and
                  observed["initial"]==entries[s]["start"] and not observed["applied"],"READING")
        if k in links:
            item = links[k]
            e = events[item["event"]]
            check(item["subject"]==oa[item["original"]]["subject"]==faces[item["face"]]["subject"]==s
                  and item["table"]==e["subject"]==r["table"] and item["at"]==e["at"] and
                  item["kind"]==e["kind"] and not item["applied"],"ROSTER")
            if item["attachment"]:
                a = events[item["attachment"]]
                check(a["kind"]=="attach" and a["subject"]==s and a["at"]==e["at"],"ATTACH")
        r.update(roster=links.get(k),recheck=observed if k==observed["origin"]["id"] else None)
    for k,f in faces.items():
        s = f["subject"]
        subjects[s]["face_ids"].append(k)
        f["primary"] = s in entries
        check(f["primary"]!=f["status"].startswith("SPECIAL"),"SPECIAL")
        f["slots"] = [r["slot"] for r in fields if r.get("face")==k and r["local_applied"]]
    exceptions = store.table(4,"exceptions")
    check(all(e["subject"] in subjects and e["parent"] in subjects and
              not e["applied"] and e["until"] is None for e in exceptions),"EXCEPTIONS")
    return dict(oa=list(oa.values()),faces=list(faces.values()),subjects=list(subjects.values()),
                exceptions=exceptions,members=list(members.values()))


def changes(base,ten,eleven):
    fields = store.table(9,"transcript")
    register = eleven["register"]
    rows = unique(register)
    applied = [r for r in fields if r["local_applied"]]
    check(len(unique(fields,"slot"))==31 and len(applied)==26 and
          {r["link"] for r in applied}=={r["id"] for r in register if r["applied"]} and
          all(not r["strict_approved"] and r["local_applied"]==(r["before"]!=r["value"])
              for r in fields),"TRANSCRIPT")
    edge, = [r for r in fields if r["link"]=="MAP-D"]
    check(edge["scope"]=="UNDIRECTED_EDGE" and edge["guard"]=="NO_DIRECTION"
          and not edge["propagate"],"INTERNAL_EDGE")
    proposals = [dict(base["candidate"],id=digest(base["candidate"]),stage=9)]
    for source in (ten,eleven):
        proposals.extend(dict(r,stage=source["stage"]) for r in source["candidates"])
    check(len(unique(proposals))==44 and all(not r["approved"] and not r["applied"]
          and not rows[r["link"]]["applied"] for r in proposals),"PROPOSALS")
    versions = [(7,index(7,"queue")),(8,index(8,"decisions")),(9,index(9,"decisions")),
                (10,unique(ten["decisions"])),(11,unique(eleven["decisions"]))]
    rulings = []
    for k,r in rows.items():
        history = [dict(stage=n,sha256=digest(v[k])) for n,v in versions if k in v]
        rulings.append(dict(id=k,versions=history,register_hash=digest(r),
                            slots=[x["slot"] for x in fields if x["link"]==k],
                            proposals=[x["id"] for x in proposals if x["link"]==k],
                            dependencies=[x for x in eleven["links"] if x["source"]==k],
                            propagate=False))
    return dict(register=register,fields=fields,internal_edge=edge,proposals=proposals,rulings=rulings)


def build():
    base = store.baseline()
    ten,eleven = store.archive(10,R10),store.archive(11,PARENT)
    check(eleven["parent"]==R10 and eleven["previous_register"]==digest(ten["register"]),"CHAIN")
    policy = changes(base,ten,eleven)
    seams = geography(store.table(5,"edges"))
    subjects = index(4,"subjects")
    times = timeline(subjects)
    units = roster(subjects,times,policy["fields"])
    refs = {f"{src}:{page}":h for src,pages in store.header(6)["pages"].items()
            for page,h in pages.items()}
    check(store.evidence(store.pages(),list(refs))==refs,"PAGES")
    entries = [s["entry"] for s in subjects.values() if s["entry"]]
    summary = dict(references=len(policy["register"]),unapproved=eleven["summary"]["unapproved"],
                   unreviewed=eleven["summary"]["unreviewed"],proposal_fields=len(policy["proposals"]),
                   seam_rows=len(seams),latest_border_reviews=sum(r["last"]==6 for r in seams),
                   approved_passages=sum(r["movement"] for r in seams),internal_edges=1,
                   oa_rows=len(units["oa"]),indexed_entries=len(entries),subjects=len(subjects),
                   entry_sides=dict(Counter(e["side"] for e in entries)),
                   oa_roles=dict(Counter(r["role"] for r in units["oa"])),
                   positions=len(units["faces"]),possible_faces=sum(
                       f["status"]=="POSSIBLE" for f in units["faces"]),
                   schedule_rows=len(times["contexts"]),mentions=len(times["mentions"]),
                   ambiguous_mentions=sum(m["subject"] is None for m in times["mentions"]),
                   events=len(times["events"]),kinds=dict(Counter(e["kind"] for e in times["events"])),
                   without_row=sum(e["row"] is None for e in times["events"]),
                   prior_events_replaced=len(times["superseded"]),rebounds=sum(
                       e["rebound"] for e in times["events"]),generated_events=0)
    return store.envelope(sys.modules[__name__],base,previous_register=digest(eleven["register"]),
                          summary=summary,page_hashes=refs,seams=seams,input_hashes=[SEAMS,MAPS],
                          **times,**units,**policy)


def references(doc):
    return set(doc["page_hashes"])


def views(doc):
    faces = unique(doc["faces"])
    out = {"seams.csv":store.csv_bytes(
        ["접합부","마지막 검토","판정","통행","병합"],
        ([r["id"],r["last"],r["decision"],0,0] for r in doc["seams"]))}
    for name,columns,rows,size in (
        ("timeline",["GT","OS","진영","종류","사건","대상","행","선행","실제 철수 필요"],
         [[*r["at"],r["side"],r["kind"],r["id"],r["subject"],r["row"],
           " ".join(r.get("predecessors",[])),int(r.get("requires_actual_withdrawal",False))]
          for r in doc["events"]],200),
        ("positions",["진영","대상","편제 행","실물","상태","전사 정정 수"],
         [[s["side"],s["id"]," ".join(s["oa_ids"]),f["id"],f["status"],len(f["slots"])]
          for s in doc["subjects"] for f in (faces[sid] for sid in s["face_ids"])],250)):
        for start in range(0,len(rows),size):
            out[f"{name}-{start//size+1:03}.csv"] = store.csv_bytes(columns,rows[start:start+size])
    return out
