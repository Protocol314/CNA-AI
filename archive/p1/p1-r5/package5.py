"""Reproducible private overlays, no engine writes."""
from collections import Counter
from functools import lru_cache

import source5 as src
from source5 import check, digest
import entities5
import seams5
import timeline5
import ledger

STAGES=(("entities","entries"),("edges",),("links","schedule","scopes","arrivals","contexts"),
        ("errata","checks"))
TABLES=tuple(t for group in STAGES for t in group)
R4_DIGEST="80457eee51a9c55519a0f441aff192f459f726e6a8a364f400e221b2568b24e5"
RAW_DIGEST="3c570dba098c8299db5d07b2ff54a186832ca5547e24021b73dde229bd51a0fd"


def assemble(old,raw):
    src.validate_sources(old,raw)
    arch=src.archived()
    doc={k:old[k] for k in ("rights","decisions","pins","editions","source_lock",
                            "license_status","page_index","routes","holds")}
    doc.update(schema="private.references/5",profile="PRIVATE-STAGING",strict="BLOCKED",
               game_ready=False,applied=0,previous=src.ANCHOR,readings=src.pins(),
               pages=src.pages(old,arch[2]))
    doc["entities"],doc["entries"]=entities5.confirm(old,raw)
    doc["edges"]=seams5.edges(old,raw,arch)
    doc["links"],doc["schedule"],doc["scopes"],doc["arrivals"]=timeline5.establish(old,raw)
    doc["contexts"]=timeline5.contexts(old,doc["arrivals"],doc["schedule"],doc["scopes"],doc["entities"])
    doc["errata"],doc["checks"]=ledger.docket(old,raw,arch,doc["entities"],doc["pages"])
    for table in TABLES:
        rows=doc[table]
        check(len({r["id"] for r in rows})==len(rows)>0,"UNIQUE")
        check(not any(r.get("applied") or r.get("approved") for r in rows),"NOT_AUTHORIZED")
    check(all(v=="UNRESOLVED" for v in doc["holds"].values()) and len(doc["holds"])==6,"HOLDS")
    check(len(doc["entries"])==1011 and len(doc["checks"])==19,"COVERAGE")
    covered=[m for r in doc["scopes"] for m in r["mentions"]]
    covered.extend(r["rule"]["mention"] for r in doc["entities"] if r["review"]=="PROJECT_MATCH")
    check(len(set(covered))==len(covered)==14 and
          set(covered)=={r["id"] for r in old["mentions"] if r["status"]=="AMBIGUOUS"},"AMBIGUOUS")
    check(digest(old)==R4_DIGEST and digest(raw)==RAW_DIGEST,"OBSERVATIONS")
    return doc


def build():
    return assemble(src.previous(),src.readings())


@lru_cache(maxsize=1)
def reference_hash():
    # Only the digest is cached, never an editable graph supplied by a caller.
    return digest(build())


def validate(doc):
    check(digest(doc)==reference_hash(),"REBUILD")


def summarize(d):
    def counts(table,key="review"):
        return dict(Counter(r[key] for r in d[table]))
    return {**{k:d[k] for k in ("profile","strict","game_ready","holds","applied")},
            "pages":sum(map(len,d["pages"].values())),"sources":len(d["pins"]),
            "counts":{t:len(d[t]) for t in TABLES},
            **{t:counts(t) for t in ("entities","entries","edges","links","schedule","scopes","errata")},
            "events":counts("schedule","kind"),"onsets":counts("arrivals","kind"),
            "exclusions":{k:sum(len(r["row_exclusions"]) for r in d["contexts"] if r["kind"]==k)
                          for k in ("INITIAL","ARRIVE","WD","RTN")},
            "cell_numbers":dict(Counter(c["number"] for r in d["edges"] for c in r["cells"])),
            "closure_pending":sum(r["closure_pending"] for r in d["edges"]),
            "locations":counts("edges","decision"),
            "preview_references":sum(bool(r["operations"]) for r in d["errata"]),
            "errata_prior":counts("errata","prior"),
            "approvals":sum(r["approved"] for r in d["errata"]),
            "reread":sum(bool(r["recheck"]) for r in d["errata"])}
