# Microservice Generator

Microservice Generator is a proposed tool for studying anomaly detection and root cause analysis (RCA) in microservice applications. Researchers will be able to specify a business workflow, vary the number of services and their dependencies, and generate an application they can build, deploy to Kubernetes, and test through an API.

**Project status** — This repository contains the [system design](docs/design.md), example specifications, and acceptance criteria. The generator, application services, and deployment workflow have yet to be implemented. The first release will use Python services built with FastAPI and a standalone [Envoy Proxy](docs/design.md#gateway-and-api-contracts) as the API gateway. A web frontend and browser tests are planned for a later release.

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

## Examples for review

| Research task | Specification | What to examine |
| --- | --- | --- |
| Define a business workflow | [Checkout](examples/checkout.yaml) | Operations, call order, argument mappings, conditions, and data access. The gateway exposes only the declared routes. |
| Compare dependency topologies | [Chain](examples/chain.yaml) and [star](examples/star.yaml) | Only `topology.kind` differs. Both applications apply the same four order review rules. Reducing `serviceCount` from 5 to 3 redistributes those rules across fewer services. |
| Verify application behavior | [Acceptance tests](examples/checkout-test.yaml) | Four independently written cases specify responses, call counts in traces, cache behavior, and database state. |
| Design a controlled experiment | [Run plan](examples/checkout-run.yaml) | The control run and the fault injection run use the same application build and request sequence. |

## First implementation target

For the checkout example, `POST /v1/plan` should identify **3 application services, 3 gateway routes, 2 inter-service call edges, 1 database, and 1 cache**. The generator will use that plan to produce editable source code, Kubernetes manifests, and API integration tests. The application must continue to run independently after the generator exits.

The [system design](docs/design.md) describes the API contracts, generated files, experimental controls, and acceptance criteria.
