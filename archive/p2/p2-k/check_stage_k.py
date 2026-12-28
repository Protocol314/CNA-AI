"""Second ledger for the clear P2-K corridor, from AX III.H to the OS2 joint window.

The caller authenticates the closing battle and audits the phase edges separately.
This reader uses only JSON snapshots, the frozen coordinates and the movement
reading. In particular no account, formation or board transition is replayed.
"""
from copy import deepcopy
from fractions import Fraction

from custody import canonical,check,digest
from fixtures_i import LAYOUT


_HEX = {key:(q,r,-q-r) for key,q,r in LAYOUT}
_START = dict(gt=1,os=1,node="III.H",cycle=1,version=16,organized=7,
              first="AX",holder="AX",active="AX",engaged=["AX"])


def _equal(a,b):
    if type(a) is not type(b):
        return False
    if type(a) is dict:
        return a.keys()==b.keys() and all(type(k) is str and _equal(a[k],b[k]) for k in a)
    if type(a) is list:
        return len(a)==len(b) and all(_equal(x,y) for x,y in zip(a,b))
    return a==b


def _distance(start,end):
    return sum(abs(a-b) for a,b in zip(_HEX[start],_HEX[end]))//2


def _quiet(swapped,rules):
    quiet = deepcopy(swapped)
    quiet.update(advance=quiet["vacated"],vacated=[],moved=[],stopped=[],current="")
    enemies = [u for u in quiet["units"] if u["side"]=="AX" and u["combat"]]
    # Only members in the same origin combine for control. The repeat test
    # instead considers the distance to any enemy combat unit, even a shell.
    strength = {}
    for u in enemies:
        if u["kind"]!="convoy" and u["account"]["cohesion"]>rules["collapse"]:
            size,defense = strength.get(u["at"],(0,0))
            strength[u["at"]] = size+u["stack"],defense+u["defense"]
    sources = [h for h,(n,d) in strength.items()
               if n>rules["zoc_stack"] and d>=rules["zoc_strength"]]
    for u in quiet["units"]:
        if u["side"]=="CW":
            u["repeat"] = any(_distance(u["at"],a["at"])<=rules["repeat_radius"]
                              for a in enemies)
            check(not u["combat"] or all(_distance(u["at"],h)!=1 for h in sources),
                  "UNRESOLVED_CW_DUTY")
    return quiet


def _close(quiet,rules):
    closed = dict(units=deepcopy(quiet["units"]),surrendered=deepcopy(quiet["surrendered"]),
                  current="",pending=[],moved=[],stopped=[],obligations=[],vacated=[],
                  advance=[],rail_start=[],trains=[],railed=[])
    for u in closed["units"]:
        acc = u["account"]
        if Fraction(acc["spent"])==0 and not acc["training"] and acc["cohesion"]<0:
            acc["cohesion"] = min(0,acc["cohesion"]+rules["idle_gain"])
        acc["spent"] = "0"
        u.update(voluntary="0",breakdown="0",repeat=True,reserve="")
    return closed


def _lot(final,units,lot,take,rules):
    if not lot:
        return "NO_LOT"
    check("b" in units,"UNRESOLVED_RECIPIENT")
    b = next((u for u in final["units"] if u["key"]=="b"),None)
    old = units["b"]
    n,m = old["toe"],old["maximum"]
    check(b is not None and b["side"]==old["side"]=="CW" and not b["parent"]
          and not b["assigned"] and not b["attached"] and b["at"]==old["at"]
          and type(n) is type(m) is int and 0<n<=m and b["defense"]==n
          and b["size"] in ("company","battalion"),"RECIPIENT")
    if b["at"]!=lot:
        return "REMOTE"
    if m-n<2:
        return "INSUFFICIENT_LOSS"
    check(b["account"]["cpa"]>=1,"UNRESOLVED_ORG_CP")
    stack = int(2*(n+2)>=m)
    others = [u for u in final["units"] if u["key"]!="b" and u["at"]==lot]
    if stack+sum(u["stack"] for u in others)>rules["terrain"]["clear"][3]:
        return "UNRESOLVED_REBUILD_CAPACITY"
    check((1-stack)+sum(u["size"]=="company" and not u["attached"] for u in others)
          <=rules["company_max"],"COMPANY_CAPACITY")
    if not take:
        return "AVAILABLE"
    b.update(defense=n+2,size="battalion" if stack else "company",stack=stack)
    b["account"]["spent"] = "1"
    return "ABSORBED"


def build(p,closing,lot,action):
    """Construct five independent snapshots and the disposition of the fixed lot."""
    check(_equal(closing["cursor"],_START),"WINDOW_CURSOR")
    check(type(lot) is str and lot in ("","x","n1"),"LOT")
    take = _equal(action,["b",2])
    check(take or _equal(action,[]),"ORGANIZE")
    rules = p.dp.movement
    swapped = deepcopy(closing["segment"])
    check(not any(swapped[k] for k in ("pending","obligations","current","moved","stopped"))
          and not any(u["engaged"] for u in swapped["units"]),"UNRESOLVED_OPEN_DUTY")
    check(all(u["at"] in _HEX and u["side"] in ("AX","CW")
              and type(u["account"]["spent"]) is str for u in swapped["units"]),"STAGE_UNIT")
    swapped["advance"] = []
    quiet = _quiet(swapped,rules)
    closed = _close(quiet,rules)
    # There are no rail stations in this fixture.
    opening = deepcopy(closed)
    final = deepcopy(opening)
    status = _lot(final,closing["units"],lot,take,rules)
    check(not take or status=="ABSORBED","ORGANIZE")
    return dict(swapped=swapped,quiet=quiet,closed=closed,opening=opening,final=final,
                stock=2 if lot and not take else 0,status=status)


def verify(p,closing,lot,action,actual):
    """Reject even type substitutions that Python equality or JSON alone may hide."""
    expected = build(p,closing,lot,action)
    check(_equal(expected,actual) and canonical(expected)==canonical(actual),"STAGE_LEDGER")
    return digest(actual)
