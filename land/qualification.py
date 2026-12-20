"""BG. Host-only classification of existing DEV packages, never a grant.

Section identifiers describe the variant selected at setup. They do not
claim that the corresponding subsystem was executed. A record cannot opt
in to a different league by supplying its own flags.
"""
from dataclasses import dataclass, field
from types import MappingProxyType

from .kernel import require
from .replay_audit import DOMAINS


_VARIANTS = MappingProxyType(dict(LAND=(32,),LAND_AIR=(47,),LAND_LOGISTICS=(58,),COMBINED=()))
_KINDS = MappingProxyType({
    "AZ/short-clock-v1":"SHORT_CLOCK", "AZ/short-setup-v1":"SHORT_SETUP",
    "BA/group-five-v1":"SETUP", "BC/linked-os-v1":"OPERATION",
    "BC/vehicle-return-v1":"RETURN", "BD/campaign-v1":"CAMPAIGN_SAMPLE",
    "BE/short-v1":"SHORT",
})


def abstract(mode):
    require(type(mode) is str and mode in _VARIANTS,"BG_MODE")
    return _VARIANTS[mode]


def category(domain):
    require(type(domain) is str and domain in DOMAINS,"BG_DOMAIN")
    return _KINDS.get(domain,"COMPONENT")


@dataclass(frozen=True, slots=True)
class Disposition:
    scope: str
    outcome: str
    variants: tuple = ()
    profile: str = field(default="DEV-LAND",init=False)
    access: str = field(default="UNRESTRICTED",init=False)
    strict: bool = field(default=False,init=False)
    ranked: bool = field(default=False,init=False)


def assess(domain, state):
    """Classify a validated host snapshot. This is not a replay verifier."""
    kind = category(domain)
    if kind == "COMPONENT":
        return Disposition(kind,"ISOLATED")
    if kind == "RETURN":
        require(state["status"] in ("ORG","CHECK","CLOSED"),"BG_VEHICLE")
        return Disposition(kind,state["status"])
    if kind in ("SHORT_SETUP","SHORT_CLOCK","SETUP"):
        w = state["window"] if kind == "SHORT_CLOCK" else state["config"]["window"]
        if kind == "SHORT_CLOCK":
            status = "DONE" if state["turn"]["phase"] == "DONE" else "RUNNING"
        else:
            status = state["phase"]
            require(status in ("SETUP","READY","BLOCKED"),"BG_PLACEMENT")
        return Disposition(kind,status,() if kind == "SETUP" else abstract(w["mode"]))
    if kind == "SHORT":
        w = state["config"]["setup"]["config"]["window"]
        require(state["profile"] == "DEV-SHORT" and not abstract(w["mode"])
                and state["terminal"] is None,"BG_SHORT_MIX")
        result = state["status"]
        require(result in ("RUNNING","BLOCKED","SHORT_COMPLETE"),"BG_SHORT_STATUS")
        if result == "SHORT_COMPLETE":
            result = state["assessment"]["status"]
            require(result in ("UNRESOLVED","DEV"),"BG_SHORT_RESULT")
        return Disposition(kind,result)
    require(state["profile"] == "DEV-CAMPAIGN","BG_CAMPAIGN_MIX")
    outcome = state["status"]
    require(outcome in ("RUNNING","BLOCKED","TERMINAL") or
            kind == "OPERATION" and outcome == "OS_COMPLETE","BG_STATUS")
    if outcome == "TERMINAL":
        end = state["terminal"]
        require(end["strict"] is False and end["reason"] in ("NORMAL","AUTOMATIC"),"BG_RESULT")
        outcome = end["reason"]
    return Disposition(kind,outcome)
