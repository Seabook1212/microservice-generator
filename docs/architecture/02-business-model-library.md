# 02 · Business model library

[Architecture](01-generator-architecture.md) · [Model format](../specification/business-model-specification.md) · [Next · topology](03-topology-generator.md)

## What authors maintain

A small set of versioned definitions describes the domain. The planner expands them into individual services, client methods, HTTP handlers, and data partitions. For example, a single stock-check operation can serve 16 warehouses with different ownership boundaries. Each generated service records which definition it uses and which warehouse IDs it owns.

| Library | Responsibility | E-commerce example |
| --- | --- | --- |
| Domain registry | Select compatible model versions and workflow presets | E-commerce with checkout and order review |
| Semantic types and entities | Define meaning, fields, keys, references, and units | ProductId, MoneyCents, Inventory |
| Service types | Constrain roles, required operations, storage, and allowed partitions | Warehouse inventory by warehouse ID |
| Operation patterns | Describe reusable reads, writes, checks, transformations, and aggregations | A keyed lookup followed by a comparison |
| Rules | Supply conditions, parameters, and rejection outcomes | Ordered quantity must be positive |
| Workflows | Specify required outcomes, data dependencies, and allowed reorderings | Check availability before recording an order |
| Execution steps | Define a small, language-independent set of executable actions | Select a row, compare values, call a peer |
| Data recipes | Generate consistent records and requests | Positive stock, zero stock, and unknown product cases |

## Reuse without duplicating business definitions

A service type bundles operations that share a responsibility. A generated instance adds a unique name, owned records, allowed downstream targets, and deployment configuration. A replica runs the same instance against the same logical partition.

The reference application uses five roles. Checkout and catalog implement the business entry points. Region and zone services check delivery eligibility and route to a fixed child. Warehouse services read inventory. The 30-service variant instantiates 11 role-specific operation definitions as 61 qualified operations. An implementation can reuse the same function body while preserving a distinct operation ID for every owner.

| Service category | Permitted work | Evidence to retain |
| --- | --- | --- |
| Core business | Pricing, stock lookup, order creation and retrieval | Entity ownership, required inputs, outcomes |
| Supporting business | Zone validation, partition selection, aggregation, rule evaluation | Rule parameters, selected child, contribution to the result |
| Synthetic | Bounded computation, transformation, or storage work for a specified experiment | Operation kind, work parameters, measured cost, synthetic origin |

A hybrid application can use any mix permitted by its preset. The regional example needs no artificial CPU load. Synthetic tasks must have bounded parameters and verifiable effects. State the number of distinct roles, model definitions, logical services, and replicas separately in publications.

## Candidate vocabulary and first implementation

Start with Customer, Product, Region, DeliveryZone, Warehouse, Inventory, and Order. The smaller explicit checkout uses its own local tables. The regional preset adds delivery rules and data partitions. Future models may add Address, Category, OrderItem, Cart, CartItem, Payment, Shipment, Coupon, Promotion, Review, and Supplier.

The initial workflows are checkout, order retrieval, product lookup, quotation, and order review. Payment, inventory reservation, and refunds require an explicit state transition model and compensation policy before they can be introduced. The reference workflow reads stock without deducting it.

## Model lifecycle

1. Resolve domain references from a local manifest. Reject duplicate IDs, unresolved types, and unsupported step kinds.
2. Type-check the operation independently of a service assignment. Check that each result exists on every successful path.
3. Evaluate examples for acceptance, business rejection, and invalid input. Include cases where an identifier has the right storage type but the wrong meaning.
4. Publish a version and content digest with the fixtures. A changed rule or data recipe changes the model identity even if the field names stay the same.

The [business model specification](../specification/business-model-specification.md) shows how these records fit together. The [planner](04-service-api-planner.md) decides where each operation runs.
