# 03 · Topology generation

[Architecture](01-generator-architecture.md) · [Input fields](../specification/application-specification.md) · [Next · service planning](04-service-api-planner.md)

## Graph contract

Let G = (V, E) be a simple directed graph. An edge u → v means at least one operation in u may call an operation in v. Collapse repeated calls and multiple operation pairs into one service edge. Preserve their multiplicities in the execution plan. Exclude self-calls, the gateway, middleware, and monitoring traffic from G.

First-release HTTP graphs must be acyclic. Depth is the largest number of edges on a directed path from a root. A root has zero in-degree. Every root needs a gateway route and every node must be reachable from a routed operation. An additional public route on a descendant does not create another root. The regional example has one root and two services exposed through the gateway.

## Six first-release families

| Kind | Construction | Key checks |
| --- | --- | --- |
| `chain` | Connect each node to its successor in a fixed order. | One root, N − 1 edges, depth N − 1 |
| `star` | Connect one root directly to every other node. | N − 1 edges, root out-degree N − 1 |
| `tree` | Allocate children in breadth-first order within the branching bound, reserving any preset-specific branches. | One root, exactly one parent per non-root, N − 1 edges |
| `layered-dag` | Allocate layer widths, then connect adjacent layers under parent and child capacity bounds. | Nonempty layers, all non-roots reached, no backward edges |
| `random-dag` | Use a seeded topological ordering. Give every non-root an earlier parent, then add permitted forward edges. | Recompute depth after additions, preserve the requested roots and degrees |
| `custom` | Import named vertices and directed edges. | Unique identities, valid endpoints, no duplicate edges, cycles, or unreachable vertices |

A single-node graph has zero edges and depth zero. For random graphs, record the sampling algorithm and seed. A greedy construction does not establish a uniform distribution over feasible graphs.

## Feasibility and construction

For N services, R roots, maximum fan-out b, maximum fan-in a, and depth cap d, necessary conditions include

- N ≤ R × (1 + b + … + bᵈ).
- N − R ≤ |E| ≤ min(N × b, (N − R) × a, N × (N − 1) / 2).
- Adjacent layers of sizes p and q admit at most min(p × q, p × b, q × a) edges and need at least q incoming edges for the second layer.

These bounds can reject impossible inputs early. Passing them does not prove that all constraints can hold together. A single root with fan-out three and depth two reaches at most 13 nodes.

1. Reserve pinned edges, required roots, and any workflow-specific shape. Allocate the remaining nodes in stable order.
2. Ensure at least one incoming edge for every non-root. Add legal edges until the requested count is reached. For adjacent layers, use a bipartite flow network with per-node capacities, unit capacity per candidate edge, and a lower bound of one on incoming flow to each child.
3. Reassign parent edges when an early choice blocks a valid completion. Use bounded backtracking or a constraint solver for coupled requirements.
4. Independently recompute root count, reachability, acyclicity, longest path, and degree distributions. Return the edge list, assignments, constraint report, and seed.

Use NetworkX for graph checks. Distinguish a proven contradiction from a solver timeout. See [algorithm references](../research/related-work.md).

## A reproducible 300-service construction

This mathematical example shows what a coverage workload can achieve. It is separate from the 30-service regional preset. The layer widths are 1, 5, 25, 100, and 169. Use zero-based indices within layers named A through E.

For each integer j from zero through K − 1, define a candidate request path

```text
k = j mod 100
A[0] → B[k mod 5] → C[k mod 25] → D[k] → E[j mod 169]
```

Take the union of these paths as the static graph. A generated request fixture identifies the route at each branch. Targets are fixed before execution.

| K | Family | Edges by layer | Unique services | Maximum out-degree / in-degree | Internal calls across all requests |
| ---: | --- | --- | ---: | --- | ---: |
| 169 | Tree | 5 + 25 + 100 + 169 = 299 | 300 | 5 / 1 | 676 |
| 470 | Layered DAG | 5 + 25 + 100 + 470 = 600 | 300 | 5 / 3 | 1,880 |

The last edge repeats only after 16,900 values of j because 100 and 169 are coprime. Both sets therefore cover every declared edge, with five services and four calls per request. This is a structural calculation. Real requests still require satisfiable business conditions, compatible data, and verification through traces.

## Static and observed dependencies

For one request, record the ordered call events and project them onto distinct edges. The union over a time window gives an observed graph. With consistent service identities and complete declarations, its edges should be a subset of E. A missing edge may reflect conditional routing, failure, sampling, or telemetry loss. An undeclared observed edge needs investigation.

A DAG can visit a shared descendant twice. Count distinct services, edge occurrences, and the longest path separately. A depth limit cannot bound total calls by itself. The [coverage planner](11-test-generation.md) must consider execution branches and repeated visits.
