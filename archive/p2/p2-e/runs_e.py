"""Scripts for the closed private corpus. Use only the current owner's view."""
import gateway
import outcome

NAMES = (*gateway.HANDOFF,*gateway.SYNTHETIC)


def choose(view,*,refuse=False,last=False):
    action = view["action"]
    if action=="DECLINE":
        return []
    if action=="DISTANCE":
        return [0 if refuse else view["maximum"]]
    rows = []
    if action=="REMOVE":
        for k,damage in view["damage"].items():
            rate = view["own"][k]["protection"]
            needed = (damage+rate-1)//rate
            for key,h,role,n in view["shares"]:
                if k==key and role!="WITHHOLD" and needed:
                    amount = min(n,needed)
                    rows.append([key,h,role,amount])
                    needed -= amount
        return rows
    if action=="CLAIM":
        remaining,captured = view["loss"],view["captured"]
        for key,_,role,n in sorted(view["shares"],reverse=last):
            if role=="CLOSE" and remaining:
                amount = min(remaining,n)
                taken = min(captured,amount)
                rows.append([key,amount,taken])
                remaining -= amount
                captured -= taken
        return rows
    raise ValueError("NO_SCRIPT")


def run(p,name,*,reverse=False,refuse=False,last=False):
    s = outcome.Session(p,name)
    for _ in range(12):
        s.auto_advance()
        if s.state["hold"]:
            return s
        actor = sorted(s.window(),reverse=reverse)[0]
        seat = s.seat(actor)
        view = seat.observe()
        args = choose(view,refuse=refuse,last=last)
        seat.submit("cmd"+str(s.version),view["version"],view["action"],args)
    raise ValueError("LIMIT")
