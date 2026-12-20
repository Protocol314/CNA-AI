"""BN. Review two dated limits independently and replay the sole HQ removal."""
from collections import Counter
from itertools import combinations_with_replacement
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import LOCAL, _raw, index, rows
from land_mixed import _read
from land_siting import archive, sources
from land import garrison, hierarchy, organization
from land.kernel import digest, require

_BK = "5ecf86902a8781933ab09b899d50df949041642eca005cf0149da410e89be714"
_A = "b9d5d2919b7caa2ddf9d99e0685f15f8bc2dcec9512a3f96f88e7055dcc2919b"
_B = "87ced8ea12227b233992d767189f61574d82da45816459874a9bb5ae93e5165a"


def chart_sources():
    proof = sources()
    chart, = (LOCAL/"originals").rglob("*ChartsBoth*.pdf")
    proof["charts-shared"] = index("sources",13)["charts-shared"]["sha256"]
    _raw(chart,proof["charts-shared"])
    return proof


def raw():
    proof = chart_sources()
    a,b = [_read("p2-bn/special-"+k,p) for k,p in zip("ab",(_A,_B),strict=True)]
    # The specific correction does not discuss counting. The general rule does.
    require(a["changes"] == [True,True,True] and b["changes"] == [True,True,None]
            and a == b | {"changes":a["changes"]},"BN_READING")
    choices = archive("BK",_BK)
    src = choices[0]["proposed"]
    issues = rows("exceptions")
    subjects,faces,records,contexts = map(index,("subjects","faces","events","contexts"))
    base, = {q["parent"] for q in issues}
    key, = subjects[base]["event_ids"]
    face, = subjects[base]["face_ids"]
    h = records[key]
    assigned = sorted(q["subject"] for q in issues)
    require(len(issues) == len(set(assigned)) == 2 and h["kind"] == "initial"
            and h["subject"] == base and h["at"] == [1,1] and h["side"] == "CW"
            and faces[face]["status"] == "SPECIAL_SINGLE" and faces[face]["subject"] == base
            and all(q["source"] == "OA-2" and q["at"] == h["at"] and q["until"] is None
                    and not q["applied"] for q in issues)
            and not index("findings",13)["H03"]["released"],"BN_PAIR")
    locators = [subjects[k]["locator"] for k in assigned]
    require(all(addr[:3] == ["charts-cw",11,2] for addr in locators)
            and sorted(addr[3] for addr in locators) == a["assigned"],"BN_OA")
    row = contexts[h["row"]]
    site, = row["location"]
    attached = {records[k]["subject"] for k in row["events"] if records[k]["kind"] == "attach"}
    present = {k for k,u in src.items() if u["row"] == h["row"]}
    require(len(attached) == 3 and attached.isdisjoint(assigned)
            and present == attached.union(assigned),"BN_LOCATION")
    units = {}
    for k in present:
        u = src[k]
        require(all(x["proposed"][k] == u for x in choices)
                and u["side"] == "CW" and u["main"] == site and faces[u["physical"]]["subject"] == k,
                "BN_LINK")
        units[k] = dict(physical=u["physical"],site=site,kind="infantry",side="CW",level="battalion",
                        attached=base if k in attached else None,
                        assigned=base if k in assigned else None)
    return dict(proof=digest([proof,_BK,_A,_B]),base=base,physical=face,units=units,site=site,
                assigned=assigned,shift=a["shift"],dissolve=a["dissolve"],chart=a["chart"])


def _test_limit(v,subset,chart):
    """Independent AO capacity pass for the same verified assignment pair."""
    units = {k:dict(r,at=r["site"]) for k,r in v["units"].items()}
    base = v["base"]
    units[base] = dict(assigned=None,attached=None,level="brigade",kind="hq",side="CW",at=v["site"])
    caps = {k:dict(total=0,slots={},extra={}) for k in units}
    types = ("tank","gun","recce","infantry","other")
    limits = dict(zip(types,chart[2:]+[None],strict=True))
    caps[base] = dict(total=chart[1],slots=dict(infantry=len(v["assigned"])),
                      extra={k:n if n is not None else chart[1] for k,n in limits.items()})
    try:
        result = organization.capacity(units,caps,[])
    except ValueError as exc:
        require(str(exc) in ("AO_EXTRA","AO_TOTAL"),"BN_AO_REJECT")
        return False
    require(len(result[base]["extra"]) == len(subset),"BN_AO_COUNT")
    return True


def _combinations(src):
    results = Counter()
    for size in range(max(c[1] for c in src["chart"])+2):
        for kinds in combinations_with_replacement(("tank","gun","recce","infantry","other"),size):
            units = {k:dict(src["units"][k],attached=src["base"]) for k in src["assigned"]}
            for i,kind in enumerate(kinds):
                key = "trial"+str(i)
                units[key] = dict(physical=key,assigned=None,attached=src["base"],site=src["site"],
                                  side="CW",level="battalion",kind=kind)
            v = src | {"units":units}
            q = garrison.project(v,v["shift"]+[0],assault=False,expected=digest(v))
            expected = [_test_limit(v,kinds,c) for c in v["chart"]]
            require([not findings for findings in q["findings"]] == expected
                    and q["capacity"] == ("WITHIN" if all(expected) else
                        "EXCESS" if not any(expected) else "UNRESOLVED"),"BN_COMPARE")
            results[q["capacity"]] += 1
    return dict(results)


def run():
    v = raw()
    pin = digest(v)
    base = v["base"]
    single = {k:dict(u,at=u["site"]) for k,u in v["units"].items()}
    single[base] = dict(assigned=None,attached=None,level="brigade",kind="hq",side="CW",at=v["site"])
    cut = v["dissolve"]+[1]
    review = organization.dissolve(single,[base],cut[:2]+[2,1],confirmed=True)
    samples,modes = [],Counter()
    for gt in range(1,112):
        for os in (1,2,3):
            for t in (0,1):
                at = [gt,os,t]
                ans = garrison.project(v,at,assault=False,expected=pin)
                mode = "RETIRED" if at >= cut else "GARRISON" if at[:2] < v["shift"] else "MOBILE"
                require(ans["mode"] == mode and ans["capacity"] ==
                        ("INACTIVE" if at >= cut else "WITHIN"),"BN_PHASE")
                links = hierarchy.snapshot(single,review["events"],[gt,os,t+1,1])
                require(all(links[k][r] == u[r] for k,u in ans["survivors"].items()
                            for r in ("assigned","attached")) and not ans["approved"]
                        and not ans["independent"],"BN_STALE")
                samples.append([at,ans])
                modes[mode] += 1
    summary = _combinations(v)
    records = [v,samples,summary]
    return dict(anchor=digest(records),windows=len(samples),modes=dict(modes),
                assigned=len(v["assigned"]),attached=len(v["units"])-len(v["assigned"]),
                mixed=sum(len(x["findings"]) == 2 for _,x in samples),tested=summary,
                detached=sum(len(x["detached"]) for _,x in samples),held=len(samples[-1][1]["held"]),
                approved=0),records
