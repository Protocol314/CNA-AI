"""Reconcile ordered roll lookups with independent lower-bound transcriptions."""
from itertools import product
import json
import custody
from custody import check, digest, pinned

LOCAL = custody.LOCAL/"p2-e"
PINS = {"anti-A":"a14849a577dfde7cfa439b63bc6753575a7d95d82a4c23e454cc2df2f8b7ea2b",
        "overrun-A":"51799918dad94ca56badb915ebb2ce372fd0bf25a50c808ef4940bfb8037bbe2",
        "overrun-B":"7d905c562134bd0487efb584ef1a8b6de865f84d38e41b249a64df21cb8ec7c1",
        "close-A":"42e61eabb362464af9595d13fc9a3fa8370932a7a54038f25382fd256f88c897",
        "reading-B":"10c5975009f9b0b55d8157164807d6f424fd0f78fa2b20405dbb3d418f11abf3"}


def read():
    import clash
    def get(name):
        return json.loads(pinned(LOCAL/(name+".json"),PINS[name]))
    b = get("reading-B")
    b["overrun"] = get("overrun-B")
    base = get("close-A")
    c = clash.extend(base,get("overrun-A"))
    c["overrun_start"] = len(base["columns"])
    return get("anti-A"),c,b


def check_links(archive):
    links = custody.unique(archive["links"])
    entries = {r["link"]:r for r in custody.table(9,"transcript")}
    for k,case in (("SEP-028-1","15.26"),("SEP-034-1","15.79")):
        check(links[k]["index_case"]==case and links[k]["applied_private"] and
              not links[k]["project_effect"] and entries[k]["local_applied"] and
              not entries[k]["strict_approved"], "ERRATA_SCOPE")
    r = entries["SEP-034-1"]
    fix = read()[2]["erratum"]
    check(r["scope"]=="ONE_INTERVAL" and r["guard"]=="ORDERED_DICE" and not r["propagate"]
          and r["target"]==f"15.79/defender/+{fix['band']}/{fix['percent']}%"
          and r["before"]==f"{fix['from']}-{fix['last']}" and r["value"]==f"{fix['to']}-{fix['last']}"
          and entries["SEP-028-1"]["value"]=="11.32+11.35","ORDERED_CORRECTION")
    check(not any(links[k]["applied_private"] for k in
                  ("SEP-023-1","SEP-025-1","SEP-026-1","SEP-027-1","SEP-029-1",
                   "SEP-030-1","SEP-031-1","SEP-032-1","SEP-033-1","SEP-035-1",
                   "ADD-09","ADD-10","ADD-11")), "UNAPPROVED")


def second_loss(b, i, side, dice):
    pair = dice[0]*10+dice[1]
    col,low,high = b["defense_gap"]
    defense = side=="defend"
    if defense and i<len(b["bands"]) and b["bands"][i]==col and low<=pair<=high:
        return None
    fix = b["erratum"]
    if i>=len(b["bands"]):
        i,b = i-len(b["bands"]),b["overrun"]
    rows = []
    for label,values in b["defense_min" if defense else "attack_min"].items():
        start = values[i]
        if defense and b["bands"][i]==fix["band"] and int(label)==fix["percent"]:
            check(start==fix["from"],"PRINTED_INTERVAL")
            start = fix["to"]
        if start and pair>=start:
            rows.append((start,int(label)))
    check(rows,"EMPTY_CELL")
    return max(rows)[1]


def compare(anti,close,b):
    import clash
    rates = b["rates"]
    for key,other in (("divisor","divisor"),("ratio","double"),("shift","shift"),("dp","dp"),
                      ("dp_percent","dp_pct"),("refused_percent","refusal"),
                      ("no_defense_dp","empty_dp"),("no_defense_retreat","empty_steps")):
        check(close[key]==rates[other],"CLOSE_CONSTANT")
    for key,other in (("faces","faces"),("divisor","divisor"),("zero_raw_max","zero_max"),
                      ("return_divisor","return"),("phasing_shift","phasing_row")):
        check(anti[key]==rates[other],"ANTI_CONSTANT")
    check(digest(close["sizes"])==digest(b["sizes"]) and close["prisoners"]==b["prisoners"],
          "SIZE_OR_CAPTURE")
    fix = b["erratum"]
    check(close["correction"]==dict(id=fix["id"],column=fix["band"],loss=fix["percent"],
                                     printed=fix["from"],corrected=fix["to"]),"CORRECTION")
    check([row["hi"] for row in close["columns"]]==b["bands"]+b["overrun"]["bands"],"COLUMNS")
    faces = rates["faces"]
    pairs = list(product(range(1,faces+1),repeat=2))
    for pos,(x,y) in enumerate(pairs):
        lo,hi,values = anti["rows"][pos//2]
        check(lo<=x*10+y<=hi and len(values)==len(b["anti_by_power"]),"ANTI_ROW")
        check(values==[column[pos//2] for column in b["anti_by_power"]],"TRANSPOSE")
    gaps = total = 0
    for i,r in enumerate(close["columns"]):
        j,data = (i,b) if i<len(b["bands"]) else (i-len(b["bands"]),b["overrun"])
        for dice in pairs:
            for side in ("attack","defend"):
                total += 1
                expected = second_loss(b,i,side,dice)
                try:
                    value = clash.read(i,dice if side=="attack" else pairs[0],
                                       dice if side=="defend" else pairs[0],close,corrected=True)
                except ValueError as exc:
                    check(expected is None and str(exc)=="UNRESOLVED_CRT_GAP","MISSING_INTERVAL")
                    gaps += 1
                else:
                    check(expected==(value.loss_a if side=="attack" else value.loss_d),"LOSS_CELL")
            n = sum(dice)
            check((n in r["capt_a"])==(n<=data["attacker_capture_max"][j]) and
                  (n in r["capt_d"])==(n<=data["defender_capture_max"][j]) and
                  (n in r["engage"])==(format(n,"x") in data["engage"][j]),"SUM")
            for key,sums in zip(("retreat_one","retreat_two","retreat_three"),r["retreat"],strict=True):
                check((n in sums)==(format(n,"x") in data[key][j]),"RETREAT_SUM")
    return dict(anti_pairs=len(pairs)*len(b["anti_by_power"])*2,
                close_pairs=total,known=total-gaps,gaps=gaps)


def check_shifts(anti,b):
    import armored
    n = 0
    for power,column in enumerate(b["anti_by_power"]):
        for pos,dice in enumerate(product(range(1,anti["faces"]+1),repeat=2)):
            for active in (False,True):
                row = max(0,pos//2-int(active))
                check(armored.lookup(anti,power,dice,active)==column[row],"ANTI_SHIFT")
                n += 1
    return n
