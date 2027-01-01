# Implementation guide for 0.1.0

[Quick start](../README.md#run-the-checkout-benchmark) · [Design](design.md) · [Examples](../examples)

The generator compiles an application specification into a directory or ZIP archive. It needs no cluster credentials or model provider. The application has its own dependencies, network calls, database initialization and API tests. Building the images requires access to the base images and Python packages.

## Choose an input

Use `apiVersion: bench/v1alpha1`, an application `name`, and exactly one of `services` and `topology`. The CLI accepts YAML or JSON and reads up to 1 MiB. The local HTTP API accepts JSON. Use trusted specifications and an isolated development environment. The local server has no authentication.

| Mode | Supported behavior | Example |
| --- | --- | --- |
| Explicit services | Define typed operations, steps, call arguments, error conditions, public routes, storage ownership and seed rows. | [checkout](../examples/checkout.yaml) |
| `order-review` | Distribute numeric and categorical rules among workers. The four default rules support up to five services. Supply at least one rule per worker for larger graphs. Calls can run sequentially or concurrently. | [chain](../examples/chain.yaml) |
| `partition-review` | Combine a review entry point with generated quantity checks. A partition ID selects a path through a fixed graph. The planner creates inputs for all edges. | [layered-300](../examples/layered-300.yaml) |
| `regional-checkout` | Generate a tree of checkout, catalog, region, zone and warehouse roles. Partition the logical dataset across services. | [regional-checkout](../examples/regional-checkout.yaml) |

The two review presets support chain, star, tree, layered DAG, random DAG and custom DAG graphs with a single entry. The planner checks reachability, cycles, graph bounds and request limits. It caps applications at 500 services and 3,000 service edges. These limits constrain generation. They do not predict deployment capacity. Random DAG search stops after 24 attempts. For precise layer sizes use `layerWidths`.

The explicit workflow language supports strings, integers, booleans, references such as `input.sku`, the integer comparison `gte`, and the steps `call`, `parallel`, `require`, `selectOne`, `cachedSelect` and `insert`. Public GET routes bind inputs from path parameters. POST routes accept JSON objects. The checkout workflows check inventory and write orders. They do not reserve or decrement stock.

### Change service count while keeping logical data fixed

Start with the regional example. Change the two counts in `topology` and the three values in `business.partitions` together. Keep the dataset seed, logical locations and entity counts fixed.

| Services | Edges | Region / zone / warehouse partitions | Operations |
| ---: | ---: | ---: | ---: |
| 14 | 13 | 4 / 4 / 4 | 29 |
| 22 | 21 | 4 / 8 / 8 | 45 |
| 30 | 29 | 4 / 8 / 16 | 61 |

Each configuration seeds 1,000 customers, 5,000 products, 2,000 orders and 80,000 inventory rows. The 35 test requests cover creation and quotation for 16 logical warehouses, two reads and an out-of-stock rejection. A successful creation makes four internal calls.

## Generator interface

| CLI action | HTTP endpoint | Result |
| --- | --- | --- |
| `validate FILE` | `POST /v1/validate` | Counts, graph bounds and application resource requests |
| `plan FILE` | `POST /v1/plan` | Services, routes, operation signatures, calls, storage effects and seed counts |
| `generate FILE -o PATH` | `POST /v1/generate` | A new directory or a ZIP for a path ending in .zip. HTTP always returns a ZIP. |
| `serve --port 9000` | `GET /docs` | Start the local server and view the interactive API at 127.0.0.1 |

Inspect `GET /v1/schema`, `/v1/topologies`, `/v1/domains`, `/v1/service-types` and `/v1/operations` for available inputs. Invalid specifications produce an HTTP 422 response with a code, path and message. The CLI exits with status 2. Both interfaces use the same planner.

## Inspect a generated bundle

| File or directory | Purpose |
| --- | --- |
| `services/<name>/main.py` and `runtime.py` | Editable handlers, typed API models, outgoing HTTP calls, timeouts and telemetry |
| `contracts/` and `gateway/envoy.yaml` | OpenAPI 3.1 public and per-service internal contracts, plus Envoy routes for public endpoints |
| `spec/` | Input, resolved options, application model, service, endpoint and middleware graphs, coverage cases and file digests |
| `database/init.sql` and `prepare.py` | PostgreSQL schemas, roles and seeded records when applicable. Credentials are created locally at deployment. |
| `compose.yaml` and `deploy/` | Docker Compose project, Kubernetes manifests and image inventory |
| `tests/test_api.py` | Gateway, response, trace and coverage checks. The checkout example also checks PostgreSQL and Redis directly under Compose. |
| `workloads/` | JSONL requests and an open-loop client reporting response counts, dropped arrivals and transport failures |

Preserve the generated archive, its generation report, interpreter and dependency versions for a repeatable experiment. The seed controls randomized planning and data. Local passwords and trace IDs vary. For comparable repeated workloads supply the same run ID and a fresh dataset. Capture image digests separately since the bundle references image tags.

The graph in `spec/service-graph.json` records possible dependencies. One request can traverse only part of this graph or invoke a shared service more than once. The integration suite reads traces from Jaeger, checks call counts and parent-child relationships, and compares the union of observed edges and operations with the plan. Partitioned cases also check the expected edges per request. Keep the traces available until the suite finishes. A generated plan alone cannot demonstrate runtime coverage.

## Verify changes

Install the test dependencies from the [quick start](../README.md#run-the-checkout-benchmark) and run the following commands from the repository root.

```sh
python -m pytest -q
ruff check generator tests
ruff format --check generator tests
```

The offline suite validates CLI and HTTP behavior, malformed inputs, fixtures, archive generation, representative OpenAPI contracts and Kubernetes 1.32 schemas. It checks all 470 paths of the 300-service example using generated Python handlers and an in-process transport. The generated README describes how to run the separate integration suite against real containers.

## Scope and deployment limits

- The current business presets are implemented in Python. Loading external business model packages, other backend languages, message brokers, browser clients and browser tests remain future work.
- A deployment can use one shared PostgreSQL server and one Redis instance. The reference checkout uses independent acceptance fixtures. For other explicit workflows the generator infers sample values from types, constraints and seed rows. Review the coverage plan and extend it when custom conditions need more inputs.
- Services export Prometheus metrics at `/metrics`, write structured events to stdout and send OpenTelemetry traces to Jaeger. The supplied deployment uses disposable storage. Persistent metrics, log collection, fault injection, run scheduling and RCA evaluation belong to the broader [experiment design](research/experimental-design.md). The example run plan is a design fixture.
- Compose starts one instance per service. Kubernetes uses the configured replica count. Application requests start at 50 millicores and 128 MiB per stateless Pod, or 100 millicores and 192 MiB per PostgreSQL client Pod. The 300-service example requests 15 CPU cores and 37.5 GiB for application Pods alone. Measure real usage under load and budget separately for the gateway, middleware, telemetry, cluster overhead and connection limits.
- The Kubernetes instructions assume an isolated namespace, available images and support for NetworkPolicy. Validate on the target cluster before using measurements in a study. The generator never applies manifests or publishes images.
