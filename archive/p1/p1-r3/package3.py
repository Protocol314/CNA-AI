"""Produce a deterministic private review, with no effect on the game engine."""
from collections import defaultdict, Counter

import lineage as lin
import catalog
import identity
import joins
import markers


def index_pages(errata, people, pins):
    pages = defaultdict(set)
    for key,nums in lin.review.PAGES.items():
        pages[key].update(nums)
    for item in errata:
        pages[item["source_id"]].add(item["pdf_page"])
        pages[item["base_id"]].add(item["base_pdf"])
        for src,n in (item["context"] or {}).get("sources",[]):
            pages[src].add(n)
    for item in people["observations"].values():
        pages[item["source_id"]].add(item["pdf_page"])
    lin.exact(dict(pages),pins)
    index = lin.inputs.page_hashes()
    return {k:{str(n):index[k,n] for n in sorted(nums)} for k,nums in pages.items()}


def build():
    old, pins, editions = lin.sources()
    data, hashes = lin.batches()
    err = catalog.compare(catalog.queue(old,pins), data["A","errata"]["rows"],data["B","errata"]["rows"])
    boundary = joins.audit(old,data["R","maps"],data["M","maps"])
    people = identity.index(data["R","roster"],data["O","roster"],old["roster"],pins,editions)
    subjects = markers.build(people,pins["charts-cw"])
    return {"schema":"private.references/3","profile":"PRIVATE-STAGING","game_ready":False,
            "strict":"BLOCKED","applied":0,"previous":lin.ANCHOR,"holds":old["holds"],
            "pins":pins,"editions":editions,"license_status":"USER_ATTESTED_PRIVATE_ONLY",
            "rights":lin.inputs.RIGHTS,"source_lock":lin.inputs.LOCK,"page_index":lin.inputs.PAGE_INDEX,
            "pages_gray72":index_pages(err,people,pins),"readings":hashes,"extra_readings":markers.WORK,
            "routes":lin.inputs.ROUTES,"decisions":lin.D05,"links":lin.LINKS,"edition_index":lin.EDITION,
            "extraction_method":"VISUAL","queue_sha256":lin.QUEUE,"errata":err,
            "roster":people,"maps":boundary,"first_subjects":subjects}


def summarize(doc):
    subjects = doc["first_subjects"]
    return {"profile":doc["profile"],"strict":doc["strict"],"applied":doc["applied"],
            "game_ready":doc["game_ready"],"holds":doc["holds"],"sources":len(doc["pins"]),
            "pages_including_prior":sum(map(len,doc["pages_gray72"].values())),
            "map":joins.summary(doc["maps"]),"identity":identity.summary(doc["roster"]),
            "first_subjects":dict(Counter(x["status"] for x in subjects)),
            "printed_backrefs":sum("printed_backref" in x for x in subjects),
            "errata":catalog.summary(doc["errata"])}
