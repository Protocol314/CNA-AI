"""Frozen DEV scenario declarations. Separate keys never share a mutable roster."""

ROUTES = {
    "joined": ("merge",{"w":["u"],"s":["w","u"]}),
    "arrival": ("merge",{"w":["u"],"s":["x"]}),
    "three": ("triple",{"w":["u"],"s":["w","u"]}),
    "leave": ("merge",{"w":["u"],"s":["w","u"]}),
    "overflow": ("merge",{"w":["u"],"s":["w","u"]}),
}

REMOTE = {
    "archive":{"origin":("d",[["WALK",["q1"]],["STAGE",[True]],["ENTRY",["q1"]]])},
    "dry":{"origin":("d",[["WALK",["q1"]],["STAGE",[False]],["ENTRY",["q1"]]])},
    "twice":{"origin":("d",[["WALK",["q1"]],["ENTRY",["q1"]]]),
             "R_0":("e",[["WALK",["q2"]],["ENTRY",["q2"]]])},
}


def corridor(key):
    def unit(at,side="AX"):
        return dict(side=side,at=at,maximum=10,toe=10,lost=0,captured=0,
                    spent="0",cohesion=0,engaged=[],assault=1,defense=1,
                    stack=1,size="battalion")
    units = {"d":unit("q2"),"v":unit("q7","CW")}
    rows = [["origin","q0",12]]
    if key=="dry":
        units["g"] = unit("q2")
        rows.append(["stay","q2",6])
    if key=="twice":
        units["e"] = unit("q3")
    return units,rows


CASES = {
    "joined":[("DETAIL",["p","c",1]),("SETTLE",["p"]),("SETTLE",["f"])],
    "arrival":[("DETAIL",["p","c",1]),("SETTLE",["p"]),("DETAIL",["f","b",4]),
               ("MOVE",["f","u"]),("STOP",["f"])],
    "three":[("DETAIL",["a","c",1]),("SETTLE",["a"]),("SETTLE",["f"]),("SETTLE",["p"])],
    "leave":[("DETAIL",["p","c",4]),("SETTLE",["p"]),("SETTLE",["f"]),
             ("DETAIL",["f","c",1]),("MOVE",["p","x"]),("STOP",["p"])],
    "overflow":[("DETAIL",["p","c",1]),("SETTLE",["p"]),("SETTLE",["f"]),
                ("DETAIL",["f","c",2]),("MOVE",["f","x"]),("STOP",["f"])],
    "archive":[("SETTLE",["origin"]),("DETAIL",["R_0","d",1]),("SETTLE",["R_0"])],
    "dry":[("DETAIL",["stay","g",1]),("SETTLE",["stay"]),("SETTLE",["origin"]),
           ("DETAIL",["R_0","d",2]),("MOVE",["R_0","q2"]),("STOP",["R_0"])],
    "twice":[("SETTLE",["origin"]),("SETTLE",["R_0"]),("DETAIL",["R_1","e",1]),
             ("SETTLE",["R_1"])],
}

# Canonical receipts of the two scripted origins, including submit order.
ORIGINS = {
    "merge": "586cf711b6bedcf2f42d4cd85492a9861f1ac3c95fb2c426d8ef9148c571c69a",
    "triple": "1bb22b3c99e0b96e9ada748db0e05455fc659cf3fcd1ebf2e6f348de6469e601"
}
