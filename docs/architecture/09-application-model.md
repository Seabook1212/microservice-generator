# 09 · Application model and graph identities

[Telemetry](08-telemetry.md) · [Next · rendering](10-code-generation.md)

## A common intermediate representation

The proposed Python implementation uses Pydantic models with stable serialized identifiers. The parser owns the original request. The planner owns expansion and validation. Renderers read an immutable application model and cannot choose new roles, edges, or database owners.

| Model | Required content |
| --- | --- |
| Application | Name, format version, model and template versions, configuration digests, seeds |
| Service | Stable ID, role, source definition, partition assignments, language, replicas, resource and telemetry profiles |
| Operation | Qualified ID, typed inputs and outputs, constraints, steps, failure mappings, expected effects |
| Call site | Stable step ID, source and target operation IDs, guard, argument mapping, deadline policy, scheduling group |
| Middleware binding | Kind, instance ID, owner, logical partition, allowed actions and conditions |
| Gateway route | HTTP method, path template, target operation, success status, timeout |
| Data and tests | Logical dataset identity, physical manifest, request fixtures, expected results and coverage targets |
| Deployment | Service discovery names, image references, ports, probes, resource budgets, configuration references |

For example, `zone-06.resolveWarehouse` has a fixed branch for `W0011` that calls `warehouse-11.checkStock`. The caller supplies the product ID, warehouse ID, and quantity. The branch exists for every invocation of that operation, but it fires only for the selected warehouse.

## Graph views

| View | Nodes | Edges and interpretation |
| --- | --- | --- |
| Workflow | Logical operations | Data dependencies or required precedence. A local step can satisfy an edge. |
| Endpoint | Qualified operations | Static cross-service call sites with guards and argument mappings |
| Service | Independent application services | Unique caller and callee pairs projected from endpoint calls |
| Middleware | Services and middleware instances | Reads, writes, cache accesses, and ownership boundaries |
| Observed | Actual service or operation identities | Recorded events, optionally aggregated by request or time window |

Keep requested constraints, planned graphs, and observations separate. A custom graph can be compared edge by edge. For a generated family, validate the requested constraints first. After binding, reconstruct the service graph from call sites and compare it exactly with the selected target.

## Serialization and replay

```text
spec/
  input.yaml
  resolved-spec.yaml
  application-model.json
  workflow-graph.json
  endpoint-graph.json
  service-graph.json
  middleware-graph.json
  coverage-plan.json
  generation-report.json
```

The resolved specification expands defaults and presets into explicit operations. Preserve ordered steps and branch priorities. Sort unordered entries by stable ID before computing digests. Keep timestamps, absolute paths, machine identity, credentials, and measured results outside the canonical model.

The report includes graph statistics, constraints, warnings, resource sums, template capabilities, and artifact digests. It records the selected graph even if several valid solutions exist. Re-rendering a saved model requires a compatible format and matching templates. Preserving the model avoids relying on a future planner to choose the same solution.

## Validation gates

Reject duplicate IDs, dangling references, ambiguous paths, invalid semantic types, cycles, unbound branches, illegal writes, and unsupported renderers. Every required operation must have a feasible request, and each declared service edge must be backed by an operation call. A separate test checks generated files and deployed behavior. See [validation measures](../research/evaluation-metrics.md).
