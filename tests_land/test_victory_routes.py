"""Small directed synthetic graphs for the campaign supply-distance probe."""
from copy import deepcopy
from itertools import permutations, product
import unittest

from land import victory_routes


def sample():
    return dict(sites=["origin", "fork", "transit", "stop", "inland", "remote", "port"],
                bases=["port"], dumps=["stop", "inland"], complete=True,
                supply=[["port", "transit"], ["transit", "inland"], ["stop", "port"]],
                truck=[["origin", "fork", 8], ["fork", "inland", 4], ["origin", "inland", 29],
                       ["origin", "stop", 1], ["inland", "remote", 0], ["fork", "origin", 0]])


def reference(network):
    """Exhaust all simple directed paths, including length zero, independently."""
    def walk(path, arcs, cost=0):
        yield path[-1], cost
        for edge in arcs:
            if edge[0] == path[-1] and edge[1] not in path:
                delta = edge[2] if len(edge) == 3 else 0
                yield from walk(path + [edge[1]], arcs, cost + delta)

    supplied = {end for base in network["bases"]
                for end, _ in walk([base], network["supply"]) if end in network["dumps"]}
    result = {}
    for site in network["sites"]:
        costs = [cost for end, cost in walk([site], network["truck"]) if end in supplied]
        if costs:
            result[site] = min(costs)
    return result


class VictoryRoutes(unittest.TestCase):
    def test_directed_supply_and_truck_legs(self):
        network = sample()
        saved = deepcopy(network)
        result = victory_routes.distances(network)
        self.assertEqual(result, {"origin": 12, "fork": 4, "inland": 0})
        self.assertEqual(network, saved)
        self.assertEqual(list(result), sorted(result))
        for value in network.values():
            if type(value) is list:
                value.reverse()
        self.assertEqual(list(victory_routes.distances(network).items()), list(result.items()))
        network["supply"].append(["port", "stop"])
        self.assertEqual(victory_routes.distances(network),
                         {"origin": 1, "fork": 1, "inland": 0, "stop": 0})

    def test_zero_cost_cycles_and_overlapping_base(self):
        network = sample()
        network["bases"].append("stop")
        network["supply"].extend([["transit", "port"], ["inland", "transit"]])
        network["truck"].extend([["stop", "inland", 0], ["remote", "inland", 0],
                                 ["transit", "remote", 0], ["port", "fork", 187]])
        result = victory_routes.distances(network)
        self.assertEqual(result, reference(network))
        self.assertEqual(result["port"], 188)
        self.assertEqual(result["transit"], 0)
        self.assertTrue(all(type(cost) is int for cost in result.values()))

    def test_empty_authorized_sets_are_disconnected(self):
        for field in ("bases", "dumps", "supply"):
            self.assertEqual(victory_routes.distances(sample() | {field: []}), {})
        self.assertEqual(victory_routes.distances(sample() | {"truck": []}), {"inland": 0})
        lonely = dict(sites=["site"], bases=["site"], dumps=["site"],
                      supply=[], truck=[], complete=True)
        self.assertEqual(victory_routes.distances(lonely), {"site": 0})

    def test_unsupported_dump_may_be_traversed(self):
        network = sample()
        network["truck"].append(["stop", "inland", 6])
        self.assertEqual(victory_routes.distances(network)["origin"], 7)

    def test_explicit_coverage_and_closed_schema(self):
        for key in sample():
            network = sample()
            del network[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                victory_routes.distances(network)
        for bad in (None, [], {}, sample() | {"approved": True}, sample() | {"sites": []},
                    sample() | {"complete": 1}, sample() | {"complete": False}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                victory_routes.distances(bad)
        for key in ("sites", "bases", "dumps", "supply", "truck"):
            values = sample()[key]
            for bad in (None, tuple(values), values + [values[0]], values + [False]):
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    victory_routes.distances(sample() | {key: bad})
        for key in ("bases", "dumps"):
            with self.assertRaises(ValueError):
                victory_routes.distances(sample() | {key: ["missing"]})

    def test_illegal_unreachable_edges_still_rejected(self):
        for key in ("truck", "supply"):
            suffix = [0] if key == "truck" else []
            for raw in (["port", "port"], ["remote", "ghost"], ["", "stop"],
                        [True, "stop"], [[], "fork"], ["stop"], ["stop", "port", 2]):
                network = sample()
                network["bases"].clear()
                network[key].append(raw + suffix)
                with self.subTest(key=key, edge=raw), self.assertRaises(ValueError):
                    victory_routes.distances(network)
        for cost in (True, False, -1, 0.0, "0", None):
            network = sample()
            network["truck"][0][2] = cost
            with self.subTest(cost=cost), self.assertRaises(ValueError):
                victory_routes.distances(network)
        network = sample()
        network["truck"].append(["origin", "fork", 55])
        with self.assertRaises(ValueError):
            victory_routes.distances(network)

    def test_exhaustive_three_sites(self):
        sites = ["p", "q", "r"]
        arcs = list(permutations(sites, 2))
        graphs = [[list(pair) for i, pair in enumerate(arcs) if mask & (1 << i)]
                  for mask in range(1 << len(arcs))]
        prices = {edge: i % 3 for i, edge in enumerate(arcs)}
        for supply, travel in product(graphs, repeat=2):
            network = dict(sites=sites, bases=["p"], dumps=["q", "r"], complete=True,
                           truck=[edge + [prices[tuple(edge)]] for edge in travel], supply=supply)
            self.assertEqual(victory_routes.distances(network), reference(network), network)

    def test_exhaustive_two_sites_all_base_and_dump_subsets(self):
        sites = ["s", "t"]
        groups = [[], ["s"], ["t"], sites]
        arcs = list(permutations(sites))
        for bases, dumps, supply_mask in product(groups, groups, range(4)):
            supply = [list(edge) for i, edge in enumerate(arcs) if supply_mask & (1 << i)]
            for prices in product((None, 0, 7), repeat=2):
                truck = [list(pair) + [cost] for pair, cost in zip(arcs, prices) if cost is not None]
                network = dict(sites=sites, bases=bases, dumps=dumps, complete=True,
                               truck=truck, supply=supply)
                self.assertEqual(victory_routes.distances(network), reference(network), network)
