"""Independent checks for response triggers, paths and guard releases."""
from copy import deepcopy
from fractions import Fraction

import board
import check_convoy_w
from custody import canonical,check
import escape_o


MAX_PATH = 3


# The second reading uses the clear-map ledger directly. It does not run
# board.move, board.react, the debit routines, or the legal-action generator.
def _control(grid,units,rules,side,at):
    groups = {}
    for u in units.values():
        h = u["at"]
        if u["side"]!=side and grid.adjacent(h,at) and u["cohesion"]>rules["collapse"]:
            size,power = groups.get(h,(0,0))
            groups[h] = size+u["stack"],power+u["toe"]
    return any(n>rules["zoc_stack"] and p>=rules["zoc_strength"] for n,p in groups.values())


def audit_triggers(before,after,q,rules,key,assault=""):
    grid = escape_o._grid(q["state"]["layout"])
    units = before["units"]
    mover = after["units"][key]
    check(key not in before["guards"] and units[key]["side"]==mover["side"]
          and grid.adjacent(units[key]["at"],mover["at"])
          and after["moved"] and after["moved"][-1]==key,"Z_AUDIT_TRIGGER")
    check(assault=="" or units[assault]["side"]!=mover["side"]
          and grid.adjacent(units[assault]["at"],mover["at"]),"Z_AUDIT_ASSAULT")
    found = []
    for k,u in units.items():
        if (u["side"]==mover["side"] or not grid.adjacent(mover["at"],u["at"])
                or k not in before["guards"] and k not in before["motorized"]
                or u["cohesion"]<=rules["collapse"] or not u["cpa"]
                or any(k in edge for edge in before["engaged"])
                or _control(grid,units,rules,u["side"],u["at"])):
            continue
        size_exception = ((mover["size"],u["size"]) in
                          (("battalion","division"),("company","brigade"),("company","division")))
        if k!=assault or size_exception or mover["cpa"]-u["cpa"]<rules["pin_delta"]:
            found.append(k)
    return sorted(found)


def validate(before,after,q,rules,actor,op,args,*,pending=(),used=(),pinned=(),cap=4):
    """Check a response or independently reconstruct its pre-entry draft."""
    grid = escape_o._grid(q["state"]["layout"])
    live = before["units"]
    check(not before["pending"] and actor in board.SIDES and op in ("REACT","RETREAT") and type(args) is list
          and len(args)==2 and board.token(args[0]) and args[0] in live,"Z_AUDIT_MOVE")
    k,path = args
    u = live[k]
    check(u["side"]==actor and u["cohesion"]>rules["collapse"] and k not in used
          and k not in pinned and type(path) is list and 0<len(path)<=MAX_PATH
          and all(board.token(h) and h in grid.tiles for h in path)
          and len(set(path+[u["at"]]))==len(path)+1,"Z_AUDIT_PATH")
    guard = k in before["guards"]
    motor = k in before["motorized"] and not guard
    occupied = {v["at"] for j,v in live.items() if j!=k and v["side"]==actor}
    enemy = {v["at"] for v in live.values() if v["side"]!=actor}
    engaged = any(k in edge for edge in before["engaged"])
    here = u["at"]
    source = _control(grid,live,rules,actor,here)
    rate = rules["terrain"]["clear"]
    debit = len(path)*Fraction(rate[int(motor)])
    if op=="REACT":
        check((motor or guard) and k in pending and not engaged and before["moved"]
              and live[before["moved"][-1]]["side"]!=actor
              and grid.adjacent(live[before["moved"][-1]]["at"],here),"Z_AUDIT_REACT")
    else:
        if engaged:
            debit += rules["disengage"]
        elif source or any(k in edge for edge in before["contact"]):
            debit += rules["break_contact"]
        check(k in before["adjacent_start"] or len(path)==1 or debit<=cap,"Z_AUDIT_LIMIT")
    for to in path:
        check(grid.adjacent(here,to) and to not in enemy,"Z_AUDIT_HEX")
        zone = _control(grid,live,rules,actor,to)
        if op=="REACT":
            check(not zone or not guard and to in occupied,"Z_AUDIT_REACTION_ZOC")
        elif zone and to not in occupied:
            check(not source and to==path[-1],"Z_AUDIT_RETREAT_ZOC")
        here,source = to,zone
    stack = [v for j,v in live.items() if j!=k and v["at"]==here]+[u]
    check(sum(v["stack"] for v in stack)<=rate[3] and
          sum(v["size"]=="company" for v in stack)<=rules["company_max"],"Z_AUDIT_CAPACITY")
    old = int(u["spent"])
    penalty = max(0,old+debit-u["cpa"])-max(0,old-u["cpa"])
    check(debit.denominator==1 and u["cohesion"]-penalty>rules["collapse"],"Z_AUDIT_CP")
    expected = live|{k:u|dict(at=here,spent=str(old+debit),cohesion=u["cohesion"]-int(penalty))}
    bp = before["reaction_bp"].copy()
    if motor and rate[2]:
        bp[k] = str(Fraction(bp.get(k,0))+len(path)*Fraction(rate[2]))
    now = {v["at"] for v in expected.values()}
    guards = before["guards"].copy()
    if guard:
        guards[k] = guards[k]|dict(assigned=False)
    draft = deepcopy(before|dict(units=expected,guards=guards,reaction_bp=bp,
                     vacated=sorted((set(before["vacated"])|{u["at"]})-now),
                     opened=sorted(set(before["opened"])-now)))
    for name in ("engaged","contact"):
        draft[name] = [pair for pair in draft[name] if k not in pair]
    check_convoy_w.settle(draft,q,rules)
    if after is None:
        return draft
    check(canonical(draft)==canonical(after),"Z_AUDIT_RESPONSE")
