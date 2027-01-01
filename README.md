# Microservice Generator

Generate an editable FastAPI application from a YAML or JSON specification. Each bundle includes standalone services, Envoy Proxy routes, OpenAPI contracts, Docker Compose and Kubernetes resources, integration tests, and a workload script. The generator runs offline after installation and uses no LLM. Version 0.1.0 focuses on HTTP APIs.

## Run the checkout benchmark

Use Python 3.11 or newer. For a new environment, run these commands from the repository root.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
python -m generator validate examples/checkout.yaml
python -m generator generate examples/checkout.yaml -o generated/my-checkout
```

With uv, use `uv venv --python 3.12`, activate the environment and run `uv pip install -e '.[test]'`. The environment also provides the `msgen` command. To protect edits, generation requires a new output path.

The example creates three application services, three public routes, two service dependencies, PostgreSQL and Redis. To run it locally, start Docker with Compose v2.20.2 or newer and keep the Python environment active.

```sh
cd generated/my-checkout
python prepare.py
docker compose build
docker compose up -d --wait --wait-timeout 120
BENCH_COMPOSE=1 python -m pytest tests -qs
```

Run the acceptance suite once on a fresh dataset. It creates order `A01`, retrieves it, reads the product and attempts an out-of-stock order. It checks HTTP responses, database state, cache behavior and traces. Inspect the successful order and its trace ID with `curl -i http://127.0.0.1:8080/api/orders/A01`. Open [Jaeger](http://127.0.0.1:16686) to inspect traces. From the same directory, run `python workloads/replay.py --run-id trial1 --rate 5 --count 30` to send more requests.

Use `docker compose down -v` to discard this experiment's containers and data. See the generated README for alternate ports, credentials and Kubernetes instructions.

## Explore other applications

Run these commands from the repository root. Planning and generation require no Docker daemon or Kubernetes access.

```sh
python -m generator plan examples/regional-checkout.yaml
python -m generator validate examples/layered-300.yaml
python -m generator generate examples/layered-300.yaml -o generated/large.zip
python -m generator serve --port 9000
```

The local [generator API](http://127.0.0.1:9000/docs) accepts JSON. Use another terminal to request a plan or replace `plan` with `generate` and add `-o demo.zip` to download the application.

```sh
curl -fsS http://127.0.0.1:9000/v1/plan \
  -H 'Content-Type: application/json' \
  -d '{"apiVersion":"bench/v1alpha1","name":"demo","topology":{"kind":"tree","serviceCount":5}}'
```

| Example | What to change |
| --- | --- |
| [Explicit checkout](examples/checkout.yaml) | Edit operation inputs, typed calls, guards, tables and seed rows. |
| [Chain](examples/chain.yaml), [star](examples/star.yaml), [tree](examples/tree.yaml) and [custom DAG](examples/custom.yaml) | Compare service graphs and sequential or parallel review calls. |
| [Layered DAG](examples/layered.yaml) and [random DAG](examples/random-dag.yaml) | Select a precomputed request path with a partition ID. |
| [Regional checkout](examples/regional-checkout.yaml) | Distribute 16 warehouses across 14, 22 or 30 services with the same logical dataset. |
| [300-service DAG](examples/layered-300.yaml) | Plan 470 requests covering 600 edges. Each request visits five services. Reserve enough cluster capacity before deployment. |

## How a checkout request flows through the system

The [checkout specification](examples/checkout.yaml) defines three application services. Solid arrows represent HTTP requests. Dashed arrows represent database and cache access.

```mermaid
flowchart LR
    Client["API tests or load generator"] --> GW["Envoy Proxy"]
    GW -->|"Create or retrieve an order"| O["orders"]
    GW -->|"Look up a product"| C["catalog"]
    O -->|"Look up price"| C
    O -->|"Check stock"| I["inventory"]
    C -.-> Cache[("Redis")]
    C -.->|"Read on a cache miss"| DB[("PostgreSQL")]
    O -.->|"Read and write orders"| DB
    I -.->|"Read stock levels"| DB
```

A client sends `POST /api/orders` to the gateway with the following request body.

```json
{"id":"A01","sku":"P01","quantity":2}
```

The `orders` service looks up the price and checks stock in parallel. The sample data lists 10 units of product `P01` at 2,500 cents each. The service should store one order and return HTTP 201. A second request with a new order ID and a quantity of 11 should return HTTP 409 and leave the database unchanged.

## Implementation and research

Read the [implementation guide](docs/implementation.md) for supported settings, test commands, limitations and the distinction between planned and observed coverage. The design chapters describe the broader research target, including the future benchmark framework.

| For readers interested in | Start here |
| --- | --- |
| System boundaries and component responsibilities | [Design and document index](docs/design.md#documentation-map) |
| How five business roles become 30 services and 61 operations | [Regional checkout walkthrough](docs/architecture/04-service-api-planner.md) and [input YAML](examples/regional-checkout.yaml) |
| How 470 planned requests cover 600 edges across 300 services | [Topology construction](docs/architecture/03-topology-generator.md#a-reproducible-300-service-construction) |
| Configuration and model formats | [Application specification](docs/specification/application-specification.md) and [business model specification](docs/specification/business-model-specification.md) |
| Research questions and supporting evidence | [Experimental design](docs/research/experimental-design.md), [metrics](docs/research/evaluation-metrics.md), and [related work](docs/research/related-work.md) |
