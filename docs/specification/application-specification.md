# Application specification

[Design overview](../design.md) · [Business model specification](business-model-specification.md) · [Planning algorithm](../architecture/04-service-api-planner.md)

## Proposed format

The first design version is `bench/v1alpha1`. YAML files and JSON request bodies represent the same structure. The CLI and local HTTP API implement the subset listed in the [implementation guide](../implementation.md). Use `GET /v1/schema` for the input structure and `POST /v1/validate` to check cross-field constraints.

Use `name` at the root, `topology.kind` for graph selection, `gateway.type` for the proxy, and `defaults.language` for the implementation. The `application` field in a run plan or test suite refers to an application by name. It is not a wrapper around an application specification.

### Minimal topology input

```yaml
apiVersion: bench/v1alpha1
name: review-small
seed: 42
topology:
  kind: tree
  preset: order-review
  serviceCount: 5
  branchingFactor: 2
```

The proposed `order-review` preset supplies the four default checks and the review route illustrated in [chain.yaml](../../examples/chain.yaml). With five services there is one entry and one service per check. A larger request needs enough distinct checks or another preset. A topology alone cannot establish valid business behavior.

### Input forms

| Form | Example | How the graph is obtained |
| --- | --- | --- |
| Explicit | [Three-service checkout](../../examples/checkout.yaml) | Project typed calls in `services` onto their owning services. |
| Preset | [Chain](../../examples/chain.yaml) and [star](../../examples/star.yaml) | Expand a named workflow and its rules using the requested topology. |
| Advanced preset | [Regional checkout](../../examples/regional-checkout.yaml) | Combine a topology, business partitions, middleware, dataset size, and request bounds. |

Exactly one of `services` and `topology` is present. Explicit mode describes the operations directly. Preset mode uses topology-first hybrid planning. Both produce an explicit resolved specification and pass the same semantic checks.

## Field reference

| Field | Meaning and validation |
| --- | --- |
| `apiVersion`, `name` | Required version and application ID. IDs used in Kubernetes names must be valid DNS labels after deterministic expansion. Reject collisions. |
| `seed` | Integer for deterministic planning. Record the resolved seed even when the preset provides it. |
| `defaults` | Initial values are `language: python-fastapi`, `replicas: 1`, and `timeoutMs: 2000`. Counts and durations must be positive integers. |
| `services` | Named services with `operations`. Each operation declares `input`, optional `constraints`, ordered `steps`, and `result`. |
| `topology` | Graph family, workflow preset, counts, and constraints. See below. |
| `business` | Domain parameters. For regional checkout, logical cardinalities and physical partition counts are distinct. |
| `components` | Named PostgreSQL or Redis components. Default mode is `shared`. Explicit bindings refer to component IDs. |
| `tables` | Owner, component, primary key, fields, and optional literal `seedRows`. A table belongs to one service. |
| `dataset` | Seed and entity counts for generated data. A literal and a generated recipe cannot both own the same rows. |
| `gateway` | Optional type, default `envoy`, and the public routes. The first renderer targets standalone Envoy Proxy. |
| `resources`, `telemetry`, `testing` | Proposed overrides for resource profiles, signal collection, and validation targets. Unsupported options must fail validation. |

The first implementation should reject duplicate keys, unknown fields, invalid cross-references, and ambiguous method/path pairs. Local YAML parsing must reject arbitrary object construction. Neither the local library nor the API accepts executable templates from a specification.

## Topology fields

| Field | Meaning |
| --- | --- |
| `kind` | `chain`, `star`, `tree`, `layered-dag`, `random-dag`, or `custom` |
| `preset` | Workflow model to expand. The reference cases use `order-review` and `regional-checkout`. |
| `serviceCount`, `edgeCount` | Exact business service and unique dependency counts. Derive the edge count where the family fixes it. |
| `entryServiceCount` | Number of zero-in-degree roots, default one. The number of public HTTP routes is independent. |
| `maxDepth`, `maxFanIn`, `maxFanOut` | Hard bounds on path length in edges and distinct parents or children |
| `branchingFactor`, `layerCount` | Tree child bound and number of graph layers respectively. Layer count includes the roots' layer. |
| `nodes`, `edges` | For custom graphs, named IDs and directed pairs. Reject any disagreement with explicit counts. |
| `execution` | `sequential`, `parallel`, or `mixed`. A preset may constrain scheduling. In mixed mode each group specifies its schedule. |
| `maxServicesPerRequest`, `maxCallsPerRequest` | Separate bounds for distinct application services visited and all internal HTTP invocations |
| `checks` | Ordered parameterized business rules for the review preset. Each check has a unique ID. |

Every graph family is a first-release target. A particular preset need not support every family. Reject an incompatible combination. A single-root chain of 300 reachable services cannot satisfy a ten-service request cap if the last node is reachable only by traversing the chain.

## Regional checkout parameters

The [reference input](../../examples/regional-checkout.yaml) has four regions, two zones per region, and two warehouses per zone. The model fixes the logical geography and a balanced parent-preserving partition map. The first three comparison layouts use the following assignments.

| Name | `business.partitions` (region, zone, warehouse) | `serviceCount` | `edgeCount` |
| --- | --- | ---: | ---: |
| `regional-checkout-14` | 4, 4, 4 | 14 | 13 |
| `regional-checkout-22` | 4, 8, 8 | 22 | 21 |
| `regional-checkout-30` | 4, 8, 16 | 30 | 29 |

Change the name, partition counts, service count, and edge count together. The total equals two fixed services plus the three partition counts. Keep the dataset seed and business inputs unchanged. The planner must reject a partition layout that would split ownership ambiguously.

## Gateway bindings

Each route supplies `method`, `path`, and `target` in the form `service.operation`. Optional `successStatus` defaults to 200. Bind GET variables by name and bind POST inputs from JSON. Internal calls use `POST /internal/v1/{operation}`. Compile public paths into an allowlist and reject overlapping templates for the same method. The gateway never accepts client-supplied destinations.

## Management API

| Proposed endpoint | Contract |
| --- | --- |
| `POST /v1/validate` | Validate the supplied application. Return counts and warnings or HTTP 422 with field-level errors. |
| `POST /v1/plan` | Return resolved inputs, service and operation graphs, bindings, capacity estimates, constraints, and coverage targets. |
| `POST /v1/generate` | Revalidate the request, freeze the model, render artifacts, and return a ZIP archive. |
| `GET /v1/domains`, `GET /v1/service-types` | Optional discovery of versioned domain models and supported roles. |
| `GET /v1/operations`, `GET /v1/topologies` | Optional discovery of operation patterns and topology capabilities. |

A diagnostic for a proven constraint conflict could be represented as follows.

```json
{
  "code": "INFEASIBLE_TOPOLOGY",
  "path": "topology.serviceCount",
  "requested": 300,
  "maximumReachable": 13,
  "reason": "One root, maximum depth 2 and maximum fan-out 3"
}
```

Use a distinct `SEARCH_BUDGET_EXHAUSTED` outcome for unresolved search. Do not relax the input implicitly. Limit request size, model expansion, nesting, and archive size. Never accept a server filesystem path from a caller.

## Related documents

[Acceptance cases](../../examples/checkout-test.yaml) contain ordered requests, fixture preparation, and expected outcomes. The [run plan](../../examples/checkout-run.yaml) describes traffic, phases, and variants. Both remain separate from the reusable application build.
