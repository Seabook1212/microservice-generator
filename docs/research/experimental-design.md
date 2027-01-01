# Experimental design

[Design overview](../design.md) · [Metrics](evaluation-metrics.md) · [Related work](related-work.md)

## Scope of the evidence

The proposed generator supports controlled studies of system-level anomaly detection, service-level localization, and fine-grained root cause analysis (RCA). Four studies distinguish whether a generated application is executable from how well a diagnosis method performs on its telemetry. All numbers below are proposed settings or structural calculations. No cluster result is reported.

| Study | Question | Main comparison | Evidence |
| --- | --- | --- | --- |
| E1 · Executability and scalability | Can the generator produce working applications across sizes and graph families? | Feasible combinations of service count and topology | Stage success rates, graph fidelity, coverage, time, and peak memory |
| E2 · Service count | How does partition granularity affect detection, localization, and cost? | 14, 22, and 30 services with fixed logical geography | Paired outcome differences and observed service loads |
| E3 · Topology | What changes when services communicate through different graphs? | Matched node and edge counts within comparison groups | Observed paths, call volume, detection delay, and localization accuracy |
| E4 · Fault location | How do failures propagate from different roles? | Root, intermediate, shared, leaf, and separately labeled infrastructure faults | Symptoms over time, verified targets, service and Pod–fault rankings |

## E1 · Feasible experiment matrix

An initial matrix might combine 10, 30, 50, 100, 200, and 300 services with chain, star, tree, layered DAG, and random DAG families and seeds 42, 100, and 2027. This yields 90 candidate configurations before feasibility checks. Test custom graphs separately against explicit fixtures.

A future experiment configuration manager could expand this matrix, record infeasible combinations, and identify equivalent outputs by canonical graph and model digests. Different seed values need not produce different graphs. Treat repeated executions on one graph as repetitions of that configuration. Report how many distinct graphs and workflows were represented.

Use a compatible preset for each case. Four fixed review checks cannot occupy 299 distinct nonempty checking services. A full 300-node chain needs a request that can reach its last node. Record changes to the rule bank and request limits as part of the treatment. Evaluate invalid inputs separately as tests of rejection behavior.

## E2 · Matched regional applications

Use [regional checkout](../architecture/04-service-api-planner.md) with 4 regions, 8 zones, 16 warehouses, 5,000 products, and 80,000 inventory records. The application build changes with the physical mapping. Keep the logical data digest, order IDs, prices, fee rules, and warehouse request sequence identical.

| Application services | Storage services for inventory | Service edges | Successful calls per creation | Logical warehouses affected by one warehouse-service outage |
| ---: | ---: | ---: | ---: | ---: |
| 14 | 4 | 13 | 4 | 4 |
| 22 | 8 | 21 | 4 | 2 |
| 30 | 16 | 29 | 4 | 1 |

The 16 acceptance requests each visit five services. They are useful for verification but too few to characterize performance. Replay a longer calibrated schedule for measurement. Use the same distribution of customer and product IDs and record achieved throughput and cache hit rate.

Partitioning changes per-service traffic, endpoint count, data locality, and fault impact. A fault in one warehouse service affects a different fraction of traffic in each variant. Report that fraction. Separate a comparison at fixed faulty-service count from one at fixed affected traffic share. Varying service count alone cannot explain every difference.

## E3 · Matched graph comparisons

Use the [five-service review examples](../design.md#5-controlled-comparison-of-dependency-topologies) as a preliminary check. For a larger comparison, allocate 29 independent, input-compatible checks to 29 workers plus one entry service.

| Group | Topologies | Services | Distinct edges |
| --- | --- | ---: | ---: |
| A | Chain, star, tree | 30 | 29 |
| B | Layered DAG, random DAG | 30 | 45 |

Use the same rule set, inputs, rejection semantics, and scheduling policy within a group. Verify the final decision and record how often each check executes. For a shared descendant, distinguish repeated evaluations from request-scoped reuse. Restrict repeated evaluation to read-only work. Report measured call volume and depth even with equal edge counts. A comparison across A and B changes edge count too.

## E4 · Control and fault protocol

Start with the [example run plan](../../examples/checkout-run.yaml). Both runs use a single application build. Schedule 10 requests per second for 210 seconds, with 30 seconds of warm-up, 60 of baseline, 60 of intervention, and 60 of recovery. Only the fault variant schedules a 150 ms network delay on inventory responses to orders. Calibrate these values in a pilot.

1. Lock the application, data, image, collector, and workload versions. Define the monitoring window, observation horizon, and thresholds before evaluation.
2. Block runs by cluster, build, and seed. Randomize the execution order of control and fault variants within each block. Restore the data and cache before each run. Verify recovery between runs.
3. Log the chosen Pod UID, scheduled fault, observed onset and recovery, and independent verification. Mark uncertain boundary windows separately. A failed injection is an invalid fault case.
4. Align telemetry by time and identity. Keep workload and injection metadata separate from model inputs. Measure the achieved traffic rate and drop counts.
5. Compare the graph-based teacher, distilled student, and selected baselines on the same held-out runs. Evaluate service localization and joint Pod–fault diagnosis separately. External datasets require an explicit label mapping and their own results.

## Controls and reporting

| Variable class | Examples |
| --- | --- |
| Manipulated inputs | Service count, topology, fault type and position, workload rate, or middleware density in distinct studies |
| Controlled conditions | Workflow and rules, logical data, request sequence, worker count, language, gateway, hardware, sampling, and deployment versions |
| Derived properties | Actual degrees and depth, paths per request, cache behavior, per-service traffic, resource totals, and telemetry loss |
| Outcomes | Detection F1 and delay, localization accuracy, diagnosis accuracy, processing latency, and resource consumption |

Choose a repetition count from pilot variability and the desired precision. Report independent runs, graph seeds, effect sizes, uncertainty intervals, and failed runs. Split training and evaluation by run or topology according to the generalization claim. Adjacent windows from one fault case must not leak across splits. See the [methodological references](related-work.md#experimental-methods).
