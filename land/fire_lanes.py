"""CU. Audit the two ordered anti-armour rolls at a single contested location.

Geometry is computed from the phasing side. A missing adjustment means no
agreed interpretation, an empty list means no eligible volley in that direction.
The low-level audit receives authenticated shifts. Use salvo to derive them.
"""
from . import gunnery, strength, strongpoints
from .kernel import digest, integer, require, token


def _context(v):
    require(type(v) is dict and set(v)=={"scene","table","scope","reply","floor","cap"}
            and v["scope"] in ("COMMON","FORCE","GUNS")
            and v["reply"] in ("COMMON","ONE","BOTH")
            and v["floor"] in ("COMMON","STAR","ZERO")
            and v["cap"] in ("COMMON","FIRST","LAST"),"CU_RULES")
    table = v["table"]
    strength.validate_table("anti",table)
    require(table.keys()=={"faces","divisor","phasing_shift","rows","zero_raw_max"}
            and table["zero_raw_max"]>=1 and 2*(table["zero_raw_max"]+1)==table["divisor"]
            and len(table["rows"][0][2])>=2,"CU_SCALE")
    e = v["scene"]
    strongpoints._check(e)
    edges = e["rules"]["edges"]
    require(all(edges[k][1]==0 for k in ("wadi","minor","major") if k in edges),"CU_EDGE")
    require("up" not in edges or "down" not in edges or edges["up"][1]==edges["down"][1],
            "CU_SLOPE")
    return e


def _edge(e,origins):
    seen = set()
    edges = e["rules"]["edges"]
    for k in origins:
        features = e["ways"].get(k,[[],""])[0]
        feature = next((x for x in features if x in ("ridge","down","up","cliff_down")),None)
        seen.add("slope" if feature in ("down","up") else feature)
    if len(seen)!=1 or None in seen:
        return 0
    name, = seen
    if name=="slope":
        name = "up" if "up" in edges else "down"
    return edges[name][1]


def lanes(v,shooters,*,expected):
    """Compute exposure by origin and one set of shifts per direction."""
    require(digest([v,shooters])==expected,"CU_SOURCE")
    e = _context(v)
    sites = {x["at"] for x in e["origins"]}
    require(type(shooters) is list and all(map(token,shooters)) and
            len(set(shooters))==len(shooters) and set(shooters)<=sites,"CU_SHOOTERS")
    forbidden,immune = set(),set()
    for g in e["origins"]:
        k = g["at"]
        if strongpoints._crossings(e | dict(origins=[g]))[0]=="FORBIDDEN":
            forbidden.add(k)
        elif "cliff_down" in e["ways"].get(k,[[],""])[0]:
            immune.add(k)
    require(forbidden.isdisjoint(shooters),"CU_BLOCKED")
    allowed = sites-forbidden
    exposed = allowed-immune
    out = dict(forbidden=sorted(forbidden),immune=sorted(immune),exposed=sorted(exposed),
               outgoing=None if shooters else [],incoming=None if exposed else [],approved=False)
    if not allowed or immune and exposed:
        return out
    # Remove only the edge effect. CQ still handles the unresolved mine,
    # fortification and hex interactions without revealing hidden markers.
    base = e | dict(ways={},origins=[g for g in e["origins"] if g["at"] in allowed],
                    assault={k:x for k,x in e["assault"].items() if x in allowed},
                    support={k:x for k,x in e["support"].items() if x["at"] in allowed})
    inside = strongpoints.compare(base,expected=digest(base))["shift"]["anti"]
    if inside is None:
        return out
    scopes = []
    if v["scope"]!="GUNS" or not shooters:
        scopes.append(allowed)
    if v["scope"]!="FORCE" and shooters:
        scopes.append(shooters)
    shifts = {inside+_edge(e,x) for x in scopes}
    if shooters:
        out["outgoing"] = sorted(shifts)
    if exposed:
        returns = set(shifts) if v["reply"]!="ONE" else set()
        if v["reply"]!="BOTH":
            returns.add(0)
        out["incoming"] = sorted(returns)
    return out


def _shot(v,raw,shifts,dice,phasing):
    require(integer(raw,1) and type(phasing) is bool and type(shifts) is list and shifts
            and all(type(x) is int and x<=0 for x in shifts)
            and shifts==sorted(set(shifts)),"CU_SHOT")
    t = v["table"]
    pair = gunnery._pair(t,raw,dice)
    index = gunnery._band(t["rows"],pair,"CU_DICE")
    if phasing:
        index = max(0,index+t["phasing_shift"])
    cells = t["rows"][index][2]
    high = len(cells)-1
    actual = strength.strength("ANTI",raw,t["divisor"],policy="CONTEXT")
    indices = set()
    for offset in shifts:
        if v["cap"]!="LAST":
            indices.add(max(0,min(actual,high)+offset))
        if v["cap"]!="FIRST":
            indices.add(max(0,min(actual+offset,high)))
    values = {cells[i] for i in indices if i}
    disputed = 0 in indices and raw>t["zero_raw_max"]
    if 0 in indices:
        if not disputed or v["floor"]!="ZERO":
            values.add(cells[0])
        if disputed and v["floor"]!="STAR":
            values.add(0)
    return dict(raw=raw,actual=actual,columns=sorted(indices),row=index,floor=disputed,
                options=sorted(values),damage=next(iter(values)) if len(values)==1 else None,
                approved=False)


def audit(x,*,expected):
    require(digest(x)==expected and type(x) is dict and
            set(x)=={"context","raw","shifts","dice","phasing"},"CU_AUDIT")
    _context(x["context"])
    return _shot(**{k:x[k] for k in ("raw","shifts","dice","phasing")},v=x["context"])


def salvo(x,*,expected):
    """The host supplies the exact dice once, without changing either army."""
    require(digest(x)==expected and type(x) is dict and set(x)=={"context","power","reply","dice"}
            and type(x["power"]) is dict and all(integer(n,1) for n in x["power"].values())
            and integer(x["reply"]) and type(x["dice"]) is list and len(x["dice"])==2,"CU_SALVO")
    v = x["context"]
    shooters = sorted(x["power"])
    result = lanes(v,shooters,expected=digest([v,shooters]))
    for i,(field,kind,n) in enumerate((("against_passive","outgoing",sum(x["power"].values())),
                                        ("against_active","incoming",x["reply"]))):
        dice = x["dice"][i]
        require((dice is None)==(not n),"CU_UNUSED")
        require(not n or result[kind],"UNRESOLVED_CU_DIRECTION")
        result[field] = _shot(v,n,result[kind],dice,i==0) if n else None
    return result
