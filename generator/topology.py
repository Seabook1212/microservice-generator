"""Construct a DAG before binding its edges to executable calls."""

import itertools
import math
import random

import networkx as nx

from .spec import RESERVED, Invalid, require

KINDS = ("chain", "star", "tree", "layered-dag", "random-dag", "custom")


def verify(g, t=None):
    require(
        not RESERVED.intersection(g),
        "services",
        "Service ID collides with infrastructure",
    )
    require(
        nx.is_directed_acyclic_graph(g), "topology", "Synchronous calls must be acyclic"
    )
    stats = {
        "serviceCount": len(g),
        "edgeCount": g.number_of_edges(),
        "entryServiceCount": sum(d == 0 for _, d in g.in_degree()),
        "maxDepth": nx.dag_longest_path_length(g),
        "maxFanIn": max(dict(g.in_degree()).values()),
        "maxFanOut": max(dict(g.out_degree()).values()),
    }
    if t:
        for key, value in stats.items():
            bound = getattr(t, key)
            if bound is not None:
                require(
                    value <= bound if key.startswith("max") else value == bound,
                    "topology." + key,
                    f"Requested {bound}, planned {value}",
                    "INFEASIBLE_TOPOLOGY",
                )
        if t.branchingFactor is not None:
            require(
                stats["maxFanOut"] <= t.branchingFactor,
                "topology.branchingFactor",
                "Too many children",
            )
    return stats


def graph(t, seed):
    n = t.serviceCount
    roots = t.entryServiceCount
    require(roots <= n, "topology.entryServiceCount", "More roots than services")
    require(
        t.kind == "custom" or t.nodes is None and t.edges is None,
        "topology.nodes",
        "Only custom accepts explicit nodes and edges",
    )
    require(
        t.kind == "tree" or t.branchingFactor is None,
        "topology.branchingFactor",
        "Requires tree",
    )
    require(
        t.kind == "layered-dag" or t.layerCount is None and t.layerWidths is None,
        "topology.layerCount",
        "Requires layered-dag",
    )
    if t.kind == "custom":
        require(
            t.nodes and len(set(t.nodes)) == len(t.nodes) and t.edges is not None,
            "topology.nodes",
            "Supply unique nodes and edges",
        )
        g = nx.DiGraph()
        g.add_nodes_from(t.nodes)
        for edge in t.edges:
            require(
                len(edge) == 2 and all(x in g for x in edge) and not g.has_edge(*edge),
                "topology.edges",
                "Unknown endpoint or duplicate edge",
            )
            g.add_edge(*edge)
    else:
        g = nx.DiGraph()
        g.add_nodes_from(range(n))
        if t.kind in ("chain", "star", "tree"):
            require(
                roots == 1,
                "topology.entryServiceCount",
                "This family has exactly one root",
            )
            b = {"chain": 1, "star": n, "tree": t.branchingFactor or t.maxFanOut or 2}[
                t.kind
            ]
            g.add_edges_from(((i - 1) // b, i) for i in range(1, n))
        else:
            make_dag(g, t, random.Random(seed))
        g = nx.relabel_nodes(
            g, {i: ("review" if i == 0 else f"check-{i:02d}") for i in range(n)}
        )
    verify(g, t)
    return g


def make_dag(g, t, rng):
    n = len(g)
    r = t.entryServiceCount
    fan = t.maxFanOut if t.maxFanOut is not None else n
    cap = t.maxFanIn if t.maxFanIn is not None else n
    target = t.edgeCount if t.edgeCount is not None else n - r
    require(
        n - r <= target and (n == r or fan and cap),
        "topology.edgeCount",
        "Every non-root needs a parent",
    )
    if t.kind == "layered-dag":
        widths = t.layerWidths
        if widths is None:
            # Allocate layers in breadth-first order, leaving space for requested depth.
            widths = [r]
            while sum(widths) < n:
                left = n - sum(widths)
                future = max(0, (t.layerCount or 1) - len(widths) - 1)
                size = min(
                    left - future,
                    widths[-1] * min(fan, max(2, (n - 1)) if t.layerCount == 2 else 5),
                )
                require(size > 0, "topology.layerCount", "Inconsistent layer count")
                widths.append(size)
        require(
            widths
            and widths[0] == r
            and sum(widths) == n
            and min(widths) > 0
            and t.layerCount in (None, len(widths)),
            "topology.layerWidths",
            "Layer widths must match root, layer and service counts",
        )
        require(
            all(q <= p * fan for p, q in itertools.pairwise(widths)),
            "topology.layerWidths",
            "Insufficient parent capacity",
        )
        remaining = target - (n - r)
        # Prefer extra edges near the leaves so a witness covers the full
        # prefix. This also gives the documented 5+25+100+470 construction.
        for p, q in reversed(list(itertools.pairwise(widths))):
            extra = min(remaining, min(p * q, p * fan, q * cap) - q)
            # Both indices cycle evenly. After a full period, shift the
            # child index to avoid repeats when widths share factors.
            period = math.lcm(p, q)
            for j in range(q + extra):
                g.add_edge(n - q - p + j % p, n - q + (j + j // period) % q)
            remaining -= extra
            n -= q
        require(
            not remaining,
            "topology.edgeCount",
            "Increase layer capacity or change widths",
            "SEARCH_BUDGET_EXHAUSTED",
        )
        return
    order = list(range(r, n))
    rng.shuffle(order)
    order = list(range(r)) + order
    depth = t.maxDepth if t.maxDepth is not None else n
    for _ in range(24):
        g.clear_edges()
        levels = {node: 0 for node in order[:r]}
        for j in range(r, n):
            ps = [v for v in order[:j] if g.out_degree(v) < fan and levels[v] < depth]
            if not ps:
                break
            a = rng.choice(ps)
            g.add_edge(a, order[j])
            levels[order[j]] = levels[a] + 1
        if len(levels) != n:
            continue
        if g.number_of_edges() == target:
            return
        candidates = [(x, y) for x in order for y in order if levels[x] < levels[y]]
        rng.shuffle(candidates)
        for a, b in candidates:
            if g.out_degree(a) < fan and g.in_degree(b) < cap:
                g.add_edge(a, b)
                if g.number_of_edges() == target:
                    return
    raise Invalid(
        "topology",
        "Could not meet DAG constraints in 24 attempts",
        "SEARCH_BUDGET_EXHAUSTED",
    )
