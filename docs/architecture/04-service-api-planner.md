# 04 · Service and API planning

[Architecture](01-generator-architecture.md) · [Reference input](../../examples/regional-checkout.yaml) · [Next · data generation](05-data-generation.md)

## Planning algorithm

The planner accepts a target service graph and a library of typed workflows. It returns a fixed operation schedule for each business endpoint. Every HTTP target is known before deployment. A request can select a declared branch using validated business fields.

1. **Classify nodes.** Record roots, leaves, depth, degree, descendants, and shared children. Mark pinned data owners and gateway operations.
2. **Filter roles.** Remove candidates that cannot provide the required inputs, outputs, partitions, middleware, or downstream capabilities. A stock lookup cannot replace a price calculation simply because both return integers.
3. **Assign roles.** Process the most constrained nodes first. Rank eligible choices by workflow fit, graph position, data locality, and role diversity. Break ties by stable ID or a recorded seeded ordering. Apply forward checks and backtrack on conflicts. For simple assignments use bipartite matching. Coupled quotas may require an optional constraint solver.
4. **Place operations.** Keep dependent steps together when necessary. Independent checks may move between services. Preserve required ordering, such as obtaining a price before calculating the total. Record any synthetic work explicitly.
5. **Bind endpoints.** Resolve each cross-service call to a qualified target and a typed argument mapping. Derive the service graph from those calls and require equality with the target graph. Internal calls use Kubernetes Service names.
6. **Validate execution.** Check each branch for reachable targets, legal data, required effects, call limits, and observable outcomes. Return conflicting fields and candidate exclusions if planning fails.

A branch condition decides *whether* a call occurs. Sequential or parallel scheduling decides *when* it occurs. For parallel groups, siblings can read only values available before the group. An error must prevent dependent writes.

## Worked example · regional checkout

The [30-service specification](../../examples/regional-checkout.yaml) describes four regions, eight delivery zones, and sixteen warehouses. In this variant each region, zone, and warehouse owns a separate service. The graph is a tree with a catalog leaf directly under checkout.

```mermaid
flowchart TD
    G["Envoy Proxy"] --> C["checkout"]
    G --> P["catalog"]
    C --> P
    C --> R["region-03"]
    C --> RO["3 other regions"]
    R --> Z5["zone-05"]
    R --> Z6["zone-06"]
    Z6 --> W11["warehouse-11"]
    Z6 --> W12["warehouse-12"]
```

The diagram expands the branch selected by warehouse 11. Other regions follow the same pattern. Gateway arrows are excluded from the 29 service edges.

| Role | Instances | Business operations per instance | Total |
| --- | ---: | --- | ---: |
| Checkout | 1 | `createOrder`, `quoteOrder`, `getOrder` | 3 |
| Catalog | 1 | `getProduct`, `getPrice` | 2 |
| Region | 4 | `checkDelivery`, `calculateFee` | 8 |
| Zone | 8 | `resolveWarehouse`, `estimateDelivery` | 16 |
| Warehouse | 16 | `checkStock`, `getStock` | 32 |
| **Total** | **30** | **11 role-specific definitions** | **61** |

Count qualified business operations once even if multiple HTTP adapters expose them. Management handlers and health probes are excluded.

### Fixed bindings and inputs

A valid order for warehouse 11 follows this path.

```json
{
  "orderId": "O00000001",
  "customerId": "C000001",
  "productId": "P000012",
  "quantity": 2,
  "regionId": "R03",
  "zoneId": "Z06",
  "warehouseId": "W0011"
}
```

The input refers to a reserved acceptance fixture. Its order ID is excluded from seeded orders. With one-based warehouse number w, the zone is ceil(w / 2) and the region is ceil(w / 4). Reject inconsistent combinations before any write. Generated handlers use fixed lookup tables to map those IDs to owning services. Requests cannot supply URLs.

| Entry | Expected calls and outcome |
| --- | --- |
| `POST /api/orders` | `checkout.createOrder` calls `catalog.getPrice` and `region-03.checkDelivery`. The region calls `zone-06.resolveWarehouse`, which calls `warehouse-11.checkStock`. On success, insert one order and return 201. On insufficient stock, return 409 without inserting. |
| `POST /api/orders/quote` | `checkout.quoteOrder` calls `catalog.getPrice` and `region-03.calculateFee`. The region calls `zone-06.estimateDelivery`, which calls `warehouse-11.getStock`. Return the quote and availability without writing an order. |
| `GET /api/orders/{id}` | `checkout.getOrder` returns a stored order or 404. |
| `GET /api/products/{id}` | `catalog.getProduct` returns a product or 404. |

The regional example uses sequential calls. Each successful creation visits five services across two branches, makes four internal calls, and has a longest path of three edges. It checks stock without reserving it. Order creation and quoting use the same pricing rules and region fee schedule. Their decisions must agree for the same input and state.

## Changing service granularity

Keep the business IDs fixed. Group consecutive zones and warehouses under their parent. For 14 services, each region has one zone service and one warehouse service. For 22, each logical zone has one zone service and one warehouse service. For 30, each warehouse also has its own service.

| Variant | Checkout + catalog | Region / zone / warehouse services | Service edges | Operations | Calls for 16 successful creations |
| --- | ---: | --- | ---: | ---: | ---: |
| 14 | 2 | 4 / 4 / 4 | 13 | 29 | 64 |
| 22 | 2 | 4 / 8 / 8 | 21 | 45 | 64 |
| 30 | 2 | 4 / 8 / 16 | 29 | 61 | 64 |

For each variant, 16 order creations exercise every service edge. Add 16 quotes and the two retrievals to exercise every business operation. See the [test design](11-test-generation.md) for the separate checks of state, traces, and failure behavior.

These counts follow from the planned bindings. Increasing the number of partitions also changes the number of endpoints, traffic per service, storage locality, and the scope of a service fault. The [experimental design](../research/experimental-design.md) describes how to report those effects.
