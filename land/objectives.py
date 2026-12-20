"""AU. A prepared command raid and pure ground-aircraft loss calculations.

The host certifies contact and an ordinary (unmodified) result table. The
command-specific CP schedule is an explicit DEV assumption, not a ruling
on the general raid footnote. No subsequent GT is run here.
"""
from .kernel import canonical, integer, require, token
from .special import rommel_raid

name = "AU/command-v1"


def _table(rules, key):
    require(type(rules) is dict and integer(rules.get("faces"), 2)
            and rules["faces"] <= 256 and type(rules.get(key)) is list, "AU_TABLE")
    return rules["faces"], rules[key]


def planes(rules, die, groups):
    faces, rates = _table(rules, "sas")
    require(integer(die, 1) and die <= faces and len(rates) == faces
            and all(integer(n) and n <= 100 for n in rates) and type(groups) is dict
            and groups and all(token(k) and integer(n, 1) for k,n in groups.items()), "AU_SAS")
    losses = {}
    for key, count in groups.items():
        loss, rem = divmod(count*rates[die-1], 100)
        require(not rem, "UNRESOLVED_AU_SAS_ROUNDING")
        losses[key] = loss
    return losses


def _ready(rules):
    faces, rows = _table(rules, "rommel")
    require(len(rows) == 2*faces-1 and all(tag in ("no", "temp", "permanent", "guard")
            for tag in rows) and integer(rules.get("temporary"), 1)
            and integer(rules.get("absent_initiative"), 1), "UNRESOLVED_AU_OBJECTIVE")
    return faces


def effect(rules, dice, *, guarded):
    faces = _ready(rules)
    require(type(guarded) is bool and type(dice) is list and len(dice) == 2 and
            all(integer(d, 1) and d <= faces for d in dice), "AU_OBJECTIVE_ROLL")
    tag = rules["rommel"][sum(dice)-2]
    return dict(lost=guarded and tag == "guard", present=tag != "permanent",
                initiative=rules["absent_initiative"] if tag in ("temp", "permanent") else None,
                checks=rules["temporary"] if tag == "temp" else 0)


def opening(*, actor, attempts, campaign, present, colocated, remaining, guarded, rules):
    _ready(rules)
    require(type(guarded) is bool, "AU_OBJECTIVE_GUARD")
    order = rommel_raid(actor, attempts, rules, campaign=campaign, present=present,
                        colocated=colocated, remaining=remaining)
    return dict(actor=actor, attempts=attempts, campaign=campaign, present=present,
                colocated=colocated, remaining=remaining, guarded=guarded, rules=rules,
                order=order, result=None)


def validate_initial(s):
    require(canonical(s) == canonical(opening(**{k:s[k] for k in (
        "actor", "attempts", "campaign", "present", "colocated", "remaining",
        "guarded", "rules")})), "AU_OBJECTIVE_START")


def validate(s):
    require(integer(s["remaining"]) and integer(s["attempts"]), "AU_OBJECTIVE_COUNT")


def choices(s, actor):
    if actor == "CW" and s["result"] is None:
        yield "ATTEMPT", []


def observe(s, actor):
    return dict(remaining=s["remaining"], result=s["result"]) if actor == "CW" else {}


def apply(s, actor, op, args, roll):
    outcome = effect(s["rules"], [roll(s["rules"]["faces"]) for _ in range(2)],
                     guarded=s["guarded"])
    outcome["lost"] |= s["order"]["eliminated"]
    s.update(remaining=s["remaining"]-s["order"]["cost"], attempts=s["order"]["attempts"],
             result=outcome, present=outcome["present"])
