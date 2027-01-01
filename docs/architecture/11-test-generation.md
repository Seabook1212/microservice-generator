# 11 · Test generation and workload coverage

[Source generation](10-code-generation.md) · [Next · deployment](12-kubernetes-deployment.md) · [Metric definitions](../research/evaluation-metrics.md)

## What constitutes a pass

For each request, verify its HTTP status and body, executed operations, call counts, ordering constraints, and persistent effects. A successful response alone cannot confirm a database write or a downstream call. Use trace evidence and independent read-only data checks. Retain the [handwritten cases](../../examples/checkout-test.yaml) as an independent check against mistakes shared by a renderer and its generated tests.

| Test family | Typical assertion |
| --- | --- |
| Schema | Invalid quantity is rejected before downstream calls |
| Functional | Insufficient stock returns 409 and leaves the order absent |
| Integration | The warehouse receives the same product and quantity as checkout |
| Middleware | A cache miss fills a real key and a subsequent hit avoids the product query |
| Topology | The observed service edges and call multiplicities match the selected branch |
| Gateway | Unknown and internal routes cannot be invoked through the public gateway |

## Coverage planner

The target universe contains public routes, qualified business operations, service edges, middleware effects, and required workflow outcomes. Track each category separately. A graph path becomes a test candidate only when the planner can construct inputs and initial state that activate every guard.

1. Start with mandatory positive and negative fixtures. For uncovered edges, construct feasible paths from a public route and propagate constraints back to the request.
2. Predict each candidate's covered targets by following its execution plan. Include prerequisites such as a previous creation or a warm cache.
3. Select the candidate covering the most remaining targets, breaking ties by stable case ID. Keep prerequisite cases in order. Repeat until all targets are covered or no progress is possible.
4. Report unresolved targets and blocking guards. Greedy selection does not guarantee the smallest suite. Avoid enumerating all paths through a large DAG.
5. Run the suite through Envoy, wait for telemetry export, and compare observations with expectations. Never credit planned coverage as measured coverage.

## Regional checkout acceptance suite

For warehouse number w from 1 through 16, use product `P000012`, quantity 2, customer `C000001`, region ceil(w / 4), zone ceil(w / 2), and a distinct reserved order ID. Compare all responses with a separately computed fixture using the region fee schedule. Test the same logical IDs in all three partition variants.

| Cases | Expected evidence |
| --- | --- |
| 16 successful creations | 16 distinct stored orders, all 30 services and all 29 service edges in the largest variant, 64 internal calls |
| 16 quotes | All regional fee, zone estimate, and warehouse lookup operations. No order writes. Another 64 internal calls. |
| 1 order retrieval and 1 product retrieval | Verify the two remaining public operations against existing rows. No service-to-service calls. |
| Additional negative cases | Unknown ID, invalid region and warehouse pairing, duplicate order, insufficient stock, timeout, and rejected internal path |

The first 34 requests are a structural witness for all 61 operations under the specified successful branches. They do not prove coverage of every failure outcome. Measure cache hits and misses explicitly, resetting only the test key when a cold read is required.

## Workload generation

The coverage suite deliberately visits rare paths. A performance workload instead follows an explicit business mix, arrival rate, and popularity distribution. Save the scheduled request list, sequence numbers, expected arrival times, and fixture digests before running it. A timestamped replay or a k6 open-model scenario can drive requests. Report scheduled, started, completed, failed, and dropped requests separately.

The [control and fault plan](../../examples/checkout-run.yaml) schedules 2,100 requests in each run. Reset state and reuse the request sequence. Mark warm-up traffic separately. A fault may prevent downstream execution, so recompute observed coverage for each measurement window. See [the experiment protocol](../research/experimental-design.md).
