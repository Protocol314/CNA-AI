"""AV. Weather by OS. The host must supply a corroborated date or an explicit DEV row.

Stock water and fuel are exposed stores only. Carried drinking water,
in-use fuel and well capacity remain separate. Losses stay rational until
a logistics policy can settle their rounding.
"""
from fractions import Fraction
import re
from itertools import product
from .kernel import SIDES, canonical, integer, require, token
from .terrain import WEATHER, number as _short_number

name = "AV/weather-v1"
TYPES = ("land", "delta", "coast", "sea", "outside", "air_base")
SECTIONS = "ABCDE"


def number(value):
    """Accept the growing reduced fractions produced by repeated evaporation."""
    if type(value) is not str or len(value) <= 96:
        return _short_number(value)
    # At most two further decimal digits per numerator and denominator per OS
    # for the 333 stages of a campaign, plus the original short amount.
    require(len(value) <= 1600 and re.fullmatch(r"[1-9][0-9]*/[1-9][0-9]*",value),
            "UNRESOLVED_AV_QUANTITY")
    amount = Fraction(value)
    require(str(amount) == value,"UNRESOLVED_AV_QUANTITY")
    return amount


def _season(calendar, gt):
    require(type(calendar) is dict, "UNRESOLVED_AV_CALENDAR")
    matches = []
    for label, intervals in calendar.items():
        require(token(label) and type(intervals) is list, "UNRESOLVED_AV_SEASON")
        for span in intervals:
            require(type(span) is list and len(span) == 2 and all(integer(i, 1) for i in span)
                    and span[0] <= span[1] <= 111, "UNRESOLVED_AV_INTERVAL")
            if span[0] <= gt <= span[1]:
                matches.append(label)
    require(len(matches) == 1, "UNRESOLVED_AV_DATE")
    return matches[0]


def reconcile(rules, calendar, gt):
    label = _season(rules.get("seasons"), gt)
    require(label == _season(calendar, gt), "UNRESOLVED_AV_CONFLICT")
    return label


def read(rules, season, dice):
    f = rules.get("faces")
    require(integer(f, 2) and f < 10 and type(dice) is list and len(dice) == 2
            and all(integer(v, 1) and v <= f for v in dice), "AV_DICE")
    row = rules.get("weather", {}).get(season)
    require(type(row) is dict, "UNRESOLVED_AV_ROW")
    pair, matches = 10*dice[0]+dice[1], []
    for kind, bounds in row.items():
        require(kind in WEATHER and type(bounds) is list and len(bounds) == 2
                and all(integer(v) and 1 <= v//10 <= f and 1 <= v%10 <= f for v in bounds)
                and bounds[0] <= bounds[1], "UNRESOLVED_AV_BAND")
        if bounds[0] <= pair <= bounds[1]:
            matches.append(kind)
    require(len(matches) == 1, "UNRESOLVED_AV_PAIR")
    return matches[0]


def _site(c):
    require(type(c) is dict and c.get("kind") in TYPES and token(c.get("section"))
            and len(c["section"]) == 1 and c["section"] in SECTIONS
            and (c["kind"] != "air_base" or c["section"] == "E"), "AV_SITE")


def localize(kind, zones, cell):
    _site(cell)
    require(kind in WEATHER and type(zones) is str and all(x in SECTIONS for x in zones),
            "AV_ZONE")
    if cell["kind"] == "outside" or kind in ("sand", "rain") and cell["section"] not in zones:
        return "normal"
    if kind == "sand" and cell["kind"] in ("delta", "sea"):
        return "normal"
    return kind


def opening(*, date, initiative, rules, sites, calendar=None, dev_season=None):
    require(type(date) is list and len(date) == 2 and all(integer(x, 1) for x in date)
            and date[0] <= 111 and date[1] <= 3 and initiative in SIDES, "AV_DATE")
    require(type(rules) is dict and integer(rules.get("faces"), 2) and rules["faces"] < 10
            and type(rules.get("weather")) is dict and integer(rules.get("water"), 1)
            and integer(rules.get("loss")) and rules["loss"] <= 100, "AV_TABLE")
    n, zones = rules["faces"], rules.get("zones")
    require(type(zones) is list and len(zones) == n and all(token(z) and len(set(z)) == len(z)
            and set(z) <= set(SECTIONS) for z in zones), "AV_LOCATION")
    if dev_season is not None:
        require(token(dev_season) and calendar is None, "AV_PROFILE")
        season = dev_season
    else:
        season = reconcile(rules, calendar, date[0])
    for pair in product(range(1, n+1), repeat=2):
        read(rules, season, list(pair))
    require(type(sites) is dict and sites, "AV_SITES")
    for key, c in sites.items():
        _site(c)
        require(token(key) and not {"demand", "weather", "construction", "flight"}.intersection(c)
                and integer(c.get("capacity")) and integer(c.get("well"))
                and c["well"] <= c["capacity"] and all(number(c.get(k, 0)) >= 0
                for k in ("water", "fuel", "consumed", "carried")), "AV_STOCK")
    return dict(date=date, initiative=initiative, rules=rules, sites=sites, calendar=calendar,
                season=season, dev_season=dev_season, mode="DEV_ROW" if dev_season else "AGREED",
                weather=None, dice=[], area="")


def validate_initial(s):
    require(canonical(s) == canonical(opening(**{k:s[k] for k in
            ("date", "initiative", "rules", "sites", "calendar", "dev_season")})), "AV_INITIAL")


def validate(s):
    require(s["weather"] is None or s["weather"] in WEATHER, "AV_WEATHER")
    for c in s["sites"].values():
        require(0 <= c["well"] <= c["capacity"] and all(number(c.get(k, 0)) >= 0
                for k in ("water", "fuel")), "AV_STOCK")


def choices(s, actor):
    if actor == s["initiative"] and s["weather"] is None:
        yield "DETERMINE", []


def observe(s, actor):
    return {k:s[k] for k in ("date", "season", "weather", "area", "mode")}


def apply(s, actor, op, args, roll):
    rules = s["rules"]
    dice = [roll(rules["faces"]) for _ in range(2)]
    kind = read(rules, s["season"], dice)
    area = SECTIONS
    if kind in ("rain", "sand"):
        dice.append(roll(rules["faces"]))
        area = rules["zones"][dice[-1]-1]
    s.update(weather=kind, dice=dice, area=area)
    for cell in s["sites"].values():
        local = localize(kind, area, cell)
        clear = local in ("hot", "normal")
        cell.update(weather=local, construction=clear, flight=clear,
                    demand=rules["water"] if local == "hot" else 1)
        if local == "rain":
            cell["well"] = cell["capacity"]
        elif local == "hot":
            for k in ("fuel", "water"):
                cell[k] = str(number(cell.get(k, 0)) * Fraction(100-rules["loss"], 100))
