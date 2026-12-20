"""BB. DEV supply reachability for campaign victory probes (§64.71–72).

The host certifies the site inventory, eligible bases and dumps, usable directed
edges, and a common integer scale for truck costs. Only the truck leg is priced
here. No map adjacency, current control, rule approval or victory follows from
an endpoint label or a distance.
"""
from heapq import heapify, heappop, heappush

from .kernel import integer, require, token


def _sites(values):
    require(type(values) is list and all(token(key) for key in values), "BB_SITES")
    sites = set(values)
    require(len(sites) == len(values), "BB_DUPLICATE_SITE")
    return sites


def _graph(sites, edges, *, truck):
    """Keep supply edges forward and index truck edges by their destination."""
    require(type(edges) is list, "BB_EDGES")
    graph = {key: {} for key in sites}
    width = 3 if truck else 2
    for edge in edges:
        require(type(edge) is list and len(edge) == width, "BB_EDGE")
        a, b = edge[:2]
        require(token(a) and token(b) and a in sites and b in sites and a != b, "BB_ENDPOINTS")
        if truck:
            require(integer(edge[2]), "BB_COST")
            a, b = b, a
        require(b not in graph[a], "BB_DUPLICATE_EDGE")
        graph[a][b] = edge[2] if truck else None
    return graph


def distances(network):
    """Minimum cost from each reachable site to any base-supported dump.

    Omit unreachable origins. A complete empty base or dump list means that no
    such route exists. A site shared by a base and a dump needs no supply edge.
    """
    require(type(network) is dict and network.keys() ==
            {"sites", "bases", "dumps", "supply", "truck", "complete"}, "BB_NETWORK")
    require(network["complete"] is True, "UNRESOLVED_BB_COVERAGE")
    sites = _sites(network["sites"])
    bases, dumps = _sites(network["bases"]), _sites(network["dumps"])
    require(sites and bases <= sites and dumps <= sites, "BB_INVENTORY")
    supply = _graph(sites, network["supply"], truck=False)
    reverse = _graph(sites, network["truck"], truck=True)

    reached, pending = set(bases), list(bases)
    while pending:
        for dest in supply[pending.pop()]:
            if dest not in reached:
                reached.add(dest)
                pending.append(dest)

    # Reverse Dijkstra from all supported dumps preserves each original tariff.
    costs = {key: 0 for key in reached & dumps}
    queue = [(0, key) for key in costs]
    heapify(queue)
    while queue:
        cost, dest = heappop(queue)
        if cost != costs[dest]:
            continue
        for origin, price in reverse[dest].items():
            total = cost + price
            if origin not in costs or total < costs[origin]:
                costs[origin] = total
                heappush(queue, (total, origin))
    return dict(sorted(costs.items()))
