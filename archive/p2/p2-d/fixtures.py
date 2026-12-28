"""Deterministic DEV scripts. Not policies or legal orders for a campaign."""
import combat
from board import require

CASES = {
    "contact":("contact","CLOSE_HANDOFF"),
    "split":("split","ANTI_HANDOFF"),
    "pledge":("pledge","CLOSE_HANDOFF"),
    "support":("support","SEGMENT_COMPLETE"),
    "thin":("thin","CLOSE_HANDOFF"),
    "probe":("contact","UNRESOLVED_PROBE_TIME02"),
    "half":("split","CLOSE_HANDOFF"),
    "reply":("pledge","ANTI_HANDOFF"),
    "vacated":("pledge","UNRESOLVED_VACATED"),
    "withheld":("contact","NO_DEFENSE_HANDOFF"),
    "concentrated":("support","SEGMENT_COMPLETE"),
    "separate":("support","SEGMENT_COMPLETE"),
    "ready":("support","SEGMENT_COMPLETE"),
    "partial":("thin","CLOSE_HANDOFF"),
    "incoming":("thin","UNRESOLVED_VACATED"),
}


def assign(name,actor,view):
    rows = []
    for k,u in view["own"].items():
        n = u["card"]["toe"]
        if (name in ("support","concentrated","separate","vacated","incoming")
                or actor=="AX" and name=="ready"
                or actor=="CW" and name=="withheld" or u["retreated"] or u["pinned"]
                or k=="g"):
            rows.append([k,"","WITHHOLD",n])
        elif actor=="AX" and name in ("split","probe","half"):
            m = 1 if name=="probe" else n//2
            rows.extend([[k,"h2","CLOSE",m],[k,"h2" if name=="split" else "",
                         "ANTI" if name=="split" else "WITHHOLD",n-m]])
        else:
            rows.append([k,"h2","ANTI" if name=="reply" and actor=="CW" else "CLOSE",n])
    return rows


def select(s,name,*,reverse=False):
    actors,actions = s.window()
    require(actors and actors!=("ENGINE",),"SCRIPT_WINDOW")
    actor = actors[-1] if reverse else actors[0]
    view = s.observe(actor)
    action,rows = actions[0],[]
    if action=="POSITION" and "g" in view["own"]:
        rows = [["g","BACK" if name in ("thin","concentrated") else "FRONT"]]
    elif action=="BARRAGE" and "g" in view["own"]:
        if name in ("support","separate","ready"):
            rows = [["g","b",1],["g","b2",1]]
        elif name=="concentrated":
            rows = [["g","b",2]]
        elif name in ("incoming","partial"):
            rows = [["g","b",1]]
    elif action=="PASS" and name in ("vacated","partial","separate","incoming"):
        action = "RETREAT"
        rows = [["b",["h3","h4"]]]
        if name=="incoming":
            rows.append(["b2",["h3"]])
    elif action=="ASSIGN":
        rows = assign(name,actor,view)
    return s.submit("c"+str(s.version),s.version,actor,action,rows)


def run(pack,name,*,reverse=False):
    parent,stop = CASES[name]
    s = combat.Session(pack,parent,name)
    for _ in range(10):
        s.auto_advance()
        if s.state.hold:
            require(s.state.hold==stop,"SCRIPT_TERMINAL")
            return s
        select(s,name,reverse=reverse)
    raise ValueError("SCRIPT_LIMIT")
