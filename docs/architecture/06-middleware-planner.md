# 06 · Middleware planning

[Data generation](05-data-generation.md) · [Next · resources](07-resource-planner.md)

## Derive dependencies from behavior

Scan execution steps before assigning infrastructure. A database read needs an owned table and a database binding. A cached read needs both a cache and a backing table. A pure validator needs neither. Emit a separate service-to-middleware graph with the instance, logical partition, operation, and condition on each edge.

| Mode | Allocation | Experimental consequence |
| --- | --- | --- |
| `shared` | One instance per component, with owner-specific schemas or key prefixes | Low instance count. A shared outage can affect otherwise unrelated services. |
| `grouped` | One instance per declared group of owners | Failures can be confined to a region or group. |
| `dedicated` | One instance per bound service | More isolation and higher resource cost |

PostgreSQL and Redis are the initial targets. Shared mode is the reference deployment. The other modes are planned configuration options subject to renderer support. RabbitMQ and other broker backends are deferred until message identity, delivery semantics, retries, and completion checks are specified.

## Binding rules

1. Resolve explicit bindings and mandatory role requirements first. Reject conflicts such as a required cache bound to a PostgreSQL instance.
2. If an experiment requests a coverage fraction, compute the requested count over distinct application services. Record the rounding rule and the resulting integer before placement. Use nearest integer with ties up for the proposed format.
3. Select remaining eligible operations in stable seeded order. A binding must produce an executable data operation and a test fixture. Reject a target below the mandatory count or above the eligible count.
4. Recompute coverage from planned operations. Report actual observed use separately. The same service may use multiple middleware kinds.

## Regional example

Checkout owns the order records, catalog owns products, and each warehouse service owns the inventory for its assigned warehouses. Customer and location reference data are provisioned as scoped fixtures for the relevant validators. The catalog can cache product lookups by application, partition, and product ID. On a miss it reads PostgreSQL and fills Redis with a positive TTL. Missing products return 404.

In the 30-service layout, checkout, catalog, and 16 warehouse services require PostgreSQL. With a single shared instance, these 18 service bindings correspond to one database failure domain. Region and zone services use their generated reference mappings. Catalog is the only required Redis client in this example.

Use separate credentials and grants for each owner. Enforce cross-service references in the dataset and API contracts. Do not rely on cross-owner SQL joins. Keep cache cleanup within the experiment prefix.

A PostgreSQL fault affecting 18 services must retain the database as its initiating component. A service-only evaluation must define how it handles such cases before running the experiment. See [ground truth](08-telemetry.md#ground-truth).
