# 05 · Data generation and initialization

[Regional checkout](04-service-api-planner.md) · [Business model format](../specification/business-model-specification.md) · [Next · middleware](06-middleware-planner.md)

## One logical dataset, multiple physical layouts

The data planner generates records, initialization files, and request fixtures from the same entity definitions. An experiment that changes only service partitioning should reuse the same logical rows. Store a digest over canonical rows sorted by entity and primary key, plus a separate digest over the physical partition manifest.

For the [reference input](../../examples/regional-checkout.yaml), the generator produces the following initial state.

| Entity | Rows | Construction |
| --- | ---: | --- |
| Customer | 1,000 | Stable IDs and valid customer status |
| Product | 5,000 | Unique IDs and positive unit prices in integer cents |
| Region | 4 | R01 through R04 |
| DeliveryZone | 8 | Two consecutive zones per region |
| Warehouse | 16 | Two consecutive warehouses per zone |
| Inventory | 80,000 | One row for every product and warehouse pair |
| Order | 2,000 | References to existing customers and products, amounts derived from the same pricing rules |

The small [explicit checkout](../../examples/checkout.yaml) supplies literal seed rows and uses SKU keys. Keep those fixtures unchanged. Do not apply the regional identifier formats to unrelated examples.

## Deterministic generation

1. Validate types, uniqueness constraints, and required reference cardinalities. Sort entities by reference dependencies. Reject cycles unless the model explicitly supports a two-phase load.
2. Derive independent random streams for entity values and request sampling from the dataset seed, recipe version, and stable entity IDs. Keep topology choices on a separate stream.
3. Generate parent records first. Select foreign identifiers from the actual parent keys. Enforce composite uniqueness and business constraints before writing files.
4. Reserve test fixtures. For the regional example, set product `P000012` to 2,500 cents and ensure at least two units in each warehouse. Reserve order IDs `O00000001` through `O00000016` for acceptance. Use a separate product or a known excessive quantity for rejection cases.
5. Route logical rows to the assigned owners. Preserve the same stock for a given product and warehouse across the 14-, 22-, and 30-service variants. Verify that every row has one owner.
6. Emit a manifest with schema and recipe versions, seed, row counts, checksums, partition mapping, and reserved keys. Regenerate the fixture set when the schema or referenced rules change.

## Files and lifecycle

| Generated artifact | Use |
| --- | --- |
| `database/schema/` | Table definitions, constraints, and ownership grants |
| `database/seed/` | Per-entity or per-partition CSV files |
| `database/initialization/` | Ordered load steps and validation queries |
| `database/dataset-manifest.json` | Logical and physical dataset identities |
| `datasets/coverage-requests.jsonl` | Deterministic branch and edge witnesses |
| `datasets/valid-requests.jsonl` and `invalid-requests.jsonl` | Positive and negative API cases |
| `datasets/workload-requests.jsonl` | Scheduled business traffic with fresh order IDs |

The benchmark framework runs an initialization Job in the assigned namespace. A repeat for the same dataset should verify completion without duplicating rows. Abort on conflicting data or an interrupted load until the isolated environment is restored. Never reset a shared instance globally.

Before each measured run, restore the baseline, reset only the experiment's cache keys, and verify reference integrity, row counts, prices, and stock. Apply the chosen warm-up schedule afterward. Record its effects on order IDs, rows, and cache state. Invalid requests belong in separate cases unless the workload explicitly includes them.
