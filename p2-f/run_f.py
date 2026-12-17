"""Deterministic choices for the review profile. No policy has access to the seed."""
import cycle_f
from board import require

PATHS = {"pledge":("h2",),"thin":("h2",),"reply":("h2","h3","h4"),
         "withheld":("h2",),"vacated":("h2","h3"),"overrun":("h2",),
         "engaged":("h0",),"disrupted":("h0",)}
END = {"support","concentrated","separate","ready"}
NAMES = ("contact","split","pledge","support","thin","half","reply","vacated","withheld",
         "concentrated","separate","ready","protected","engaged","prisoners","disrupted","overrun")


def run(pack,name,*,path=None,stop=None,fight=True,last=False):
    s = cycle_f.Session(pack,name)
    path = list(PATHS.get(name,()) if path is None else path)
    end = name in END if stop is None else stop
    for _ in range(18):
        s.auto_advance()
        actor,actions = s.window()
        if not actor:
            require(not path,"UNUSED_STEPS")
            return s
        if actor=="JOINT":
            s.submit("j"+str(s.version),s.version,actor,"ACK",[])
            continue
        seat = s.seat(actor)
        candidates = seat.candidates()
        if "AGAIN" in actions:
            wanted = "END" if end else "AGAIN"
        elif "DONE" in actions:
            wanted = "MOVE" if path else "DONE"
        else:
            wanted = actions[0]
        choices = [r for r in candidates if r["action"]==wanted]
        if wanted=="MOVE":
            dest = path.pop(0)
            choices = [r for r in choices if r["args"]==["a",dest,""]]
        require(choices,"NO_CHOICE")
        prefer_last = fight if wanted=="DECLARE" else last
        picked = choices[-1 if prefer_last else 0]
        seat.submit("s"+str(s.version),s.version,wanted,picked["args"])
    raise ValueError("SCRIPT_LIMIT")
