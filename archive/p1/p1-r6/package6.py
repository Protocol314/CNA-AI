"""Pinned, append-only P1-R6 evidence package."""
from collections import Counter
from functools import lru_cache

import source6 as src
from source6 import check, digest
import roster6
import borders6
import clearance

STAGES=(("sources","reprints"),("identities","members","relations"),
        ("borders",),("decisions","plan"))
TABLES=tuple(t for stage in STAGES for t in stage)
INPUT="652ac7552292107360650c83dc36236dea13340b28ac25374a9864ab8f53e0ce"


def assemble(old,prev,raw):
    check(digest(old)==src.package5.R4_DIGEST and digest(prev)==src.R5_DIGEST,"LINEAGE")
    pins,refs,reprints,pages=src.material(prev,raw)
    doc=dict(schema="private.references/6",profile="PRIVATE-STAGING",strict="BLOCKED",
             game_ready=False,applied=0,strict_approvals=0,previous=src.ANCHOR,
             rights=prev["rights"],source_lock=prev["source_lock"],page_index=prev["page_index"],
             holds=prev["holds"],readings=src.READERS.copy(),public_index=src.PUBLIC,pins=pins,
             pages=pages,sources=refs,reprints=reprints,sources_approved=False,engine_input=False,
             decision_register=prev["decisions"],routes=prev["routes"],license_status=prev["license_status"])
    doc["identities"],doc["members"],doc["relations"]=roster6.cases(old,prev,raw)
    doc["borders"]=borders6.compare(prev,raw)
    dd,pp=clearance.adjudicate(prev,raw,pages)
    doc["decisions"],doc["plan"]=dd,pp
    doc["preview"]=clearance.exercise(clearance.approved_batch(dd,pp))
    for name in TABLES:
        rows=doc[name]
        check(len({r["id"] for r in rows})==len(rows)>0,"TABLE")
        check(not any(r.get("applied") or r.get("strict_approved") or r.get("create_event")
                      for r in rows),"EFFECTS")
    check(set(doc["holds"].values())=={"UNRESOLVED"} and len(doc["holds"])==6,"HOLDS")
    check(digest(raw)==INPUT,"READBACK")
    return doc


def build():
    return assemble(*src.previous(),src.readings())


@lru_cache(maxsize=1)
def baseline():
    return digest(build())


def validate(doc):
    check(digest(doc)==baseline(),"CHANGED")


def summarize(doc):
    def stats(key,field):
        return dict(Counter(r[field] for r in doc[key]))
    matrix={r["id"]:r["disposition"] for r in doc["decisions"]}
    return {**{k:doc[k] for k in ("profile","strict","game_ready","applied","holds","strict_approvals",
                                  "engine_input","sources_approved","preview")},
            "counts":{t:len(doc[t]) for t in TABLES},
            "ids":stats("identities","review"),"relations":stats("relations","review"),
            "borders":stats("borders","review"),"outer":stats("borders","outer"),
            "low_contrast":sum(e["low_contrast"] for e in doc["borders"]),
            "decisions":stats("decisions","disposition"),
            "checked_positions":dict(Counter(matrix[p["link"]] for p in doc["plan"])),
            "references_with_preview":len({p["link"] for p in doc["plan"]}),
            "page_references":sum(map(len,doc["pages"].values())),
            "distinct_page_images":len({h for v in doc["pages"].values() for h in v.values()}),
            "core_files":len(doc["pins"]),"local_approved":sum(r["local_approved"] for r in doc["decisions"])}
