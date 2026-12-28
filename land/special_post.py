"""EH. Apply the special garrison exception to a verified opening and custody history."""
from copy import deepcopy

from . import garrison,initial,opening_stacks,realignment,service_lifecycle
from .entry_identity import _date
from .kernel import digest,integer,require,token


def _post(v):
    p=deepcopy(v["post"])
    garrison._verify(p)
    base,site=p["base"],p["site"]
    layout=v["layout"]
    grades,ground,groups=opening_stacks._check(layout)
    units=layout["army"]["units"]
    require(base in groups and layout["special"].get(base)==site and units[base]["side"]=="CW"
            and units[base]["level"]=="brigade" and units[base]["physical"]==p["physical"]
            and units[base]["assigned"] is None and layout["services"][base]["post"]==site
            and ground["sites"][site]["garrison"] is True and p["shift"]>[1,1],"EH_STATION")
    assigned=set(p["assigned"])
    initial_links={k for k,u in p["units"].items() if u["attached"]==base}
    present=set(groups[base])-{base}
    align={k for k,u in units.items() if u["assigned"]==base}
    require(not initial_links&assigned and initial_links|assigned==p["units"].keys()
            and present in (initial_links,initial_links|assigned) and align in (assigned,set())
            and (not assigned&present or align==assigned),"EH_TREE")
    for k,u in p["units"].items():
        r=units.get(k)
        require(r and r["physical"]==u["physical"] and r["side"]=="CW"
                and r["at"]==u["site"]==site and r["level"]=="battalion"
                and r["kind"]=="line" and u["kind"]=="infantry"
                and u["attached"] in (base,None) and u["assigned"] in (base,None)
                and r["attached"]==(base if k in present else None)
                and r["assigned"]==(base if k in align else None)
                and (k not in assigned-align or "SUPERIOR" in r["holds"])
                and not layout["services"][k]["marked"]
                and not layout["services"][k]["pure"],"EH_BATTALION")
        u["attached"]=r["attached"]
    require(not any(u["assigned"] in p["units"] or u["attached"] in p["units"]
                    for u in units.values()),"EH_FLAT")
    return p,grades,ground,groups


def _stops(layout,p,grades,ground,groups,exit_record):
    base,site=p["base"],p["site"]
    pieces=sorted(k for k in groups if layout["army"]["units"][k]["at"]==site)
    members=groups[base]
    def measure(active):
        # Derived station service on the attached tree is local to this evaluation.
        services=layout["services"].copy()
        for k in members:
            services[k]=dict(services[k],post=site if active else None)
        return opening_stacks._status(layout|dict(services=services),grades,groups,pieces,
                                      site,ground["sites"][site])
    released=deepcopy(layout)
    for index in (released["special"],released["army"]["units"],released["services"]):
        del index[base]
    for k in exit_record["survivors"]:
        released["army"]["units"][k].update(assigned=None,attached=None)
    for k in exit_record["held"]:
        reasons=released["army"]["units"][k]["holds"]
        if "SUPERIOR" not in reasons:
            reasons.append("SUPERIOR")
    last=opening_stacks.review(released,expected=digest(released))["sites"][site]
    return dict(GARRISON=measure(True),MOBILE=measure(False),RETIRED=last)


def limits(p,maximum,at,*,expected):
    require(integer(maximum,1) and digest(p)==expected,"EH_LIMIT")
    past=garrison.project(p,at,assault=False,expected=expected)
    a=past["capacity"]
    if past["mode"]=="GARRISON" and len(past["attached"])>maximum and a=="WITHIN":
        a="UNRESOLVED"
    return a


def _history(v,p):
    book=v["history"]
    require(type(book) is dict and book.get("strict")=="UNRESOLVED" and
            book.get("activated") is False and initial._hash(v["pin"]),"EH_HISTORY")
    h=service_lifecycle.Timeline(book,expected=v["pin"])
    origin=v["origin"]
    require(type(origin) is dict and origin["seal"]==book["entry"]
            and origin["policy"]==book["policy"]
            and digest({k:x for k,x in origin.items() if k!="seal"})==book["entry"],"EH_ORIGIN")
    # Do not infer return, assignment or presence through a gap in the ledger.
    identities={k:u["physical"] for k,u in p["units"].items()}|{p["base"]:p["physical"]}
    for k,face in identities.items():
        u=origin["units"][k]
        require(u["side"]=="CW" and u["at"]==[1,1] and u["faces"]==[face]
                and origin["faces"][face]==k,"EH_COHORT")
        end=p["dissolve"] if k!=p["base"] else [111,3]
        for gt in range(1,end[0]+1):
            for os in range(1,end[1]+1 if gt==end[0] else 4):
                r=h.at(k,[gt,os])
                require(r==dict(current=k,faces=[face],state="PRESENT",custody=None),"EH_SERVICE")
    return h


def _assaults(contacts,p):
    require(type(contacts) is dict and all(token(i) for i in contacts),"EH_CONTACTS")
    seen=set()
    for e in contacts.values():
        require(type(e) is dict and e.keys()=={"target","at","proof"} and _date(e["at"])
                and initial._hash(e["proof"]) and e["proof"] not in seen and e["target"]==p["base"]
                and e["at"]<p["shift"],"EH_ASSAULT")
        seen.add(e["proof"])
    return sorted({tuple(e["at"]) for e in contacts.values()})


class Calendar:
    """Host-only comparison at fixed strength, position and pre-disbandment ties."""
    def __init__(self,v,*,expected):
        require(type(v) is dict and v.keys()=={"proof","post","layout","maximum","history","pin",
                "origin","assaults"} and initial._hash(v["proof"]) and integer(v["maximum"],1)
                and digest(v)==expected,"EH_PROOF")
        try:
            post,grades,ground,groups=_post(v)
            pin=digest(post)
            self._service=_history(v,post)
            self._contacts=_assaults(v["assaults"],post)
            end=post["dissolve"]+[1]
            exit_record=realignment.exit_post(post,end,expected=pin,cause="DISBAND",lost=[])
            stops=_stops(v["layout"],post,grades,ground,groups,exit_record)
            self._post=post
            self._pin=pin
            self._maximum=v["maximum"]
            self._stops=stops
            summary=dict(proof=expected,post=pin,stops=stops,exit=exit_record,
                         strict="UNRESOLVED",activated=False)
            self._result=summary|dict(seal=digest(summary))
        except (KeyError,TypeError,AttributeError,IndexError) as exc:
            raise ValueError("EH_INPUT") from exc

    def result(self):
        return deepcopy(self._result)

    def organization(self,when):
        """The last component is 0 before or 1 after the organization boundary."""
        p=self._post
        require(type(when) is list and len(when)==3 and _date(when[:2])
                and integer(when[2]) and when[2]<=1,"EH_WINDOW")
        attacked=tuple(when[:2]) in self._contacts
        r=garrison.project(p,when,assault=attacked,expected=self._pin)
        cap=limits(p,self._maximum,when,expected=self._pin)
        at_post=[p["base"],*r["attached"]] if r["mode"]=="GARRISON" else []
        return dict(mode=r["mode"],limits=cap,voluntary=r["voluntary"],at_post=at_post,
                    attached=r["attached"],assigned=r["assigned"],detached=r["detached"],
                    held=r["held"],stop=deepcopy(self._stops[r["mode"]])
                    if when<=p["dissolve"]+[1] else None)

    def service(self,key,when,mode="AGREE"):
        """Post-schedule availability. No position or fresh assignment is inferred."""
        r=self._service.at(key,when,mode)
        if key==self._post["base"] and when>=self._post["dissolve"]:
            r.update(current=None,faces=[],state="DISBANDED",custody=None)
        return r
