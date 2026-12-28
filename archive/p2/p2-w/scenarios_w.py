
# All orders are proposals, never accepted state changes.
def take(side,mode,key="",*cells):
    return side,"TRANSFER",[list(cells),mode,key]


def move(side,k,at):
    return side,"MOVE",[k,at]


def march(side,group,guard,*steps):
    return [(side,"ESCORT",[group,[guard],dest]) for dest in steps]


def close(side):
    return [(side,"STOP",[]),(side,"DECLARE",[]),(side,"FINISH",[])]


AX,CW = "AX","CW"
NEXT = [(AX,"AGAIN",[])]
FIN = [(AX,"FINISH",[])]
SWAP = FIN+[(AX,"PASS",[])]
RX = [take(AX,"ESCAPE")]+NEXT+[move(AX,"a","x"),take(AX,"FORM","a")]
BACK = [take(AX,"FORM","a","w")]
FRONT = [take(AX,"FORM","r","e1")]+NEXT+[move(AX,"r","n1")]
LOOP = RX+[move(AX,"a","n1")]+close(AX)+march(AX,"R0","dR0","e1","x")+[take(AX,"SHARE")]
DOUBLE = LOOP+march(AX,"R1","dR0","e1","x")+[take(AX,"SHARE"),take(AX,"SHARE")]
FROM_OPENING = {"rejoin","neutral"}
CASES = {
    "rejoin": ("pressure2",[move(AX,"r","e2")]+close(AX)+[(AX,"PASS",[]),
               (CW,"GUARD",["g1","n1"])]+close(CW)+[(CW,"RETURN",["g1"])]),
    "neutral": ("walk",[]),
    "contact": ("weak",[take(AX,"FORM","a","w")]),
    "recapture": ("gain",RX+close(AX)+march(AX,"R0","dR0","e1","e2")),
    "front": ("advance",FRONT+close(AX)+march(AX,"C2AX0","dC2AX0","e2")+
              [(AX,"PASS",[]),(CW,"GUARD",["g1","u"])]),
    "rear": ("gain",BACK+FIN+march(AX,"C1AX0","dC1AX0","x","e1","e2","E")),
    "defender": ("attacker",[take(CW,"FORM","b","x")]+SWAP+close(CW)+
                 march(CW,"C1CW0","dC1CW0","n1")),
    "reverse": ("reverse",[take(CW,"ESCAPE"),(CW,"AGAIN",[]),move(CW,"b","x"),
                take(CW,"FORM","b")]+close(CW)+march(CW,"R0","dR0","n1")),
    "return": ("gain",BACK+FIN+[(AX,"RELIEVE",["C1AX0","dC1AX0","p"]),
                (AX,"RETURN",["dC1AX0"])]+march(AX,"C1AX0","hAX","x")),
    "waiting": ("advance",[take(AX,"ESCAPE")]+NEXT+[move(AX,"r","n1")]),
    "hold": ("advanceHold",FRONT),
    "uncovered": ("hold",[take(AX,"ESCAPE")]),
    "last": ("weak",[take(AX,"ESCAPE","","e1")]),
    "merge": ("gain",LOOP),
    "double": ("gain",DOUBLE),
    "inherit": ("gain",DOUBLE+march(AX,"R3","dR0","e1","e2")),
    "exchange": ("gain",BACK+FIN+[(AX,"RELIEVE",["C1AX0","dC1AX0","p"])]+
                 march(AX,"C1AX0","hAX","x")),
    "march": ("gain",RX+[move(AX,"a","n1"),move(AX,"a","n2")]+close(AX)),
    "defer": ("morale",[take(AX,"FORM","a","w")]),
    "again": ("tired",[take(CW,"FORM","c","x")]+SWAP+close(CW)+march(CW,"C2CW0","dC2CW0","e1")),
    "cap": ("cap",BACK+FIN),
    "direct": ("drain",BACK+FIN+march(AX,"C1AX0","dC1AX0","x")),
    "surrender": ("table",RX),
    "reverseHold": ("reverseHold",[take(CW,"FORM","c","e1")]),
    "legacy": ("pressure2",[take(AX,"FORM","r","e1")]+SWAP+[(CW,"GUARD",["g1","w"])]),
    "triple": ("gain",[take(AX,"ESCAPE","","e1","e2","E")]),
    "lost": ("gain",[take(AX,"ESCAPE")]+NEXT+[move(AX,"a","x"),take(AX,"ESCAPE")]),
    "empty": ("attacker",[take(CW,"ESCAPE")]+SWAP+[move(CW,"b","w"),take(CW,"FORM","b")]),
    "defect": ("attacker",[take(CW,"FORM","b","x")]+SWAP+[(CW,"GUARD",["dC1CW0","e1"])]),
}
