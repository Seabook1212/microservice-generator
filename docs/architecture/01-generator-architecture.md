# 01 · Generator architecture

[Design overview](../design.md) · [Application specification](../specification/application-specification.md) · [Next · business models](02-business-model-library.md)

## Purpose and boundaries

The generator translates a declarative specification into an editable, self-contained microservice application. Its first target is an e-commerce benchmark for anomaly detection and root cause analysis (RCA). It runs without an LLM, a model API key, or Kubernetes credentials. With the model library and templates installed locally, planning and rendering can run offline. Building images may require a registry or a package mirror.

A **service** is a separately deployable application component with a stable identity. A service type is a reusable definition. Multiple Pods of a service change the replica count only. The gateway, databases, caches, collectors, and clients appear in the deployment inventory separately.

```mermaid
flowchart TD
    API["Generator API or local library"] --> Parse["Parse and validate input"]
    Parse --> Graph["Construct or import service graph"]
    Library["Versioned business models"] --> Plan["Assign operations and bind calls"]
    Graph --> Plan
    Plan --> Data["Plan resources, data, telemetry and test inputs"]
    Data --> IR["Validate and freeze application model"]
    IR --> Preview["Plan report"]
    IR --> Emit["Render and check artifacts"]
    Emit --> Archive["Standalone application archive"]
    Archive --> Run["Independent benchmark framework"]
```

## Responsibilities and handoffs

| Stage | Responsibility | Output or rejection condition |
| --- | --- | --- |
| Specification manager | Parse safe YAML locally or JSON over HTTP. Resolve defaults and versioned references. | A normalized request or a field-level error |
| Topology generator | Construct one of six graph families, or project explicit calls onto services. | A graph with stable IDs and a constraint report |
| Business model library | Supply typed entities, operations, rules, workflow preconditions, and data recipes. | Resolved model versions and eligible operations |
| Service and API planner | Assign roles, partition data, bind calls to operations, and schedule fixed branches. | A complete plan or incompatible requirements |
| Supporting planners | Determine middleware bindings, seed data, resource budgets, telemetry, and coverage cases. | Concrete bindings and testable expectations |
| Validator | Reconstruct the graph from the assigned calls. Verify reachability, data flow, limits, and workflow outcomes. | A [validated model](09-application-model.md) or diagnostics |
| Renderers and output manager | Generate, check, package, and inventory the artifacts in a new directory. | A downloadable archive and file digests |

These stages are modules in a single Python application. The generator exits once the archive is complete. The experiment framework builds images, deploys the archive, initializes state, runs tests and workloads, and records observations. The evaluation software receives observations and separately protected reference labels.

## Planning policy

In explicit mode, user-defined operations determine the graph. In topology mode, the planner first reserves the requested graph structure, then assigns compatible business operations. Hybrid generation combines core business logic, parameterized supporting services, and declared synthetic work. Each generated operation retains its origin. No service may exist solely to increase the reported node count.

The planner may change an unpinned role or choice of binding during bounded search. It may never silently change a fixed edge, count, required rule, data owner, or request limit. Report infeasibility separately from an exhausted search budget.

## Decision to review before generating code

For the [regional checkout example](../../examples/regional-checkout.yaml), the plan should show 30 services, five roles, 61 business operations, four gateway routes, and 29 service edges. A successful checkout touches five services and makes four internal calls. A plan can establish these structural properties. Only a deployed test can establish whether the calls and writes took place.

The [generator API](../specification/application-specification.md#management-api) exposes the plan before rendering. Reviewers can compare the proposed, generated, and observed graphs using the [evaluation criteria](../research/evaluation-metrics.md).
