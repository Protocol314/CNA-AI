"""AE contact, free relocation and later towing on a directed movement graph.

The host supplies passable edges, prices, protection and eligibility. Search
limits bound the development fixture only. An incomplete menu is never offered.
"""
from heapq import heappop, heappush

from .kernel import integer, require, token


_MAX_EDGES = 8192
_MAX_PATHS = 4096
_MAX_PATH_CELLS = 65536


def _graph(network, start):
    require(type(network) is list and 0 < len(network) <= _MAX_EDGES, "AE_NETWORK")
    out = {}
    for edge in network:
        require(type(edge) is list and len(edge) == 3, "AE_EDGE")
        a, b, cost = edge
        require(token(a) and token(b) and a != b and integer(cost, 1), "AE_EDGE")
        require(b not in out.setdefault(a, {}), "AE_DUPLICATE_EDGE")
        out[a][b] = cost
        out.setdefault(b, {})
    require(token(start) and start in out, "AE_ORIGIN")
    return out


def _sites(graph, names):
    require(type(names) is list and len(names) <= len(graph)
            and all(token(h) and h in graph for h in names)
            and len(set(names)) == len(names), "AE_SITES")
    return set(names)


def nodes(network):
    require(type(network) is list and network and type(network[0]) is list
            and network[0], "AE_NETWORK")
    return set(_graph(network, network[0][0]))


def contact(network, start, location, qualified, protected):
    """Only the mover's directed edge into the marker can establish contact."""
    graph = _graph(network, start)
    require(type(qualified) is bool and type(protected) is bool, "AE_QUALIFICATION")
    require(token(location) and location in graph, "AE_LOCATION")
    return qualified and not protected and start in graph[location]


def _prefixes(start, allowed, budget):
    # Each non-empty prefix is itself a legal stopping choice. Breadth first
    # enumeration and sorted neighbors make ties independent of input order.
    found = []
    cells = 0
    layer = [([], budget)]
    while layer:
        following = []
        for path, remaining in layer:
            here = path[-1] if path else start
            for dest, price in allowed[here]:
                if price > remaining or dest == start or dest in path:
                    continue
                cells += len(path) + 1
                require(len(found) < _MAX_PATHS and cells <= _MAX_PATH_CELLS,
                        "UNRESOLVED_AE_ROUTE_LIMIT")
                prefix = path + [dest]
                found.append(prefix)
                following.append((prefix, remaining - price))
        layer = following
    return found


def relocations(network, start, blocked, maximum):
    """Immediate free relocation counts hexes, not the later CP tariff."""
    graph = _graph(network, start)
    forbidden = _sites(graph, blocked)
    require(integer(maximum), "AE_RANGE")
    edges = {a: [(b, 1) for b in sorted(row) if b not in forbidden]
             for a, row in graph.items()}
    return [[]] + _prefixes(start, edges, maximum)


def routes(network, start, depots, blocked, budget):
    """Offer all affordable prefixes of globally minimum-cost depot routes."""
    graph = _graph(network, start)
    forbidden = _sites(graph, blocked)
    targets = _sites(graph, depots) - forbidden
    require(integer(budget), "AE_BUDGET")
    if start in forbidden or start in targets or not targets or not budget:
        return []

    # Multi-source Dijkstra on reversed edges keeps the original direction's
    # tariff. Starting at the depots permits a horizon shorter than the route.
    reverse = {h: [] for h in graph}
    for a, row in graph.items():
        if a not in forbidden:
            for b, cost in row.items():
                if b not in forbidden:
                    reverse[b].append((a, cost))
    distance = {h: 0 for h in targets}
    queue = [(0, h) for h in sorted(targets)]
    while queue:
        current, b = heappop(queue)
        if distance[b] != current:
            continue
        for a, price in reverse[b]:
            tentative = current + price
            if a not in distance or tentative < distance[a]:
                distance[a] = tentative
                heappush(queue, (tentative, a))
    if start not in distance:
        return []
    best = {a: [(b, price) for b, price in sorted(graph[a].items())
                if b in distance and distance[b] + price == distance[a]]
            for a in distance}
    return _prefixes(start, best, budget)
