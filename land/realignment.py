"""CL. Dated attachment limits, voluntary adjustments and two kinds of HQ exit."""
from collections import Counter
from copy import deepcopy

from . import engine, garrison, organization
from .kernel import digest, require
from .schedule import _date, _ids


def _limits(v,at,policy):
    earlier,later = v["chart"]
    text = later if at[:2] >= v["shift"] else earlier
    table = later if at[0] >= later[0] else earlier
    return [text,table] if policy=="AGREE" else [text if policy=="UNIT" else table]


def _shortage(counts,limit):
    by_class = {k:counts[k]-n for k,n in zip(garrison._CLASSES,limit[2:],strict=True)
                if n is not None and counts[k]>n}
    return max(sum(by_class.values()),counts.total()-limit[1]),by_class


def audit(v,at,*,policy,expected):
    require(policy in ("UNIT","TABLE","AGREE"),"CL_POLICY")
    r = garrison.project(v,at,assault=False,expected=expected)
    if r["mode"]=="RETIRED":
        return dict(result="INACTIVE",minimum=None,must={},extras=[])
    counts = Counter(v["units"][k]["kind"] for k in r["extras"])
    variants = [_shortage(counts,limit) for limit in _limits(v,at,policy)]
    within = [n==0 for n,_ in variants]
    outcome = "WITHIN" if all(within) else "UNRESOLVED" if any(within) else "EXCESS"
    same = all(q==variants[0] for q in variants)
    return dict(result=outcome,minimum=variants[0][0] if same else None,
                must=variants[0][1] if same else {},extras=r["extras"])


def _members(v):
    base = v["base"]
    units = {}
    for k,u in v["units"].items():
        # Keep unrelated higher formations outside this single-HQ calculation.
        units[k] = dict(side=u["side"],at=u["site"],kind=u["kind"],level=u["level"],
                        assigned=base if u["assigned"]==base else None,
                        attached=base if u["attached"]==base else None)
    units[base] = dict(side="CW",level="brigade",kind="hq",at=v["site"],assigned=None,attached=None)
    return units


def _prior(boundary):
    gt,os = boundary
    at = [gt,os-1] if os>1 else [gt-1,3]
    _date(at)
    return at


def rehearse(v,removed,*,expected):
    """Test an explicit minimal release in the last preceding organization window."""
    require(type(v) is dict and set(v)=={"post","policy","rules","people"} and
            digest(v)==expected and v["policy"] in ("UNIT","TABLE"),"CL_INPUT")
    choice = _ids(removed)
    require(type(v["rules"]) is dict and
            {"attach","detach","collapse","bonus_limit","static_cpa"} <= v["rules"].keys(),
            "CL_RATES")
    post,policy = v["post"],v["policy"]
    garrison._verify(post)
    pin = digest(post)
    when = post["shift"] if policy=="UNIT" else [post["chart"][1][0],1]
    prior = _prior(when)
    before = audit(post,prior+[1],policy=policy,expected=pin)
    forecast = audit(post,when+[0],policy=policy,expected=pin)
    require(before["result"]=="WITHIN" and len(choice)==forecast["minimum"]
            and choice<=set(forecast["extras"]),"CL_RELEASE")
    base,units,people = post["base"],_members(post),v["people"]
    require(type(people) is dict and people.keys()==units.keys(),"CL_PEOPLE")
    for k,p in people.items():
        require(type(p) is dict and p.keys()=={"cpa","spent","cohesion","training"},"CL_ACCOUNT")
        units[k].update(p)
    limits = post["chart"][0]
    caps = {k:dict(total=0,slots={},extra={}) for k in units}
    caps[base] = dict(total=limits[1],slots={"infantry":len(post["assigned"])},
                      extra={k:limits[1] if n is None else n for k,n in
                             zip(garrison._CLASSES+("other",),limits[2:]+[None],strict=True)})
    start = organization.opening(units,caps,v["rules"],actor="CW",clock=prior+[1],window="ORG")
    h = engine.Engine(organization.name,start,0)
    for k in removed:
        h.submit("r"+str(h.version),h.version,"CW","DETACH",[k])
    h.submit("close",h.version,"CW","END",[])
    updated = deepcopy(post)
    for k in removed:
        require(h.state["units"][k]["attached"] is None,"CL_MISSED")
        updated["units"][k]["attached"] = None
    after = audit(updated,when+[0],policy=policy,expected=digest(updated))
    require(after["result"]=="WITHIN","CL_CLASS")
    return dict(bundle=h.checkpoint(),before=before,forecast=forecast,after=after,
                post=updated,at=when,approved=False)


def exit_post(v,at,*,cause,lost,expected):
    """Compare a scheduled disbandment with independently established elimination.

    The event list concerns the outgoing HQ only. No action points are inferred
    for forced detachment and no survivor acquires an assignment automatically.
    """
    garrison.project(v,at,assault=False,expected=expected)
    casualties = _ids(lost)
    disband = cause=="DISBAND"
    cut = v["dissolve"]+[1]
    require((disband and at==cut and not casualties) or
            (cause=="ELIMINATED" and at<cut and casualties<=v["units"].keys()),"CL_EXIT")
    base = v["base"]
    tree = organization.dissolve(_members(v),[base],at[:2]+[at[2]+1,1],confirmed=True)
    survivors = {k:deepcopy(u) for k,u in v["units"].items() if k not in casualties}
    ended,detached = [],[]
    for k,u in survivors.items():
        if u["assigned"]==base:
            ended.append(k)
            u["assigned"] = None
        if u["attached"]==base:
            detached.append(k)
            u["attached"] = None
        require(all(tree["units"][k][link] is None for link in ("attached","assigned")),
                "CL_PARENT")
    return dict(independent=[] if disband else sorted(ended),held=sorted(ended) if disband else [],
                detached=sorted(detached),survivors=survivors,events=tree["events"],
                cost=None,approved=False)
