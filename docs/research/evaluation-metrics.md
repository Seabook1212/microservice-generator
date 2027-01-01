# Evaluation metrics and acceptance criteria

[Experiments](experimental-design.md) · [Test design](../architecture/11-test-generation.md)

## Generator evaluation

A configuration, a build, a deployment, and an individual API request have different units of analysis. Record the numerator and denominator of every rate. Report an empty denominator as not applicable.

| Measure | Definition |
| --- | --- |
| Generation success | Complete output archives divided by eligible generation attempts |
| Build success | Applications for which all required images build, divided by applications submitted for building |
| Deployment success | Deployments reaching verified readiness within the specified timeout divided by deployment attempts |
| API test pass rate | Passed required cases divided by scheduled required cases, with blocked and missing cases separately identified |
| Workflow success | Completed workflows satisfying all expected outcomes divided by attempted workflows |
| End-to-end success | Eligible configurations passing all required stages divided by eligible configurations submitted |

Record rejection counts for contradictory inputs, unsupported features, and exhausted planning budgets separately. Do not discard valid configurations that failed. A correct business rejection such as insufficient stock can pass a negative test.

Measure planning, rendering, packaging, building, deployment, initialization, and verification time separately. Record peak generator memory, generated file count and bytes, image storage accounting for shared layers, and Kubernetes object counts. Identify warm and cold build caches.

## Configuration fidelity

Check the requested family, service and root counts, edge bounds, degrees, depth, and any pinned assignments against the planned graph. Project concrete call bindings back onto service pairs. The projected graph must equal the frozen service graph. For an explicit custom topology, compare named vertices and directed edges exactly.

Check public routes, contract fields, table owners, middleware targets, replica counts, and resource allocations independently. Compare deployed resources with the archived effective manifests, including environment overrides.

## Observed coverage

Let T be the set of required targets declared before testing and O the set verified by observations.

```text
coverage(T, O) = |T ∩ O| / |T|
missing        = T − O
unexpected     = O − T
```

| Target | Identity and required evidence |
| --- | --- |
| Service | Stable application service ID with an observed handler invocation |
| Business endpoint | Qualified service and operation ID with the expected result |
| Public route | HTTP method and path template matched at the gateway |
| Service edge | Ordered caller and callee service IDs with correlated call evidence |
| Middleware operation | Service, resource, action, and required branch outcome, supported by spans and state checks |
| Workflow | Named scenario and expected outcome, including required rejections |

The first release targets full coverage of declared, executable reference cases and zero unexpected service edges. Report unresolved targets explicitly. A missing trace cannot be counted as verified. Separately test multiplicities, causal ordering, side effects, and state. Full edge coverage does not exclude a duplicated write.

The [30-service plan](../architecture/04-service-api-planner.md) predicts 30 distinct services and 29 edges from 16 order creations. Those creations exercise 30 of the 61 business operations. Sixteen quotes add 29 new operations because catalog price lookup is shared. Two retrievals complete the set. These are planned counts. Recompute actual coverage from the acceptance run and independently for the performance workload.

## Detection and localization

Use a published monitoring-window labeling policy based on verified onset and recovery. Report the treatment of partial, missing, and recovery windows. Compare models on identical windows and episodes.

| Measure | Definition |
| --- | --- |
| Precision | True positive windows divided by all predicted positive windows |
| Recall | True positive windows divided by all labeled positive windows |
| F1 | Harmonic mean of precision and recall |
| False positive rate | False positive windows divided by labeled negative windows |
| Detection delay | Time from verified onset to first qualifying alarm for that episode. Report missed episodes and observation horizon separately. |
| Service Top-k accuracy | Eligible cases with the initiating service in the first k guesses divided by eligible cases |
| Mean reciprocal rank | Mean of the reciprocal of the correct result's one-based rank. Assign zero when the answer is absent. |
| Pod and fault type accuracy | Report exact Pod UID and exact fault type separately on cases with verified labels. |
| Joint Pod–fault Top-k | A case succeeds only when one of the first k candidate pairs matches both the correct Pod UID and fault type. |

Predefine candidate sets, ties, and the treatment of undetected incidents. Report conditional localization among detected cases alongside end-to-end localization across all eligible cases. Keep database-initiated cases distinct if a model only ranks application services.

## Runtime cost

Measure extraction and preprocessing time, inference latency, total processing time per window, CPU, peak memory, model size, and telemetry bytes per unit time. Distinguish the cost of offline graph construction from online inference. Report request latency distributions, achieved throughput, and dropped arrivals alongside model metrics so an overloaded workload client cannot masquerade as a faster application.
