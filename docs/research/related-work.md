# Related work and design rationale

[Design overview](../design.md) · [Experimental design](experimental-design.md)

This note identifies the design choices informed by other projects. It is a focused reading guide. It makes no empirical claims about relative performance or novelty.

## Microservice applications and generators

| Source | Relevant idea | Decision in this proposal |
| --- | --- | --- |
| Anand, Garg, Kaufmann, and Mace, [Blueprint: A Toolchain for Highly-Reconfigurable Microservice Applications](https://os.mpi-sws.org/projects/blueprint.html), SOSP 2023 · [paper](https://blueprint-uservices.github.io/assets/pdf/anand2023blueprint.pdf) | Separate workflow logic from choices about placement, communication, and infrastructure. | Keep logical warehouse ownership and rules stable as the number of deployed services changes. |
| Lubas et al., [Generating Executable Microservice Applications for Performance Benchmarking](https://doi.org/10.1145/3676151.3719361), ICPE 2025 · [Creo repository](https://github.com/DescartesResearch/Creo) | Generate executable applications with configurable topology and resource behavior using reusable handlers. | Assign typed operations to graph nodes, then render editable application code and verification artifacts. |
| [µBench](https://github.com/mSvcBench/muBench) | Configure service graphs and synthetic resource behavior for Kubernetes benchmarks. | Keep resource work explicit and separate from service resource requests and limits. |
| [JHipster Domain Language](https://www.jhipster.tech/jdl/applications/) | Describe applications and assign entities declaratively. | Maintain a versioned domain library with entity ownership and parameterized operations. |
| [Sock Shop front-end](https://github.com/microservices-demo/front-end) | A commerce application can combine web-facing behavior and service calls at the entry point. | Use a dedicated proxy for routing and place checkout decisions in generated business services. |

The proposed design combines fixed service targets, parameterized business partitions, and an independent check of observed calls and middleware effects. The [regional example](../architecture/04-service-api-planner.md) and [300-service construction](../architecture/03-topology-generator.md) are design examples for this project. They are not published results from the cited systems.

## Specifications and algorithms

- [JSON Schema modular definitions](https://json-schema.org/understanding-json-schema/structuring) motivate reusable field definitions. The proposed semantic types add domain-specific compatibility rules.
- [OpenAPI Arazzo](https://spec.openapis.org/arazzo/v1.0.html) describes workflow inputs, steps, output references, and success criteria. The internal workflow format borrows these concepts. Arazzo conformance would require separate export and validation work.
- [Schemathesis stateful testing](https://schemathesis.readthedocs.io/en/latest/guides/stateful-testing/) illustrates how related API calls can share setup and identifiers. The proposed suite additionally verifies traces and stored state.
- NetworkX provides [DAG longest path](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.dag.dag_longest_path_length.html) and [bipartite matching](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.bipartite.matching.hopcroft_karp_matching.html) algorithms. [OR-Tools CP-SAT](https://developers.google.com/optimization/cp/cp_solver) is an optional candidate for coupled allocation constraints. Solver status must distinguish infeasibility from an unresolved search.

## Runtime and observability

- [Envoy static configuration](https://www.envoyproxy.io/docs/envoy/latest/start/quick-start/configuration-static.html) describes listeners and upstream clusters. [Envoy Gateway](https://gateway.envoyproxy.io/) is a separate management option. The initial design emits standalone proxy configuration.
- [FastAPI container deployment](https://fastapi.tiangolo.com/deployment/docker/) and [Kubernetes resource management](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/) inform the one-worker baseline and resource accounting. Actual memory requirements need calibration.
- The [OpenTelemetry trace data model](https://opentelemetry.io/docs/specs/otel/trace/data-model/) informs call reconstruction and sampling checks. The framework should distinguish an intended sampling decision from successful delivery of complete traces.
- Grafana k6 documents [constant arrival rate](https://grafana.com/docs/k6/latest/using-k6/scenarios/executors/constant-arrival-rate/) and [dropped iterations](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/dropped-iterations/). The workload report retains both offered and achieved rates.

## Experimental methods

The [SPEC Research Group guidance on reproducible cloud performance evaluation](https://research.spec.org/fileadmin/user_upload/documents/rg_cloud/endorsed_publications/SPEC_RG_2019_Methodological_Principles_for_Reproducible_Performance_Evaluation_in_Cloud_Computing.pdf) motivates documenting environment, replication, workload, and uncertainty. The [NIST handbook on randomized block designs](https://www.itl.nist.gov/div898/handbook/pri/section3/pri332.htm) motivates grouping comparable runs and randomizing their order within blocks.
