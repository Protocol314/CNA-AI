"""A separate, host-certified III.C.1 snapshot. No phase skip from III.H."""
from custody import check,digest

ACTIONS = ("ROSTER","CASUALTIES","ATTACH","ASSIGN","REPLENISH")


def run(rules):
    import org_j as org
    cw,hq,node = "CW","hq","III.C.1"
    members = tuple(org.Counter(k,cw,"x",6,6,hq,hq) for k in "abc")
    lot = org.Pool("lot",cw,"x","c",2)
    state = org.setup((org.Counter(hq,cw,"x",1,1,slots=3),*members,
                       org.Counter("r",cw,"x",6,6)),eligible=(("r",hq),),pools=(lot,))
    rows = []
    for action in ACTIONS:
        if action=="CASUALTIES":
            state = org.losses(state,(("a",6),("c",4)))
        if action in ("ATTACH","ASSIGN"):
            state = org.reorganize(state,cw,node,((action,"r",hq),),rules)
        if action=="REPLENISH":
            state = org.replenish(state,cw,node,"c","lot",2,rules)
        try:
            stack = org.brigade_stack(state,hq,2)
        except ValueError as exc:
            check(action=="ATTACH" and str(exc)=="UNRESOLVED_PROVISIONAL_SIZE","SIZE")
            stack = None
        units = {u.key:dict(toe=u.toe,spent=u.spent,assigned=u.assigned,attached=u.attached)
                 for u in state.counters}
        rows.append(dict(action=action,units=units,stack=stack,stock=state.pool("lot").amount))
    return rows


def audit(rules,rows):
    """Rebuild each row from cumulative losses, replacements and contact costs."""
    price = rules["attach"][1]
    want = []
    for i,action in enumerate(ACTIONS):
        units = {}
        for k in ("hq","a","b","c","r"):
            n = 1 if k=="hq" else 6
            if i and k in ("a","c"):
                n = 0 if k=="a" else 2+2*(i==4)
            saved = k in "abc" and n>0
            assigned = "hq" if saved or k=="r" and i>=3 else ""
            attached = "hq" if saved or k=="r" and i>=2 else ""
            cost = (price if i>=2 and k in ("r","hq") else 0)+int(i==4 and k in ("c","hq"))
            units[k] = dict(toe=n,spent=cost,assigned=assigned,attached=attached)
        want.append(dict(action=action,units=units,stack=(2,1,None,2,2)[i],stock=2*int(i<4)))
    check(digest(want)==digest(rows),"DRILL")
    return digest(want)
