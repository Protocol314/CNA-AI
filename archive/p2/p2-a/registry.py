"""Number and page provenance. No rule text or table cells are executed."""
from collections import defaultdict
import csv
import io
import re

import custody
from custody import check, unique

LAND = "land-rules"
ROUTES = "1274f965067e695657798de6e854456fe75a2a79c5592d2f037bfe02f9250b4b"
CHARTS = "954fb10ce9a1d87b02163cebc8ad5e2b023716fd79d565bf3734f346e11fa270"


def expand(data):
    index = {}
    for page,line in data.items():
        for token in line.split():
            m = re.fullmatch(r"([1-9][0-9]?)\.([0-9]{1,2})(?:-([0-9]{1,2}))?", token)
            check(m, "CASE_FORMAT")
            major,lo,hi = m.groups()
            check(1<=int(major)<=32 and int(lo)<=int(hi or lo) and 4<=int(page)<=45, "RANGE")
            for n in range(int(lo),int(hi or lo)+1):
                k = f"{major}.{n}"
                check(k not in index, "DUPLICATE_CASE")
                index[k] = int(page)
    return index


def reconcile(notes):
    a,b,plan = notes["A"],notes["B"],notes["plan"]
    check(a["source"]==b["source"]==LAND and a["sha256"]==b["sha256"] and
          a["pages"]==b["pages"]==list(range(1,48)), "EDITION")
    x,y = (expand(notes[name]) for name in ("id-R","id-B"))
    check({int(k) for k in notes["id-R"]}=={int(k) for k in notes["id-B"]}==set(range(4,46)), "PAGES")
    reviewed = unique(plan["reconciled"], "case")
    check({k for k in x.keys()|y.keys() if x.get(k)!=y.get(k)}==reviewed.keys(), "DISPUTE")
    for k,r in reviewed.items():
        check(k not in x and y[k]==r["page"]==45 and r["review"]=="ROOT_REREAD_ADDENDUM"
              and k in plan["addenda"], "REREAD")
        x[k] = r["page"]
    check(x==y and len(x)==982 and set(plan["addenda"])<=x.keys(), "CASE_COUNT")
    sections = [[i,x[f"{i}.0"]] for i in range(1,33)]
    focus = {k:v for k,v in x.items() if 5<=int(k.split(".")[0])<=7}
    for reading in (a,b):
        check([r[:2] for r in reading["sections"]]==sections, "SECTION")
        check(dict(reading["cases"])==focus and len(reading["cases"])==len(focus)==32,"FOCUS")
    seq = [(r[0],r[3]) for r in a["sequence"]]
    check(seq==[(r[0],r[3]) for r in b["sequence"]] and len(seq)==len(dict(seq))==40, "ORDER")
    return dict(sorted(x.items(),key=lambda p:tuple(map(int,p[0].split(".")))))


def load_csv(name, pin):
    data = custody.pinned(custody.ROOT/"harness/p0"/name,pin)
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def crosswalk(base, index):
    register = unique(base["register"])
    links = []
    routes = load_csv("decisions-2026-12-14/errata-routing.csv", ROUTES)
    for r in routes:
        if r["inventory_id"] not in {"INV-01","INV-02","INV-03","INV-04"}:
            continue
        prior = register[r["link_id"]]
        check(r["source_sha256"]==base["pins"][r["source_id"]] and
              r["base_sha256"]==base["pins"][r["base_id"]] and
              prior["strict"]==r["strict_resolution"]=="UNRESOLVED", "ROUTE")
        m = re.fullmatch(r"§([0-9]+\.[0-9]+)([a-z]\)?)?",r["locator"])
        check(m, "LOCATOR")
        k,suffix = m.groups()
        match = "SUBLABEL" if suffix else "EXACT"
        if k not in index:
            match = "EXTERNAL" if r["base_id"]!=LAND else "MISSING"
            k = k[:-1]
        check(k in index, "UNINDEXED")
        links.append(dict(id=prior["id"],index_case=k,locator=r["locator"],match=match,
                          source=r["source_id"]+":"+r["pdf_page"],base=r["base_id"]+":"+r["base_pdf"],
                          status=prior["status"],applied_private=prior["applied"],strict=prior["strict"],
                          decision=r["decision_id"],project_effect=False))
    check(len(unique(links))==85,"LINK_COUNT")
    charts = []
    for r in load_csv("2026-12-14/common-chart-index.csv", CHARTS):
        k = r["case_ref"].removeprefix("§")
        if int(k.split(".")[0])>32:
            continue
        prefix = k if k in index else (k[:-1] if k[:-1] in index else k.split(".")[0]+".0")
        check(prefix in index and r["status"]=="INDEX_ONLY","CHART")
        charts.append(dict(id=r["case_ref"],index_case=prefix,match="EXACT" if k in index else "EXTERNAL",
                           source=r["source_id"]+":"+r["index_pdf_page"],listed_page=r["listed_page"],
                           status="INDEX_ONLY",strict="UNRESOLVED"))
    check(len(unique(charts))==26, "CHART_COUNT")
    return links,charts


def build(base, notes, pages):
    index = reconcile(notes)
    plan = notes["plan"]
    check(base["pins"][LAND]==notes["A"]["sha256"], "SOURCE")
    inv = unique(base["inventory"])
    links,charts = crosswalk(base,index)
    refs = defaultdict(list)
    tables = defaultdict(list)
    for r in links:
        refs[r["index_case"]].append(r["id"])
    for r in charts:
        tables[r["index_case"]].append(r["id"])
    sections = {i:title for i,_,title in notes["A"]["sections"]}
    printed = {r[0]:r for r in notes["A"]["sequence"]}
    nodes = []
    scope = notes["scope"]
    issues = []
    plan_nodes = unique(plan["nodes"])
    check(printed.keys()=={k for k,n in plan_nodes.items() if k==n["printed_ref"]}, "PRINTED")
    check(scope["holds"].keys()==base["holds"].keys() and
          all(set(keys)<=plan_nodes.keys() for keys in scope["holds"].values()),"HOLD_MAP")
    for r in plan["issues"]:
        check(r["status"]=="UNRESOLVED" and set(r["cases"])<=index.keys() and
              set(r["nodes"])<=plan_nodes.keys(),"ISSUE")
        sources = {index[ref] for ref in r["cases"]}
        sources.update(printed[plan_nodes[key]["printed_ref"]][3] for key in r["nodes"])
        issues.append(dict(**r,owner="source_check",requires=scope["requires"][r["id"]],
                           pages=sorted(sources),effect="BLOCKED"))
    check(unique(issues).keys()==scope["requires"].keys(),"ISSUE_COVERAGE")
    controls = []
    for control in scope["controls"]:
        k = control["case"]
        span = [index[k],index[k]+1] if k in {"5.2","6.17"} else [index[k]]
        controls.append(dict(**control,pages=span,executable=False,review="ROOT_SCOPE_NOTE"))
    check(unique(controls,"case").keys()==dict(notes["A"]["cases"]).keys(),"CONTROL_COVERAGE")
    by_case = defaultdict(list)
    for n in plan["nodes"]:
        k = n["id"]
        key,label,summary,page = printed[n["printed_ref"]]
        direct = key==k
        cases = list(dict.fromkeys(["5.2",*n["refs"]]))
        check(set(cases)<=index.keys(), "NODE_SOURCE")
        for ref in cases:
            by_case[ref].append(k)
        nodes.append(dict(**n,kind="PRINTED" if direct else "DERIVED",
                          label=label if direct else k,summary=summary if direct else "",
                          page=page,rule_ids=["LAND-"+ref for ref in cases],
                          holds=[key for key,targets in scope["holds"].items() if k in targets],
                          issues=[t["id"] for t in issues if k in t["nodes"]],
                          structure_status="SPECIFIED",strict="BLOCKED",effects="UNIMPLEMENTED"))
    rules = []
    for k,page in index.items():
        major = int(k.split(".")[0])
        group = inv["INV-01" if major<=4 else "INV-02" if major<=7 else
                    "INV-03" if major<=31 else "INV-04"]
        variant = major==32
        check(group["sources"][LAND]==base["pins"][LAND] and group["strict"]=="BLOCKED","GROUP")
        ids = ["id-B","ROOT-REREAD" if k in {r["case"] for r in plan["reconciled"]} else "id-R"]
        if 5<=major<=7 or k.endswith(".0"):
            ids += ["A","B"]
        rules.append(dict(rule_id="LAND-"+k,source_id=LAND,source_hash=base["pins"][LAND],
                          case=k,case_id=k,section=major,section_label=sections[major],
                          page=page,page_hash=pages[f"{LAND}:{page}"],table_ref=tables[k],
                          sha256=base["pins"][LAND],table_id=tables[k],
                          origin="ADDENDUM" if k in plan["addenda"] else "BODY",inventory=group["id"],
                          modules=["land","simplified"] if variant else ["land"],
                          applies_if="VARIANT_ONLY" if variant else "LAND_REVIEW",
                          profiles={"FULL-STRICT":"not_applicable" if variant else "blocked",
                                    "DEV-LAND-TRACE":"applicable" if by_case[k] else "not_applicable"},
                          status="COLLECTED",review_status="NUMBER_PAGE_ONLY",strict="UNRESOLVED",
                          adr_id=group["decisions"],adr_scope="INVENTORY",spec_path="p2-a/DESIGN.md",
                          test_ids=["Review.test_index"]+(["Review.test_graph"] if by_case[k] else []),
                          reviewer_ids=ids,extraction_method="VISUAL",license_status="PRIVATE_ONLY",
                          links=refs[k],nodes=by_case[k],issues=[t["id"] for t in issues if k in t["cases"]]))
    return dict(rules=rules,controls=controls,nodes=nodes,edges=plan["edges"],links=links,charts=charts,issues=issues,
                reconciled=plan["reconciled"],hooks=plan["hooks"])
