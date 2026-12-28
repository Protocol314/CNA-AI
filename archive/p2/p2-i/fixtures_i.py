"""Frozen synthetic counter, origin and corridor descriptors."""
from dataclasses import dataclass


@dataclass(frozen=True,slots=True)
class Case:
    seed: int
    west: tuple = (10,10)
    south: int = 20
    third: bool = False
    defenders: int = 2
    held: str = ""
    screens: tuple = ()


BRANCHES = (("e1",3),("n1",3))
CASES = {
    "cross": Case(1),
    "separate": Case(1,screens=BRANCHES),
    "stand": Case(1,defenders=3,screens=BRANCHES),
    "partial": Case(52,screens=(("e2",3),("n2",3))),
    "blocked": Case(52,screens=(("e2",3),("e2",2),("n2",3),("n2",2))),
    "long": Case(17,west=(30,30),south=60),
    "flanks": Case(11,third=True,defenders=3),
    "unequal": Case(3,west=(10,)),
    "capture": Case(32),
    "linked": Case(8),
    "penalty": Case(541),
    "held": Case(1,defenders=3,held="d"),
}
BLOCKED = {"fraction": Case(0,west=(10,),south=10), "blank": Case(50,defenders=3)}
STOPS = {"fraction":"UNRESOLVED_ORIGIN_ROUNDING","blank":"UNRESOLVED_CRT_GAP"}
LAYOUT = (("x",0,0),("w",-1,0),("s",0,-1),("u",-1,1),
          ("e1",1,0),("e2",2,0),("E",3,0),("n1",0,1),("n2",0,2),("N",0,3))


def counters(case):
    """key, side, hex, points, stack. Screens are not part of the engagement."""
    for key,n in zip("ap",case.west):
        yield key,"AX","w",n,2
    yield "f","AX","s",case.south,2
    if case.third:
        yield "j","AX","u",20,2
    for key in "bcd"[:case.defenders]:
        yield key,"CW","x",10,2
    for i,(at,stack) in enumerate(case.screens):
        yield "t"+str(i),"CW",at,10,stack
