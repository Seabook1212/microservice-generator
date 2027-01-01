# Business model specification

[Application specification](application-specification.md) · [Library architecture](../architecture/02-business-model-library.md) · [Regional example](../architecture/04-service-api-planner.md)

## Authoring model

A proposed model bundle consists of local, versioned YAML records. The generator resolves them during planning. No LLM, domain database, or runtime expression interpreter is required. The examples below are fragments for design review, not an installed model bundle.

```text
business-models/
  common/
    semantic-types.yaml
    operation-patterns.yaml
    execution-steps.yaml
    resource-profiles.yaml
  ecommerce/
    domain.yaml
    entities/
    service-types/
    operations/
    rules/
    workflows/
    data-generators/
```

A domain manifest identifies the domain, version, supported presets, and exported definitions. Typed IDs are unique within their category. References between domains require an explicit import with a pinned version.

## Types and entities

```yaml
semanticTypes:
  ProductId: {type: string, pattern: "^P[0-9]{6}$"}
  WarehouseId: {type: string, pattern: "^W[0-9]{4}$"}
  CustomerId: {type: string, pattern: "^C[0-9]{6}$"}
  OrderId: {type: string, pattern: "^O[0-9]{8}$"}
  Quantity: {type: integer, minimum: 0}
  MoneyCents: {type: integer, minimum: 0}

entities:
  Inventory:
    fields:
      productId: {semanticType: ProductId, reference: Product.productId}
      warehouseId: {semanticType: WarehouseId, reference: Warehouse.warehouseId}
      quantity: {semanticType: Quantity}
    primaryKey: [productId, warehouseId]
```

The basic type determines serialization. The semantic type determines whether a value can flow to an argument. Reject `CustomerId` where `ProductId` is required, even though both are strings. Order quantity adds a minimum of one to the nonnegative inventory quantity type. Monetary expressions must preserve units.

The generator treats references as logical relationships and checks them against the seed dataset. It can emit a physical foreign key when both tables share a data owner and the storage model permits it.

## Roles and operations

```yaml
serviceType: warehouse
category: core
entity: Inventory
operations:
  required: [checkStock, getStock]
placement:
  preferredRoles: [leaf]
  maxFanOut: 0
partitionKeys: [warehouseId]
middleware:
  required: [postgres]
resourceProfile: database-intensive
```

A role can declare required and optional operations. A preference contributes to a score. A bound such as `maxFanOut` is a hard constraint. The planner assigns each logical warehouse ID exactly once, whether the service owns one warehouse or several.

```yaml
operation: checkStock
pattern: validate
input: {productId: ProductId, warehouseId: WarehouseId, quantity: Quantity}
constraints: {quantity: {min: 1}}
steps:
  - selectOne: Inventory
    key:
      productId: input.productId
      warehouseId: input.warehouseId
    as: stock
result:
  available: {gte: [stock.quantity, input.quantity]}
  currentStock: stock.quantity
```

The planner binds the logical entity to an owned physical table and maps the role's abstract operation to a qualified operation such as `warehouse-11.checkStock`. A successful call returns stock availability. The checkout workflow decides whether unavailability becomes a 409 response.

## Steps and control flow

| Construct | Meaning | Required validation |
| --- | --- | --- |
| `selectOne`, `insert` | Read or write an owned table | Keys, columns, types, and access privileges |
| `cachedSelect` | Lookup, conditional read, and cache fill | Declared Redis binding, key namespace, and positive TTL |
| `call`, `args`, `as` | Invoke a declared downstream operation and name its result | Target exists, arguments are compatible, alias is unique |
| `parallel` | Start independent child calls and join their results | No dependency between siblings |
| `require` | Reject when a Boolean condition fails | Defined status and error mapping |
| `result` | Construct the response using typed expressions | Values exist on every success path |

The high-level role planner may expand a partition selector into guarded calls with explicit targets. Preserve the selected key, finite target set, missing-key behavior, and branch order in the resolved model. Restrict expressions to validated field references, constants, and a small operator set such as `gte`, `between`, `oneOf`, and `and`. Use parameterized queries. Never evaluate arbitrary code embedded in YAML.

## Workflow and fixture contract

A workflow declares its inputs, typed operation references, prerequisites, branch conditions, required outputs, and expected state changes. The regional checkout model uses these rules.

- Verify the customer, product, and consistent region, zone, and warehouse membership. A malformed request fails before writing.
- Read the unit price and determine delivery eligibility. A successful creation requires sufficient stock. Unknown products fail with 404. Insufficient stock or duplicate orders return 409.
- For a reproducible example, the proposed fee fixture assigns 100 cents times the one-based region number. Compute the total as quantity times unit price plus delivery fee. For two units at 2,500 cents in R03 the expected total is 5,300 cents. Quoting never writes an order.
- Insert exactly one order on success. A retrieval must return the stored ID, selected product, quantity, warehouse, unit price, fee, and total. Stock remains unchanged.

Data recipes define entity counts, unique key ranges, valid references, and reserved fixtures. Cross-check computed results against independently written cases. The fee schedule is an illustrative proposal for the regional preset only. The [small checkout](../../examples/checkout.yaml) has no delivery fee.
