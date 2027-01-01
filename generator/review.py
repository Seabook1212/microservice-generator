"""Workflow presets for all-rule review and bounded, single-path requests."""

import itertools

import networkx as nx

from .spec import Check, Route, require
from .topology import graph

DEFAULT_CHECKS = [
    Check(id="quantity", field="quantity", rule="between", min=1, max=10),
    Check(id="price", field="unitCents", rule="between", min=1, max=50000),
    Check(id="shipping", field="region", rule="oneOf", values=["CN", "TH"]),
    Check(id="payment", field="method", rule="oneOf", values=["card", "transfer"]),
]


def review(m):
    t = m.s.topology
    g = graph(t, m.s.seed)
    order = list(nx.topological_sort(g))
    roots = [v for v in order if not g.in_degree(v)]
    require(
        len(roots) == 1, "topology.entryServiceCount", "Review presets require one root"
    )
    root = roots[0]

    def key(v):
        return f"{v}.evaluate"

    if not m.routes:
        m.routes = [Route(method="POST", path="/api/orders/review", target=key(root))]
    route = m.public(key(root))
    if t.preset == "partition-review":
        require(
            not t.checks and t.execution == "sequential",
            "topology",
            "Partition review uses its own sequential checks",
        )
        return partition(m, g, order, route)
    checks = t.checks if t.checks is not None else DEFAULT_CHECKS
    require(
        len(checks) >= max(1, len(order) - 1),
        "topology.checks",
        "Provide a rule for each worker or use partition-review",
    )
    require(
        len({c.id for c in checks}) == len(checks),
        "topology.checks",
        "Duplicate rule id",
    )
    types, good, bad = {}, {}, {}
    groups = {node: [] for node in order}
    workers = order[1:] or order
    q, r = divmod(len(checks), len(workers))
    bounds = {}
    choices = {}
    for i, c in enumerate(checks):
        error = f"topology.checks[{i}]"
        field = c.field
        ref = f"data[{field!r}]"
        if c.rule == "between":
            require(
                c.min is not None
                and c.max is not None
                and c.min <= c.max
                and c.values is None
                and field not in choices,
                error,
                "Invalid numeric rule",
            )
            low, high = bounds.get(field, (c.min, c.max))
            bounds[field] = max(low, c.min), min(high, c.max)
            require(
                bounds[field][0] <= bounds[field][1], error, "No common valid value"
            )
            types[field] = "int"
            good[field] = bounds[field][0]
            bad[field] = bounds[field][1] + 1
            cond = f"{c.min} <= {ref} <= {c.max}"
        else:
            require(
                c.values and c.min is None and c.max is None and field not in bounds,
                error,
                "Invalid categorical rule",
            )
            vals = choices.setdefault(field, set(c.values))
            vals.intersection_update(c.values)
            require(vals, error, "No common valid value")
            types[field] = "string"
            good[field] = min(vals)
            value = "invalid"
            while value in vals:
                value += "_"
            bad[field] = value
            cond = f"{ref} in {c.values!r}"
        worker = workers[
            i // (q + 1) if i < (q + 1) * r else r + (i - (q + 1) * r) // q
        ]
        groups[worker].append(cond)
    require(len(types) <= 64, "topology.checks", "At most 64 distinct fields")
    costs = {}
    for v in reversed(order):
        children = list(g.successors(v))
        costs[v] = sum(1 + costs[w] for w in children)
        require(
            costs[v]
            <= min(
                5000, t.maxCallsPerRequest if t.maxCallsPerRequest is not None else 5000
            ),
            "topology.maxCallsPerRequest",
            "Expanded review exceeds the call budget",
        )
        lines = ["checks = [" + ", ".join(groups[v]) + "]"]
        calls = []
        for w in children:
            m.call(key(v), key(w))
            calls.append(f"call({key(w)!r}, data)")
        if calls and (
            t.execution == "parallel" or t.execution == "mixed" and len(calls) > 1
        ):
            lines.append("results = await join(" + ", ".join(calls) + ")")
            lines.append("checks.extend(item['approved'] for item in results)")
        else:
            lines.extend(f"checks.append((await {c})['approved'])" for c in calls)
        lines.append("return {'approved': all(checks)}")
        m.add(
            key(v),
            types,
            {"approved": "bool"},
            lines,
            role="review" if v == root else "validator",
        )
    require(
        len(g) <= (t.maxServicesPerRequest or len(g)),
        "topology.maxServicesPerRequest",
        "Review visits every service",
    )
    for inp, out in [(good, True), (bad, False)]:
        m.case(
            "POST",
            route.path,
            inp,
            route.successStatus,
            result={"approved": out},
            calls=costs[root],
        )


def partition(m, g, order, public):
    """Build one witness per uncovered edge using fixed forward and reverse paths."""
    t = m.s.topology
    depth = nx.dag_longest_path_length(g)
    require(
        (t.maxServicesPerRequest or len(g)) >= depth + 1
        and (t.maxCallsPerRequest is None or t.maxCallsPerRequest >= depth),
        "topology",
        "Path exceeds request bounds",
    )
    prefix = nx.single_source_shortest_path(g, order[0])
    tail = {}
    for v in reversed(order):
        tail[v] = [v] + (tail[next(iter(g[v]))] if g[v] else [])
    todo = set(g.edges())
    branches = {v: {} for v in order}
    witnesses = []
    for a, b in sorted(g.edges(), key=lambda e: -len(prefix[e[0]])):
        if (a, b) not in todo:
            continue
        route = prefix[a] + tail[b]
        todo.difference_update(itertools.pairwise(route))
        witnesses.append(route)
    steps = 0
    for i, route in enumerate(witnesses or [order]):
        steps += len(route)
        require(steps <= 40000, "topology", "Partition route expansion exceeds budget")
        for a, b in itertools.pairwise(route):
            branches[a][i] = b + ".evaluate"
        m.case(
            "POST",
            public.path,
            {"partition": i, "quantity": 1},
            public.successStatus,
            expectedPath=route,
            result={"approved": True},
            calls=len(route) - 1,
        )
    for i, v in enumerate(order):
        lines = [f"approved = 1 <= data['quantity'] <= {10 + i % 17}"]
        if g[v]:
            for w in g[v]:
                m.call(v + ".evaluate", w + ".evaluate", "partition")
            lines.extend(
                [
                    f"target = {branches[v]!r}.get(data['partition'])",
                    "if target is None: raise Failure(422, 'UNKNOWN_PARTITION')",
                    "child = await call(target, data)",
                    "approved = approved and child['approved']",
                ]
            )
        lines.append("return {'approved': approved}")
        m.add(
            v + ".evaluate",
            {"partition": "int", "quantity": "int"},
            {"approved": "bool"},
            lines,
            role="partition-validator",
        )
