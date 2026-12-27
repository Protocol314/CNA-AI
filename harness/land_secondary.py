"""CR. Private comparison of ground artillery columns, shots and repairs."""
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_build import _load
from land_catalog import index, rows, _raw, LOCAL
from land_infrastructure import inputs as infrastructure_inputs
from land_mixed import _read, tables
from land_siting import sources
from land import engine, infrastructure, secondary, works
from land.kernel import canonical, digest, require
from tests_land.test_secondary import asset, group, gun, session, send
from tests_land.test_works import worksite, post
from tests_land.test_infrastructure import proposal, send as build

_FIRST = "7714becb6d2b062ea638dc275b81939830000edec27e376285f2f1c3a8a86005"
_SECOND = "d53be1e224587194dc62132b2e86a74d201fbada5960d82cbe491009aa36e824"
_PROPOSAL = "810836be8c8786ad35a96463a624f319d356d82af23ab2d0ddea33dbd12ca213"
_AS = ("e9e6047ce6dc65161170597031e7bb8a4a6538257ead6b9c2fa5cb188e6f720f",
       "b182efecd797adb665aaac54701dc7be390bc186bc3b78f6358a5b8919e1b258")


def _bind():
    first,second = [_read("p2-cr/"+k,pin) for k,pin in zip(("first","second"),(_FIRST,_SECOND))]
    require((first["reader"],second["reader"])==("first","second"),"CR_REVIEW")
    a,b = first["values"],second["values"]
    book = index("register",13)
    pending = [row for row in rows("proposals") if row["link"]=="SEP-076-1"]
    here = book["SEP-076-1"]
    require(len(pending)==3 and all(not r["applied"] and not r["approved"] and
            r["strict"]=="UNRESOLVED" for r in pending) and here["status"]=="SPLIT"
            and here["strict"]=="UNRESOLVED" and not here["applied"],"CR_PROPOSAL")
    patch, = [row for row in pending if row["id"]==_PROPOSAL]
    links = {r["link"]:r for r in rows("fields") if r["link"] in ("SEP-047-1","SEP-052-1")}
    require(patch["page"]=="charts-shared:12" and len(links)==2
            and all(book[k]["applied"] and book[k]["strict"]=="UNRESOLVED" and
                z["local_applied"] and not z["strict_approved"] for k,z in links.items())
            and links["SEP-047-1"]["scope"]=="REFERENCE_ONLY"
            and links["SEP-052-1"]["value"]=="22.34","CR_CROSS")
    proofs = sources()
    raw, = (LOCAL/"originals").rglob("*ChartsBothPlayers*.pdf")
    shared = index("sources",13)["charts-shared"]["sha256"]
    _raw(raw,shared)
    book_a,book_b,base = infrastructure_inputs()
    pin = digest([proofs,shared,_FIRST,_SECOND,patch,here,links,base])
    given = patch["before"].split(" | ")
    original = [[int(x) for x in band.rstrip("+").split(",")] if band!=chr(8709)
                else [] for band in given]
    additions = patch["proposed"].split(" | ")
    step = a["step"]
    start = a["split"]*step+1
    normalized = [list(range(start+i*step,start+(i+1)*step)) for i in range(len(additions)-1)]
    require(original==a["printed"][a["split"]:] and given[-2].endswith("+")
            and [list(map(int,x.split(","))) for x in additions[:-1]]==normalized
            and additions[-1]==str(a["ceiling"])+"+" and b["bounds"][-1] is None
            and b["bounds"][-2]+1==a["ceiling"] and b["overlap"]==normalized[0]+normalized[1]
            and b["tail"]==original[-2][0] and a["repair"]==b["repair"],"CR_HEADER")
    t = tables()["barrage"]
    r = dict(faces=a["faces"],divisor=t["divisor"],normal=book_a["fort_limit"],
             top=len(b["repair"])-1,repair=a["repair"],printed=a["printed"],
             tail=[len(a["printed"])-2,b["tail"]],step=step,upper=a["upper"])
    require(r["faces"]==t["faces"] and book_a["fort_limit"]==book_b["fort_limit"],"CR_BASIS")
    return r,b,pin


def _matrix(config):
    r,b,_ = config
    powers = sorted({*range(1,b["bounds"][-2]+3),max(map(max,filter(bool,r["printed"])))})
    cases = []
    labels = []
    for n in powers:
        col = next(i for i,cap in enumerate(b["bounds"]) if cap is None or n<=cap)
        indices = secondary.columns(r,n)
        require(indices["proposal"]==col and r["tail"][0] in indices["printed"],"CR_COLUMN")
        labels.append([n,indices])
        for key,low in b["lower"].items():
            for x,y in product(range(1,r["faces"]+1),repeat=2):
                yes = secondary.hit(r,key,col,[x,y])
                require(yes==(10*x+y>=low[col]),"CR_BOUNDS")
                cases.append([n,key,col,x,y,yes])
    return cases,labels


def _trial(config,kind,side,power,seed,*,cap="COMMON",twin=False,city=False,edition="PROPOSAL"):
    r,second,proof = config
    owner = "CW" if side=="AX" else "AX"
    target = asset(owner,city=city,workshop="MAJOR" if city else "TEMP" if kind=="workshop" else "NONE")
    shots = [group(kind,"t",g=power)]
    if twin:
        shots.append(group(kind,"t",h=power))
    adj = {"a":["t"],"b":["t"]}
    guns = {name:gun(at,side,rating=r["divisor"],steps=101,stock=400)
            for name,at in (("g","a"),("h","b"))}
    v = dict(proof=proof,stamp=[8,2],rules=r,edition=edition,cap=cap,sites={"t":target},
             guns=guns,adjacent=adj,plans={side:{"one":shots},owner:{}})
    game = session(v,seed)
    if edition=="COMMON":
        require(game.candidates(side)==[["PASS",[]]] and game.observe(side)["disputed"]==["one"],
                "CR_HEADER_HOLD")
        send(game,side)
    else:
        send(game,side,"one")
    require(game.record()["cursor"]==0,"CR_EARLY")
    send(game,owner)
    end = game.state
    cp = game.checkpoint()
    require(engine.restore(cp,expected=digest(cp)).record()==game.record()
            and not game.disposition().strict,"CR_REPLAY")
    col = next(i for i,w in enumerate(second["bounds"]) if w is None or power<=w)
    key = "fort" if kind=="workshop" else kind
    threshold = second["lower"][key][col]
    dice = [r["raw"]%r["faces"]+1 for e in game.record()["events"]
            for r in e["draws"] if r["accepted"]]
    require(len(dice)==2*len(shots)*int(edition!="COMMON") and
            [d for row in end["rolls"] for d in row[-2]]==dice,"CR_DICE")
    count = sum(10*x+y>=threshold for x,y in zip(dice[::2],dice[1::2],strict=True))
    require(count==sum(row[-1] for row in end["rolls"]),"CR_HITS")
    disputed = count>1 and key=="fort" and kind!="workshop" and cap=="COMMON"
    expected = target.copy()
    if not disputed and count:
        if kind=="fort":
            lost = count if cap=="EACH" else 1
            expected.update(fort=target["fort"]-lost,prior=lost,damaged=city)
        elif kind=="workshop":
            expected["disabled"] = True
        else:
            expected[kind] = "damaged"
    require((end["phase"]=="HELD")==disputed and end["sites"]["t"]==expected,"CR_EFFECT")
    for k,g in guns.items():
        charge = power*g["price"] if not disputed and edition!="COMMON" and (twin or k=="g") else 0
        require(end["stock"][k]==g["stock"]-charge,"CR_DEBIT")
    if city and not disputed:
        require(secondary.after(end,"t")["modifier"]==second["repair"][expected["prior"]],"CR_SERVICE")
    return [kind,side,power,count,end["phase"],cp]


def _handoff(cp):
    h = engine.restore(cp,expected=digest(cp))
    snap = h.state["source"]["sites"]["t"]
    old = proposal()["setup"]["sites"]["a"]
    prior = old|dict(at="t",road="intact",rail="intact",control="CW",stores=540,fuel=520,water=550,
                     terrain="city" if snap["city"] else "clear",fort=snap["fort"],
                     fort_original=snap["original"],facility=snap["city"],facility_major=snap["city"])
    item = dict(site=prior,shot=cp)
    return h,prior,secondary.handoff(item,expected=digest(item))


def _restore_city(cp):
    h,before,tile = _handoff(cp)
    a,b = [_load(name,pin) for name,pin in zip(("a","b"),_AS,strict=True)]
    require(canonical(a)==canonical(b) and tile["facility_damaged"] and not tile["city_restored"],
            "CR_REPAIR_INPUT")
    scene = worksite()
    scene["rules"].update(a,banned=["rail","facility"])
    n = b["durations"]["fort"]
    scene.update(sites={"t":tile},date=[8,3],jobs={"go":dict(kind="fort",crew=["a","i"],at="t")},
                 windows=[dict(weather={"t":"normal"},events={}) for _ in range(n+1)])
    for u in scene["workers"].values():
        u["at"] = "t"
    walls = engine.Engine(works.name,scene,3)
    for i in range(n):
        post(walls,"START" if not i else "CONTINUE","go")
        post(walls,"CLOSE")
        post(walls,"OPEN")
    receipt = dict(shot=cp,site=before,receipt=walls.checkpoint())
    stamp,done = secondary.rebuilt(receipt,expected=digest(receipt))
    require(done["fort"]==before["fort"] and done["facility_damaged"] and done["city_restored"]
            and tile["stores"]-done["stores"]==b["supplies"]["fort"]["stores"],"CR_WALL")
    return stamp,done,receipt


def _works(data,condition,key,date,basis,proof):
    rules,reference,pin = data
    v = proposal()
    v.update(rules=rules,basis=basis,proof=digest([proof,pin]),targets={"go":["t"]},adjacent={"t":[]})
    setup = v["setup"]
    setup.update(date=date,sites={"t":condition},jobs={"go":dict(at="t",kind=key,crew=["a"])})
    setup["workers"] = {"a":dict(setup["workers"]["a"],at="t")}
    rate = "facility_repair" if key=="facility" else "rail_repair" if key=="rail" else key
    cfg = reference["variants"]
    held = key=="facility" and not condition["city_restored"] or (
        basis=="COMMON" and cfg["TEXT"][rate]!=cfg["CHART"][rate])
    n,stores,fuel = cfg["CHART" if basis=="CHART" else "TEXT"][rate]
    setup["windows"] = [dict(weather={"t":"normal"},events={}) for _ in range(n+1)]
    game = engine.Engine(infrastructure.name,infrastructure.opening(v,expected=digest(v)),1)
    if held:
        require(game.candidates("CW")==[["CLOSE",[]]],"CR_REPAIR_HOLD")
    else:
        for i in range(n):
            build(game,"START" if i==0 else "CONTINUE","go")
            build(game,"CLOSE")
            build(game,"OPEN")
        tile = game.observe("CW")["sites"]["t"]
        require(condition["stores"]-tile["stores"]==stores and condition["fuel"]-tile["fuel"]==fuel
                and (not tile["facility_damaged"] if key=="facility" else tile[key]=="intact"),
                "CR_REPAIR_DONE")
    cp = game.checkpoint()
    require(engine.restore(cp,expected=digest(cp)).state==game.state,"CR_CO_REPLAY")
    return [key,basis,held,cp]


def run():
    config = _bind()
    r,b,proof = config
    matrix,labels = _matrix(config)
    trials,links = [],[]
    top = b["bounds"][-2]+1
    for side,kind,power,seed in product(("AX","CW"),("road","rail","fort","workshop"),
                                        [*b["bounds"][:-1],top],range(3)):
        trials.append(_trial(config,kind,side,power,seed,city=kind=="fort"))
    for n,_ in labels:
        trials.append(_trial(config,"fort","CW",n,4,edition="COMMON"))
    for cap in ("COMMON","STAGE","EACH"):
        trials.append(_trial(config,"fort","AX",top,3,twin=True,city=True,cap=cap))
    presets = infrastructure_inputs()
    for key in ("road","rail","fort"):
        cp = next(row[-1] for row in trials if row[:3]==[key,"AX",top])
        _,_,tile = _handoff(cp)
        if key!="fort":
            links.append(_works(presets,tile,key,[8,3],"COMMON",digest(cp)))
            continue
        links.append(_works(presets,tile,"facility",[8,3],"TEXT",digest(cp)))
        stamp,city,receipt = _restore_city(cp)
        for mode in ("COMMON","TEXT","CHART"):
            links.append(_works(presets,city,"facility",stamp,mode,digest(receipt)))
    require(sum(t[2] for t in links)==2,"CR_RECOVERY")
    records = [proof,matrix,labels,trials,receipt,links]
    checkpoints = [t[-1] for t in trials+links]+[receipt["receipt"]]
    events = [e for cp in checkpoints for e in cp["record"]["events"]]
    return dict(anchor=digest(records),cells=len(matrix),powers=len(labels),
                ambiguous=sum(len(c["printed"])>1 for _,c in labels),
                disputed=sum(c["printed"]!=[c["proposal"]] for _,c in labels),
                cases=len(trials),cap_holds=sum(t[-2]=="HELD" for t in trials),
                paid_trials=len(trials)-len(labels)-sum(t[-2]=="HELD" for t in trials),
                replays=len(checkpoints),commands=len(events),draws=sum(len(e["draws"]) for e in events),
                rebuilt=1,repairs=len(links),repairs_held=sum(t[2] for t in links),
                private_approvals=0,strict_grants=0),records
