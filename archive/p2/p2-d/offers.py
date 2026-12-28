"""Small deterministic command candidates for the five authorized examples.

Generate from the requesting side's view and the public grid only. Session
validates each candidate with the command rules before releasing it.
"""
from itertools import product


def _split(key, unit, target):
    card = unit["card"]
    pool = card["toe"]
    if unit["pinned"] or unit["retreated"] or unit["position"]=="BACK" or not target:
        yield ((key,"","WITHHOLD",pool),)
        return
    for close in range(pool,-1,-1):
        for anti in range((pool-close if card["anti"] else 0)+1):
            yield tuple((key,h,r,n) for h,r,n in (
                (target,"CLOSE",close),(target,"ANTI",anti),("","WITHHOLD",pool-close-anti)) if n)


def propose(view, grid):
    own = view["own"]
    guns = [k for k,u in own.items() if u["card"]["kind"]=="gun"]
    targets = sorted(view["targets"])
    for action in view["actions"]:
        if action=="POSITION":
            for choices in product(("FRONT","BACK"),repeat=len(guns)):
                yield action,tuple(zip(guns,choices))
        elif action=="BARRAGE":
            yield action,()
            for k in guns:
                pool = own[k]["card"]["toe"]
                for splits in product(range(pool+1),repeat=len(targets)):
                    if 0<sum(splits)<=pool:
                        yield action,tuple((k,t,n) for t,n in zip(targets,splits) if n)
        elif action=="PASS":
            yield action,()
        elif action=="RETREAT":
            for k,u in own.items():
                for h in sorted(grid.tiles):
                    if grid.adjacent(u["at"],h):
                        yield action,((k,(h,)),)
        elif action=="ASSIGN":
            def target(unit):
                if not view["orders"]:
                    return unit["at"]
                order, = view["orders"]
                if order["kind"]=="ASSAULT" and order["target"] in view["targets"].values():
                    return order["target"]
                return ""
            pools = [_split(k,u,target(u)) for k,u in own.items()]
            for shares in product(*pools):
                yield action,tuple(row for group in shares for row in group)
