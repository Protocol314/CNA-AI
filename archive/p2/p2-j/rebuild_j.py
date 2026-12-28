"""Counterfactual III.C.1 snapshots bound to two audited survivor rosters.

No turn advancement. A fresh window and paid, trained pool are scenario
inputs. If a change in SP needs a new stacking ruling, publish no change.
"""
from custody import check,digest


def snapshots(rules,episodes):
    import org_j as org
    items = []
    for episode in episodes:
        if episode["id"] not in ("reduced","relief"):
            continue
        units = episode["closing"]["units"]
        u = units["b"]
        check(u["side"]=="CW" and u["size"]=="company" and u["stack"]==0,"RECIPIENT")
        at = u["at"]
        start = org.setup((org.Counter("b","CW",at,u["maximum"],u["toe"]),),
                          pools=(org.Pool("reserve","CW",at,"b",2),))
        proposal = org.replenish(start,"CW","III.C.1","b","reserve",2,rules)
        used = sum(v["stack"] for v in units.values() if v["at"]==at)
        extra = int(not org.shell(proposal,"b"))
        limit = rules["terrain"]["clear"][3]
        ok = used+extra<=limit
        published = proposal if ok else start
        member = published.unit("b")
        items.append(dict(id=episode["id"],source=episode["hash"],node="III.C.1",at=at,
                          status="APPLIED_DEV" if ok else "UNRESOLVED_REBUILD_CAPACITY",
                          before=used,requested=used+extra,limit=limit,after=used+extra*ok,
                          toe=member.toe,stock=published.pool("reserve").amount,spent=member.spent,
                          size="company" if org.shell(published,"b") else "battalion"))
    return items


def audit(rules,episodes,rows):
    by_name = {e["id"]:e for e in episodes}
    capacity = rules["terrain"]["clear"][3]
    want = []
    for name in ("reduced","relief"):
        e = by_name[name]
        roster = e["closing"]["units"]
        b = roster["b"]
        check((b["toe"],b["maximum"],b["stack"])==(1,4,0),"RECIPIENT")
        old = sum(u["stack"] for u in e["closing"]["segment"]["units"] if u["at"]==b["at"])
        full = old==capacity
        check(full==(name=="reduced"),"LOAD")
        want.append(dict(id=name,source=e["hash"],node="III.C.1",at=b["at"],
                         status="UNRESOLVED_REBUILD_CAPACITY" if full else "APPLIED_DEV",
                         before=old,requested=old+1,limit=capacity,after=old+int(not full),
                         toe=1 if full else 3,stock=2 if full else 0,spent=0 if full else 1,
                         size="company" if full else "battalion"))
    check(digest(rows)==digest(want),"REBUILD")
    return digest(rows)
