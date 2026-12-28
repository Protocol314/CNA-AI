"""Quote a single directed land step in the development profile.

The caller proves adjacency and supplies a completed, connected route in
edge.way. An empty choice means ordinary terrain even when a route exists.
Rail denotes a crossing facility only. Transport is outside this operation.
"""

from fractions import Fraction


_WAYS = ("", "road", "track", "rail")
_KINDS = ("line", "recon", "motor_recon", "light_truck", "motorcycle", "convoy", "engineer")


def _number(value):
    if type(value) not in (int, str, Fraction):
        raise ValueError("UNRESOLVED_TERRAIN_VALUE")
    try:
        amount = Fraction(value)
    except (ValueError, ZeroDivisionError):
        raise ValueError("UNRESOLVED_TERRAIN_VALUE") from None
    if amount < 0:
        raise ValueError("UNRESOLVED_TERRAIN_VALUE")
    return amount


def _pair(row, motor):
    if type(row) not in (list, tuple) or len(row) < 3:
        raise ValueError("UNRESOLVED_TERRAIN_COLUMNS")
    return _number(row[int(motor)]), _number(row[2]) if motor else Fraction()


def _listed(rules, key, kind):
    classes = rules.get(key)
    if type(classes) not in (list, tuple) or any(k not in _KINDS for k in classes):
        raise ValueError("UNRESOLVED_TERRAIN_CLASSES")
    return kind in classes


def quote(unit, origin, destination, edge, way, rules) -> tuple[Fraction, Fraction]:
    """Return exact (CP, BP) without committing a move or making a breakdown roll."""
    motor, kind = unit.motor, unit.kind
    obstacle = edge.obstacle
    if type(motor) is not bool or unit.side not in ("AX", "CW") or kind not in _KINDS:
        raise ValueError("UNRESOLVED_UNIT_CLASS")
    if kind == "convoy":
        raise ValueError("UNRESOLVED_CONVOY")
    if type(rules) is not dict or type(rules.get("terrain")) is not dict or type(rules.get("crossing")) is not dict:
        raise ValueError("UNRESOLVED_TERRAIN_TABLE")
    terrain, crossings = rules["terrain"], rules["crossing"]
    for cell in (origin, destination):
        if type(cell.land) is not str or cell.land not in terrain:
            raise ValueError("UNRESOLVED_LAND")
        if type(cell.rain) is not bool or type(cell.west) is not bool:
            raise ValueError("UNRESOLVED_LOCATION")
        if cell.mine != "":
            raise ValueError("UNRESOLVED_MINE")
    if unit.side == "CW" and destination.west:
        raise ValueError("ILLEGAL_WEST")
    if obstacle in ("sea", "lake"):
        raise ValueError("ILLEGAL_WATER")
    if type(obstacle) is not str or (obstacle and obstacle not in crossings):
        raise ValueError("UNRESOLVED_CROSSING")
    if edge.way not in _WAYS:
        raise ValueError("UNRESOLVED_CONNECTION")
    if way not in _WAYS or (way and edge.way != way):
        raise ValueError("ILLEGAL_ROUTE")
    if way == "track" and rules.get("dev_d10") is not True:
        raise ValueError("UNRESOLVED_TRACK_PROFILE")

    if destination.land == "desert" and _listed(rules, "desert_excluded", kind):
        raise ValueError("ILLEGAL_DESERT")
    if (motor and "salt" in (origin.land, destination.land)
            and not _listed(rules, "salt_allowed", kind)):
        if way == "road":
            raise ValueError("UNRESOLVED_SALT_ROAD")
        if way != "track":
            raise ValueError("ILLEGAL_SALT")
    if destination.land == "swamp":
        if way == "rail":
            raise ValueError("UNRESOLVED_SWAMP_RAIL_COST")
        if way != "road":
            raise ValueError("ILLEGAL_SWAMP")
    if motor and (obstacle == "cliff_up" or (obstacle == "cliff_down" and way != "track")):
        raise ValueError("ILLEGAL_ESCARPMENT")
    if motor and obstacle == "major" and way not in ("road", "rail"):
        raise ValueError("ILLEGAL_MAJOR_CROSSING")

    if obstacle == "wadi":
        if origin.rain != destination.rain:
            raise ValueError("UNRESOLVED_WADI_WEATHER")
        if destination.rain:
            if way == "rail":
                raise ValueError("UNRESOLVED_RAIN_RAIL")
            if way != "road":
                raise ValueError("ILLEGAL_RAIN_WADI")
            cp, bp = _pair(rules.get("road"), motor)
            return cp + _number(rules.get("rain_wadi")), bp
    if way == "road":
        return _pair(rules.get("road"), motor)

    cp, bp = _pair(terrain[destination.land], motor)
    edge_cp = edge_bp = Fraction()
    if obstacle and not (motor and obstacle == "major" and way == "rail"):
        edge_cp, edge_bp = _pair(crossings[obstacle], motor)
    if way == "track":
        factor = _number(rules.get("track_factor"))
        if not 0 < factor < 1:
            raise ValueError("UNRESOLVED_TRACK_FACTOR")
        cp, bp = cp * factor, bp * factor
        if not (motor and obstacle == "cliff_down"):
            edge_cp, edge_bp = edge_cp * factor, edge_bp * factor
    return cp + edge_cp, bp + edge_bp
