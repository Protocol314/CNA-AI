"""BP. Compare both private table editions and scope required dependencies."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import index,rows
from land_garrison import chart_sources
from land_mixed import _read, tables
from land_rulings import _lines, inventory, inputs
from land_siting import archive
from land import editions, encounter, morale
from land.kernel import canonical, digest, require


_AY = "894fafb311610f41a63680a442a614f19783cf6cf38e5d4d9f636f8086f6458c"
_A = "7170b79d0d07c71c9b6f533cae009e713e590f3da3c552961e69d10b5b72006e"
_B = "8082974326b66ca4cbf2bd8ffd1ee99aabdf2aabe197cae86da834e605d816f2"
_R8 = "27cb65c6d3385495700b95c5a41a67729e03d2726714e50d99772f664f6f658c"
_LAND = "19e3e4fc529a4427380864a4a2106e11f4c7c07cfe370e4d773e8d3776d89bb9"


def population(reading):
    catalog,earlier = inventory()
    saved = archive("AY",_AY)
    require([catalog,earlier] == saved[:2],"BP_ANCESTRY")
    roster = _lines("p2-a/review-001/links-001",_LAND)
    current = index("register",13)
    edges = [[r["id"],p["target"],p["required"]] for r in rows("rulings") for p in r["dependencies"]]
    scope = dict(land=sorted(r["id"] for r in roster),links=edges,
                 registry={k:r["applied"] for k,r in current.items()})
    assessment = editions.scope(scope,expected=digest(scope))
    source,target = assessment["other"][0]
    decision, = [r for r in _lines("p1-r8/review-008/decisions-001",_R8) if r["id"] == source]
    require(not assessment["land"] and len(assessment["other"]) == 1
            and target not in scope["land"] and decision["depends_on"] == [target]
            and decision["pending"] == [target] and not decision["approved"]
            and all(k in decision["finding"] for k in reading["linked"])
            and any(k.startswith("air-logistics-rules:") for k in decision["pages"]),
            "BP_REQUIRED")
    locations = {}
    for r in roster:
        match = r["match"]
        if match == "MISSING":
            require(r["locator"] == "§15.56" and r["index_case"] == "15.5"
                    and r["base"] == "land-rules:24" and r["source"] == "errata-1979-09:2",
                    "BP_ADDITION")
            match = "INSERT"
        elif match == "EXTERNAL":
            require(r["locator"] == "§29.61" and r["base"] == "charts-shared:6","BP_SHARED")
            match = "CHART"
        require(match in ("EXACT","SUBLABEL","INSERT","CHART"),"BP_LOCATOR")
        locations[r["id"]] = [r["source"],r["base"],match,r["status"]]
    return [scope,assessment,locations]


def _row(label,values,codes,skip,fix):
    """Translate inclusive upper bounds, restoring explicit holes and printed overlap."""
    bands = []
    start = 0
    for hi,value in values:
        if not hi:
            continue
        stop = codes.index(hi)+1
        require(stop > start,"BP_REVERSE")
        cells = [code for code in codes[start:stop] if [label,code] not in skip]
        if cells:
            require(cells == codes[stop-len(cells):stop],"BP_GAP_POSITION")
            band = [cells[0],hi,value]
            if label == fix["row"] and band == fix["after"]:
                band = fix["before"]
            bands.append(band)
        start = stop
    require(start == len(codes),"BP_END")
    return bands


def _fix(close,reading):
    c = close["correction"]
    field, = [f for f in rows("fields") if f["link"] == c["id"]]
    column,loss,printed,corrected,end = reading["fix"]
    require(field["page"] == "charts-shared:4" and field["scope"] == "ONE_INTERVAL"
            and field["target"] == f"15.79/defender/{column:+}/{loss}%"
            and field["local_applied"] and not field["propagate"] and not field["strict_approved"]
            and field["before"] == f"{printed}-{end}" and field["value"] == f"{corrected}-{end}"
            and [c[k] for k in ("column","loss","printed","corrected")] == reading["fix"][:4],
            "BP_INTERVAL")
    return dict(id=c["id"],row="defend/"+str(column),
                before=[printed,end,loss],after=[corrected,end,loss])


def _tables(close,mm,rules,reading,proof):
    fix = _fix(close,reading)
    n = rules["faces"]
    require(n == len(close["prisoners"]),"BP_DICE")
    codes = [10*x+y for x in range(1,n+1) for y in range(1,n+1)]
    holes = [["defend/"+str(k),x] for k,x in reading["close"]]
    gaps = sorted([[t+"/"+str(k),x] for k,t,lo,hi in close["gaps"] for x in codes if lo <= x <= hi])
    require(holes == gaps,"BP_GAPS")
    bands = {}
    for col in close["columns"]:
        for kind in ("attack","defend"):
            label = kind+"/"+str(col["lo"])
            bands[label] = _row(label,zip(col[kind],close["loss"],strict=True),codes,holes,fix)
    for k in range(rules["low_row"],rules["high_row"]+1):
        label = "morale/"+str(k)
        vals = [[hi,"SURRENDER" if x is None else x] for hi,x in mm.get(str(k),[[codes[-1],None]])]
        missing = [["morale/"+str(row),code] for row,code in reading["morale"]]
        bands[label] = _row(label,vals,codes,missing,fix)
    require(len(bands) == len(close["columns"])*2+len(mm)+1,"BP_ROWS")
    v = dict(faces=n,rows=bands,proof=proof,fix=fix)
    result = editions.compare(v,expected=digest(v))
    require(result["printed"]["missing"] == sorted(holes+missing)
            and result["printed"]["overlap"] == result["changed"]
            == [["defend/"+str(k),x] for k,x in reading["superseded"]]
            and not result["local"]["overlap"],"BP_CELLS")
    return v,result,codes


def _oracle(label,roll,close,mm,rules,local):
    kind,k = label.split("/")
    if kind == "morale":
        row = int(k)
        t = None if row == rules["low_row"] else morale.raw(mm,row,roll,rules["faces"])
        if t is None:
            require(row <= rules["surrender_row"],"UNRESOLVED_MORALE_GAP")
            return "SURRENDER"
        return t
    col, = [c for c in close["columns"] if str(c["lo"]) == k]
    return encounter.clash["_loss"](col,kind,tuple(roll),close,local)


def run():
    p = chart_sources()
    a,b = [_read("p2-bp/gaps-"+k,pin) for k,pin in zip("ab",(_A,_B),strict=True)]
    require(canonical(a) == canonical(b),"BP_READERS")
    scope,assess,locations = population(a)
    close = tables()["close"]
    mm,rules,*_ = inputs()
    proof = digest([p,_AY,_A,_B,_R8,_LAND])
    v,result,codes = _tables(close,mm,rules,a,proof)
    checked = Counter()
    for key in ("printed","local"):
        view = result[key]
        for label in view["cells"]:
            for code in codes:
                roll = list(divmod(code,10))
                try:
                    x = _oracle(label,roll,close,mm,rules,key=="local")
                except ValueError as exc:
                    reason = {"UNRESOLVED_MORALE_GAP":"MISSING","UNRESOLVED_CRT_GAP":"MISSING",
                              "UNRESOLVED_CRT_OVERLAP":"OVERLAP"}[str(exc)]
                    try:
                        editions.lookup(view,label,roll)
                    except ValueError as refusal:
                        require(str(refusal) == "UNRESOLVED_BP_"+reason,"BP_REASON")
                    else:
                        raise ValueError("BP_GRANTED")
                else:
                    require(editions.lookup(view,label,roll) == x,"BP_VALUE")
                checked[key] += 1
    records = [scope,assess,locations,v,result]
    return dict(anchor=digest(records),links=len(scope["registry"]),land=len(scope["land"]),
                positions=dict(Counter(x[2] for x in locations.values())),
                outcomes=dict(Counter(x[3] for x in locations.values())),
                land_unmet=len(assess["land"]),other_unmet=len(assess["other"]),
                checks=dict(checked),corrected=len(result["changed"]),
                missing=len(result["local"]["missing"]),approved=0),records
