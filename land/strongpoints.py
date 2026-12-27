"""CQ. Host-only comparison of defensive effects on a single phasing attack.

Sites and attached support refer to the actual participants at the relevant
window, after any pins and changes of assignment. The returned adjustments
are neither unit statistics nor an authority to roll a fresh combat.
"""
from dataclasses import asdict

from . import corrected, defenses, encounter, gunnery, strength, terrain
from .kernel import SIDES, digest, integer, require, token


_GROUND = {"at","fort","city","armor","known","mine","mine_owner","decoy"}
_CREW = ("engineer","hq_engineer","hq","company","road","rail")
_MODES = ("COMMON","TEXT","CHART")
_FEATURES = ("ridge","up","down","cliff_up","cliff_down","wadi","major","minor")


def _check(v):
    require(type(v) is dict and v.keys()=={"proof","active","rules","target","origins","assault",
            "support","profile","combination","land","ways"} and v["active"] in SIDES and v["profile"] in _MODES and
            v["combination"] in ("COMMON","BEST","EXTRA") and token(v["proof"]) and len(v["proof"])==64 and
            set(v["proof"])<=set("abcdef0123456789"),"CQ_INPUT")
    r = v["rules"]
    require(type(r) is dict and r.keys()=={"engineer","mine","pin_level","fort_limit","fort",
            "text_close","land","edges"} and all(integer(r[k],1) for k in ("engineer","mine","pin_level","fort_limit"))
            and r["pin_level"]>=r["fort_limit"] and type(r["fort"]) is dict and r["fort"]
            and type(r["text_close"]) is dict and r["text_close"].keys()<=r["fort"].keys()
            and all(type(n) is int and n<=0 for n in r["text_close"].values()),"CQ_RULES")
    for key,row in r["fort"].items():
        require(token(key) and key.isascii() and key.isdigit() and key[0]!="0"
                and len(key)<=4 and int(key)<=r["pin_level"] and type(row) is dict
                and row.keys()=={"barrage","anti","close"}
                and all(type(n) is int and n<=0 for n in row.values()),"CQ_TABLE")
    require(type(v["origins"]) is list and v["origins"] and type(v["assault"]) is dict
            and type(v["support"]) is dict,"CQ_CONTRACT")
    require(type(r["land"]) is dict and type(r["edges"]) is dict and
            all(k in terrain.LAND for k in r["land"]) and all(k in _FEATURES for k in r["edges"])
            and token(v["land"]) and v["land"] in r["land"],"CQ_LAND")
    for kind in ("land","edges"):
        for key,x in r[kind].items():
            require(type(x) is list and len(x)==3 and type(x[0]) is int and x[0]<=0
                    and (x[1] is None if key=="cliff_up" else type(x[1]) is int and x[1]<=0)
                    and type(x[2]) is int and (kind!="edges" or x[0]==0)
                    and (key!="city" or x==[0,0,0]),"CQ_TERRAIN")
    at = set()
    for g in [v["target"],*v["origins"]]:
        defenses._check(g)
        require(g.keys()==_GROUND and g["at"] not in at and
                g["fort"]<=(r["pin_level"] if g["city"] else r["fort_limit"])
                and (not g["fort"] or str(g["fort"]) in r["fort"]),"CQ_SITE")
        at.add(g["at"])
    at.remove(v["target"]["at"])
    require((v["land"]=="city")==v["target"]["city"] and type(v["ways"]) is dict and
            v["ways"].keys()<=at,"CQ_WAYS")
    for way in v["ways"].values():
        require(type(way) is list and len(way)==2 and type(way[0]) is list and 1<=len(way[0])<=2
                and all(token(k) and k in r["edges"] for k in way[0])
                and (len(way[0])==1 or set(way[0]) in ({"wadi","up"},{"wadi","down"}))
                and way[1] in ("","road","track","rail"),"CQ_WAY")
    attackers = v["assault"]
    require(all(token(k) and token(a) for k,a in attackers.items())
            and set(attackers.values())==at and attackers.keys().isdisjoint(v["support"]),"CQ_BODY")
    for k,h in v["support"].items():
        require(token(k) and type(h) is dict and h.keys()=={"role","at","side","pinned","attached"}
                and h["role"] in _CREW and h["side"]==v["active"] and type(h["pinned"]) is bool
                and token(h["at"]) and h["at"] in at and (h["attached"] is None or
                token(h["attached"]) and attackers.get(h["attached"])==h["at"]),"CQ_ATTACHMENT")


def _enemy(g,side):
    if not g["mine"] or g["mine_owner"]==side:
        return (False,)
    return (not g["decoy"],) if g["known"] else (False,True)


def _one(values):
    return next(iter(values)) if len(values)==1 else None


def _crossings(v):
    """One side per participating origin. Never merge prohibited shooters."""
    anti,close = set(),set()
    rows = v["rules"]["edges"]
    for g in v["origins"]:
        features,via = v["ways"].get(g["at"],[[],""])
        blocked = ("cliff_up" in features or "cliff_down" in features and via!="track"
                   or via not in ("road","track") and any(k in ("ridge","down") for k in features))
        anti.add(None if blocked else sum(rows[k][1] for k in features))
        close.add(tuple(sorted(features)))
    fire = ("SPLIT" if len(anti)>1 else "FORBIDDEN" if None in anti else "OPEN")
    close.discard(())
    if len(close)<=1:
        shift = sum(rows[k][2] for k in next(iter(close),()))
    elif any(len(q)>1 for q in close):
        shift = None
    else:
        benefits = {rows[k][2] for k, in close if rows[k][2]<0}
        penalties = {rows[k][2] for k, in close if rows[k][2]>0}
        shift = sum(benefits)+sum(penalties) if max(len(benefits),len(penalties))<=1 else None
    return fire,_one(anti),shift


def compare(v,*,expected):
    """Report only components invariant over the requested interpretations.

    A mixed-origin result is bracketed by counting all or any of the
    committed origins. No profile chooses between those endpoints.
    """
    require(digest(v)==expected,"CQ_MANIFEST")
    _check(v)
    t,r,side = v["target"],v["rules"],v["active"]
    row = r["fort"].get(str(t["fort"]),dict(anti=0,barrage=0,close=0))
    land_b,land_a,land_c = r["land"][v["land"]]
    city = t["city"]
    origins = [_enemy(g,side) for g in v["origins"]]
    bounds = {all(False not in p for p in origins),any(True in p for p in origins)}
    modes = _MODES[1:] if v["profile"]=="COMMON" else [v["profile"]]
    fire,edge_a,edge_c = _crossings(v)
    protection = min(land_a,row["anti"])
    anti,close = set(),set()
    for profile in modes:
        base = row["close"]
        if profile=="TEXT":
            base = r["text_close"].get(str(t["fort"]),base)
        for target in _enemy(t,side):
            for source in bounds:
                mine = -r["mine"]*int(source or target and profile=="CHART")
                if edge_a is not None:
                    if v["combination"]!="BEST":
                        anti.add(protection+mine+edge_a)
                    if v["combination"]!="EXTRA":
                        anti.add(min(protection,mine)+edge_a)
                if edge_c is not None:
                    close.add(base+land_c+edge_c-r["mine"]*int(target or source))
    eligible = sorted(k for k,h in v["support"].items() if t["fort"] and not city and
                      h["role"] in ("engineer","hq_engineer") and not h["pinned"] and h["attached"])
    barrage = land_b if t["armor"] and not city else min(land_b,row["barrage"])
    shifts = dict(anti=_one(anti),close=_one(close),barrage=barrage)
    assisted = shifts["close"]+r["engineer"] if eligible and len(close)==1 else None
    return dict(shift=shifts,assisted=assisted,eligible=eligible,fire=fire,
                ignore_pin=city and t["fort"]==r["pin_level"],approved=False)


def resolve(v,*,expected,authority=None):
    """Host audit of already supplied dice. Does not issue or consume commands."""
    require(digest(v)==expected,"CQ_MANIFEST")
    require(type(v) is dict and v.keys()-{"certificate"}=={"engagement","kind","power","table","dice"}
            and v["kind"] in ("anti","close","barrage") and type(v["table"]) is dict
            and type(v["dice"]) is list,"CQ_ROLL")
    data,kind,power,t,dice = (v[k] for k in ("engagement","kind","power","table","dice"))
    local = "certificate" in v
    require(local==(authority is not None) and (not local or kind=="close"),"CQ_CORRECTION")
    if local:
        corrected.verify(t,v["certificate"],expected=authority)
    strength.validate_table(kind,t)
    effects = compare(data,expected=digest(data))
    shift = effects["shift"][kind]
    column = None
    try:
        if kind=="close":
            require(type(power) is dict and power.keys()=={"attacker","defender","a_size","d_size",
                    "morale","helped"} and type(power["helped"]) is bool and
                    type(power["morale"]) is int and len(dice)==4,"CQ_ASSAULT")
            if power["helped"]:
                shift = effects["assisted"]
            require(shift is not None,"UNRESOLVED_CQ_CLOSE")
            # The legacy calculator shifts by the sum before saturating at either end.
            d = encounter.clash["calculate"](power["attacker"],power["defender"],power["a_size"],
                    power["d_size"],t,morale=power["morale"]+shift)
            column = d.column
            outcome = asdict(encounter.clash["resolve"](d,tuple(dice[:2]),tuple(dice[2:]),t,
                                                       corrected=local))
        elif kind=="anti":
            require(shift is not None,"UNRESOLVED_CQ_ANTI")
            outcome = gunnery.anti(t,power,dice,True,shift=shift)
        else:
            require(not data["target"]["armor"],"UNRESOLVED_CQ_ARMOR")
            outcome = gunnery.barrage(t,power,dice,shift=shift)
            if outcome=="PIN" and effects["ignore_pin"]:
                outcome = "NONE"
    except (KeyError,IndexError,AttributeError,TypeError,ZeroDivisionError) as exc:
        raise ValueError("CQ_SOURCE") from exc
    return dict(outcome=outcome,column=column,dice=dice.copy(),shift=shift,approved=False)
