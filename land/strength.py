"""CC. Compare the competing printed operators before using a strength table."""
from copy import deepcopy

from . import encounter, gunnery
from .kernel import SIDES, canonical, digest, integer, require, token


name = "CC/target-power-v1"
_MODES = ("CONTEXT","COMMON")


def alternatives(raw,factor):
    require(integer(raw,1) and integer(factor,2),"CC_SCALE")
    return dict(ADD=raw+factor,MULTIPLY=raw*factor,DIVIDE=(2*raw+factor)//(2*factor))


def _numbers(values,n):
    return type(values) is list and len(values) == n and all(integer(x,1) for x in values)


def calibrate(v,*,expected):
    require(type(v) is dict and v.keys() == {"printed","body","correction","factor","zero",
            "rounding","fire","total","split","close","aa"} and digest(v) == expected,
            "CC_EVIDENCE")
    d = v["factor"]
    require(integer(d,2) and d%2 == 0 and integer(v["zero"],1) and d == 2*(v["zero"]+1)
            and (v["printed"],v["correction"],v["body"]) == ("ADD","MULTIPLY","DIVIDE"),
            "CC_OPERATORS")
    shots,split,close,aa = (v[k] for k in ("fire","split","close","aa"))
    require(type(shots) is list and len(shots) >= 2 and all(_numbers(x,2) for x in shots)
            and _numbers(v["total"],2) and _numbers(split,3) and type(close) is list
            and len(close) == 3 and type(close[0]) is list and _numbers(close[0],len(close[0]))
            and len(close[0]) >= 2 and _numbers(close[1:],2) and _numbers(aa,3)
            and aa[0]*aa[1] == aa[2] and split[0] < shots[0][0] and split[1] == shots[0][1],
            "CC_EXAMPLE")
    samples = v["rounding"]
    require(type(samples) is list and len(samples) == 2 and all(_numbers(x,2) for x in samples)
            and samples[0][0]+1 == samples[1][0] and samples[1][0]%d == d//2
            and samples[0][1]+1 == samples[1][1] and sum(n*r for n,r in shots) == v["total"][0]
            and sum(close[0]) == close[1],"CC_TOTALS")
    cases = [*samples,v["total"],[split[0]*split[1],split[2]],close[1:]]
    matches = {k:sum(alternatives(x,d)[k] == y for x,y in cases)
               for k in ("ADD","MULTIPLY","DIVIDE")}
    require([k for k,n in matches.items() if n == len(cases)] == [v["body"]],"CC_UNSUPPORTED")
    return dict(divisor=d,zero=v["zero"],references=len(cases),matches=matches,strict=False)


def strength(kind,raw,scale,*,policy,other=None):
    require(policy in _MODES and kind in ("BARRAGE","ANTI","CLOSE","PROBE","AA")
            and (integer(other,1) if kind in ("CLOSE","PROBE") else other is None),"CC_KIND")
    choices = alternatives(raw,scale)
    if kind == "AA" or other is not None and max(raw,other) < scale:
        return raw
    require(policy == "CONTEXT" or len(set(choices.values())) == 1,"UNRESOLVED_CC_OPERATOR")
    return choices["DIVIDE"]


def _tables(tables):
    require(type(tables) is dict and tables.keys() == {"barrage","anti","close"}
            and all(type(t) is dict for t in tables.values()),"CC_TABLES")
    b,a,c = (tables[k] for k in ("barrage","anti","close"))
    f = a.get("faces")
    require(integer(f,2) and f <= 9 and integer(b.get("faces")) and b["faces"] == f
            and type(c.get("prisoners")) is list and len(c["prisoners"]) == f
            and all(integer(n) and n <= 100 for n in c["prisoners"]),"CC_DICE")
    for kind,table in tables.items():
        validate_table(kind,table)


def validate_table(kind,table):
    """Validate a complete reading before any single-column lookup."""
    require(type(table) is dict,"CC_TABLE")
    try:
        _reading(kind,table)
    except (AttributeError,TypeError,KeyError,IndexError) as exc:
        raise ValueError("CC_TABLE") from exc


def _reading(kind,table):
    require(kind in ("barrage","anti","close") and integer(table.get("divisor"),1),"CC_TABLE")
    if kind=="close":
        rates = table.get("prisoners")
        require(type(rates) is list and all(integer(n) and n<=100 for n in rates),"CC_DICE")
        f = len(rates)
    else:
        f = table.get("faces")
    require(integer(f,2) and f<=9,"CC_DICE")
    codes = {10*x+y for x in range(1,f+1) for y in range(1,f+1)}

    def cover(rows):
        seen = set()
        gunnery._band(rows,min(codes),"CC_INTERVAL")
        for lo,hi,_ in rows:
            require(lo in codes and hi in codes,"CC_CELLS")
            seen.update(n for n in codes if lo <= n <= hi)
        require(seen == codes,"CC_CELLS")

    if kind=="anti":
        a = table
        require(integer(a.get("zero_raw_max")),"CC_ANTI")
        cover(a.get("rows"))
        width = a["rows"][0][2]
        require(type(width) is list and width and type(a.get("phasing_shift")) is int
                and a["phasing_shift"] <= 0 and all(type(row) is list and len(row) == len(width)
                    and all(integer(n) for n in row) for _,_,row in a["rows"]),"CC_ANTI")
        return
    if kind=="barrage":
        b = table
        require(b.get("target","line") == "line" and b.get("dice","LARGE_DIE_FIRST") == "LARGE_DIE_FIRST",
                "CC_ROLE")
        gunnery._band(b.get("columns"),1,"CC_RANGE")
        for _,_,rows in b["columns"]:
            cover(rows)
            require(all(k in ("PIN","NONE") for _,_,k in rows),"CC_FIRE")
        return
    c = table
    require(integer(c.get("ratio"),2) and integer(c.get("shift"),1) and type(c.get("sizes")) is list
            and type(c.get("columns")) is list and c["columns"] and type(c.get("loss")) is list
            and c["loss"] and all(integer(x) and x <= 100 for x in c["loss"]) and type(c.get("gaps")) is list,
            "CC_CLOSE_TABLE")
    z = c.get("correction")
    require(type(z) is dict and type(z.get("column")) is int and token(z.get("id"))
            and z.get("printed") in codes and z.get("corrected") in codes
            and z["printed"] < z["corrected"],"CC_CORRECTION")
    require(len(set(c["loss"]))==len(c["loss"]) and
            all(type(entry) is list and len(entry)==3 and token(entry[0]) and token(entry[1])
                and integer(entry[2],1) for entry in c["sizes"]),"CC_RATES")
    for row in c["columns"]:
        require(type(row) is dict and {"attack","defend","lo","hi","capt_a","capt_d","engage",
               "retreat"} <= row.keys() and type(row["retreat"]) is list and len(row["retreat"]) == 3
               and all(type(a) is list and all(integer(n,2) and n <= 2*f for n in a)
                       and len(a)==len(set(a))
                       for a in (row["capt_a"],row["capt_d"],row["engage"],*row["retreat"])),
               "CC_COLUMN")
        for side in ("attack","defend"):
            encounter.clash["_caps"](row[side],c)
    encounter.clash["_bands"](c["columns"])
    require(c["columns"][0]["hi"] < 0,"CC_LEFT_BOUND")
    for row in c["columns"]:
        moves = [n for band in row["retreat"] for n in band]
        require(len(moves) == len(set(moves)),"CC_RETREAT")
    labels = {r["lo"] for r in c["columns"]}
    missing = set()
    for gap in c["gaps"]:
        require(type(gap) is list and len(gap)==4 and type(gap[0]) is int and gap[0] in labels
                and gap[1] in ("attack","defend") and integer(gap[2]) and integer(gap[3])
                and gap[2] in codes and gap[3] in codes and gap[2]<=gap[3],"CC_GAP")
        cells = {(gap[0],gap[1],n) for n in codes if gap[2]<=n<=gap[3]}
        require(missing.isdisjoint(cells),"CC_GAP")
        missing.update(cells)


def opening(*,units,active,tables,reading,expected,policy):
    try:
        _tables(tables)
        return _build(units=units,active=active,tables=tables,reading=reading,
                      expected=expected,policy=policy)
    except (TypeError,KeyError,IndexError,AttributeError) as exc:
        raise ValueError("CC_INPUT") from exc


def _build(*,units,active,tables,reading,expected,policy):
    require(policy in _MODES,"CC_POLICY")
    check = calibrate(reading,expected=expected)
    s = encounter.opening(deepcopy(units),active,deepcopy(tables))
    require(all(integer(t.get("divisor"),2) and t["divisor"] == check["divisor"]
                for t in tables.values()) and integer(tables["anti"].get("zero_raw_max"))
            and tables["anti"]["zero_raw_max"] == check["zero"],"CC_TABLES")
    s.update(reading=deepcopy(reading),policy=policy,expected=expected,
             receipt=digest([units,active,tables,expected,policy]),power=[],rolls=[])
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(**{k:s[k] for k in
            ("units","active","tables","reading","expected","policy")})),"CC_INITIAL")


def _value(s,kind,target,raw):
    opposite = s["points"][encounter.foe(target)] if kind == "CLOSE" else None
    return strength(kind,raw,s["reading"]["factor"],policy=s["policy"],other=opposite)


def _log(s,kind,target,raw):
    n = _value(s,kind,target,raw)
    s["power"].append([kind,target,raw,n])
    return n


class _Review:
    """Convert once. The AK lookups accept raw units scaled to an integral column."""

    @staticmethod
    def barrage(s,sums):
        t = s["tables"]["barrage"]
        values = {}
        for dst,raw in sorted(sums.items()):
            n = _log(s,"BARRAGE",dst,raw)
            require(n,"UNRESOLVED_CC_ZERO_BARRAGE")
            gunnery._band(t["columns"],n,"UNRESOLVED_BARRAGE_POWER")
            values[dst] = n*t["divisor"]
        return values

    @staticmethod
    def anti(s,side,raw):
        n = _log(s,"ANTI",side,raw)
        return n*s["reading"]["factor"] if n else raw

    @staticmethod
    def assault(s):
        for side in SIDES:
            _log(s,"CLOSE",side,s["points"][side])


def validate(s):
    # Resolve the fixed choices again in canonical owner order. Every roll
    # follows a completed simultaneous window, never an individual choice.
    # The external engine receipt additionally binds actual order and seed.
    require(type(s.get("rolls")) is list and
            all(type(s[k]) is dict for k in ("fire","assignments","claims")),"CC_LOG")
    copy = _build(**{k:s[k] for k in ("units","active","tables","reading","expected","policy")})
    stream = iter(s["rolls"])

    def draw(faces):
        n = next(stream,None)
        require(integer(n,1) and n <= faces,"CC_ROLL")
        return n

    def submit(actor,op,args):
        require(any(k == op and canonical(a) == canonical(args)
                    for k,a in choices(copy,actor)),"CC_ORDER")
        apply(copy,actor,op,args,draw)

    for label,op in (("fire","FIRE"),("assignments","ASSIGN")):
        require(s[label].keys() <= s["units"].keys(),"CC_PARTIES")
        for k,v in sorted(s[label].items()):
            if op == "ASSIGN":
                require(_numbers_or_zero(v),"CC_PORTIONS")
            submit(s["units"][k]["side"],op,[k,v] if op == "FIRE" else [k,*v])
    for side,claim in sorted(s["claims"].items()):
        require(side in SIDES,"CC_SIDE")
        submit(side,"ABSORB",[claim])
    require(canonical(copy) == canonical(s),"CC_STATE")
    if s["phase"] == "DONE":
        require(all(s["differential"][key] == _value(s,"CLOSE",side,s["points"][side])
                    for side,key in ((s["active"],"actual_a"),(encounter.foe(s["active"]),"actual_d"))),
                "CC_CLOSE")


def _numbers_or_zero(v):
    return type(v) is list and len(v) == 2 and all(integer(n) for n in v)


observe = encounter.observe
choices = encounter.choices


def apply(s,actor,op,args,roll):
    def draw(faces):
        n = roll(faces)
        s["rolls"].append(n)
        return n
    encounter.apply(s,actor,op,args,draw,review=_Review)
