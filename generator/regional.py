"""A partitioned checkout workflow with stable logical data across deployments."""

from random import Random

from .spec import Route, require


def regional(m):
    t, b, ds = m.s.topology, m.s.business, m.s.dataset
    require(
        t.kind == "tree"
        and t.execution == "sequential"
        and all(
            x is None for x in (t.nodes, t.edges, t.layerWidths, t.layerCount, t.checks)
        ),
        "topology",
        "Regional checkout requires a sequential tree",
    )
    require(
        (t.maxServicesPerRequest or 5) >= 5
        and (t.maxCallsPerRequest is None or t.maxCallsPerRequest >= 4),
        "topology",
        "Checkout requires five services and four internal calls",
    )
    r = b.regions
    z = r * b.zonesPerRegion
    w = z * b.warehousesPerZone
    p = b.partitions
    require(
        r == p.region
        and 0 < p.zone <= z <= 99
        and 0 < p.warehouse <= w <= 500
        and z % p.zone == 0
        and w % p.warehouse == 0
        and p.zone % r == 0
        and p.warehouse % p.zone == 0,
        "business.partitions",
        "Use balanced, nested partitions with one service per region",
    )
    require(
        t.serviceCount == 2 + r + p.zone + p.warehouse,
        "topology.serviceCount",
        "Expected two fixed services plus all partitions",
    )
    counts = ds.entities
    require(w * counts.Product <= 500000, "dataset", "Limit inventory to 500,000 rows")
    if not m.routes:
        for method, path, target in [
            ("POST", "/api/orders", "checkout.createOrder"),
            ("POST", "/api/orders/quote", "checkout.quoteOrder"),
            ("GET", "/api/orders/{id}", "checkout.getOrder"),
            ("GET", "/api/products/{id}", "catalog.getProduct"),
        ]:
            m.routes.append(
                Route(
                    method=method,
                    path=path,
                    target=target,
                    successStatus=201 if target == "checkout.createOrder" else 200,
                )
            )
    items = {
        f"P{i:06d}": (2500 if i == 12 else 100 + i % 10000)
        for i in range(1, counts.Product + 1)
    }
    product = {"productId": "string", "unitCents": "int"}
    m.table(
        "products",
        "catalog",
        product,
        ["productId"],
        [{"productId": k, "unitCents": v} for k, v in items.items()],
    )
    for op, field in [("getPrice", "productId"), ("getProduct", "id")]:
        key = "catalog." + op
        m.add(
            key,
            {field: "string"},
            product,
            [f"return await lookup('products', {{'productId': data[{field!r}]}}, 60)"],
        )
        m.effect(key, "postgres", "select", "products")
        for action in ("hit", "miss", "set"):
            m.effect(key, "redis", action, "products")
    m.table(
        "customers",
        "checkout",
        {"customerId": "string"},
        ["customerId"],
        [{"customerId": f"C{i:06d}"} for i in range(1, counts.Customer + 1)],
    )

    inp = {
        "customerId": "string",
        "productId": "string",
        "quantity": "int",
        "regionId": "string",
        "zoneId": "string",
        "warehouseId": "string",
    }
    order = {
        "orderId": "string",
        **inp,
        "unitCents": "int",
        "feeCents": "int",
        "totalCents": "int",
    }
    branches = {}
    zones = {}
    stocks = {}
    locations = {}
    rng = Random(ds.seed)
    example = next((k for k in items if k == "P000012"), "P000001")
    for i in range(w):
        rn, zn, wn = i * r // w + 1, i * p.zone // w + 1, i * p.warehouse // w + 1
        region, zone, warehouse = (
            f"region-{rn:02d}",
            f"zone-{zn:02d}",
            f"warehouse-{wn:02d}",
        )
        rid, zid, wid = f"R{rn:02d}", f"Z{i * z // w + 1:02d}", f"W{i + 1:04d}"
        branches[rid] = region
        zones.setdefault(region, {})[zid] = zone
        stocks.setdefault(zone, {})[wid] = warehouse
        locations[wid] = (rid, zid)
        table = f"stock{wn:03d}"
        if table not in m.tables:
            m.table(
                table,
                warehouse,
                {"productId": "string", "warehouseId": "string", "quantity": "int"},
                ["productId", "warehouseId"],
                [],
            )
        m.rows[table].extend(
            {
                "productId": pid,
                "warehouseId": wid,
                "quantity": 10 if pid == example else rng.randint(0, 200),
            }
            for pid in items
        )
    order_rows = []
    for i in range(counts.Order):
        wid = f"W{i % w + 1:04d}"
        rid, zid = locations[wid]
        price = items[example]
        fee = int(rid[1:]) * 100
        order_rows.append(
            {
                "orderId": f"O{i + 100001:08d}",
                "customerId": f"C{i % counts.Customer + 1:06d}",
                "productId": example,
                "quantity": 1,
                "regionId": rid,
                "zoneId": zid,
                "warehouseId": wid,
                "unitCents": price,
                "feeCents": fee,
                "totalCents": price + fee,
            }
        )
    m.table("orders", "checkout", order, ["orderId"], order_rows)
    m.add(
        "checkout.getOrder",
        {"id": "string"},
        order,
        ["return await lookup('orders', {'orderId': data['id']})"],
    )
    m.effect("checkout.getOrder", "postgres", "select", "orders")

    def dispatch(key, field, mapping, op):
        choices = {k: v + "." + op for k, v in mapping.items()}
        for target in sorted(set(choices.values())):
            m.call(key, target, field)
        return [
            f"target = {choices!r}.get(data[{field!r}])",
            "if not target: raise Failure(422, 'INVALID_LOCATION')",
        ]

    for create in [True, False]:
        root, reg, zone_op, wh_op = (
            ("createOrder", "checkDelivery", "resolveWarehouse", "checkStock")
            if create
            else ("quoteOrder", "calculateFee", "estimateDelivery", "getStock")
        )
        key = "checkout." + root
        lines = [
            f"if {locations!r}.get(data['warehouseId']) != (data['regionId'], data['zoneId']): raise Failure(422, 'INVALID_LOCATION')",
            "await lookup('customers', {'customerId': data['customerId']})",
            "price = await call('catalog.getPrice', {'productId': data['productId']})",
        ]
        m.effect(key, "postgres", "select", "customers")
        m.call(key, "catalog.getPrice")
        lines += dispatch(key, "regionId", branches, reg)
        lines += [
            "info = await call(target, {k:v for k,v in data.items() if k != 'orderId'})",
            "unit = price['unitCents']",
            "fee = info['feeCents']",
            "result = dict(data, unitCents=unit, feeCents=fee, totalCents=unit*data['quantity']+fee)",
        ]
        if create:
            lines += [
                "if not info['available']: raise Failure(409, 'OUT_OF_STOCK')",
                "return await insert('orders', result)",
            ]
            m.effect(key, "postgres", "insert", "orders")
        else:
            lines += [
                "return dict(result, available=info['available'], days=info['days'])"
            ]
        m.add(
            key,
            dict(inp, orderId="string") if create else inp,
            order
            if create
            else {
                k: v
                for k, v in dict(order, available="bool", days="int").items()
                if k != "orderId"
            },
            lines,
            constraints={
                "quantity": {"min": 1, "max": 1000000},
                **({"orderId": {"minLength": 1}} if create else {}),
            },
        )
        for n, mapping in zones.items():
            k = n + "." + reg
            lines = dispatch(k, "zoneId", mapping, zone_op) + [
                "result = await call(target, data)",
                f"return dict(result, feeCents={int(n[-2:]) * 100})",
            ]
            m.add(
                k,
                inp,
                {"available": "bool", "days": "int", "feeCents": "int"},
                lines,
                role="region",
            )
        for n, mapping in stocks.items():
            k = n + "." + zone_op
            lines = dispatch(k, "warehouseId", mapping, wh_op) + [
                "stock = await call(target, {k:data[k] for k in ('warehouseId','productId','quantity')})",
                "return {'available': stock['available'], 'days': 1 + int(data['zoneId'][1:]) % 3}",
            ]
            m.add(k, inp, {"available": "bool", "days": "int"}, lines, role="zone")
        for i in range(1, p.warehouse + 1):
            n = f"warehouse-{i:02d}"
            k = n + "." + wh_op
            table = f"stock{i:03d}"
            m.add(
                k,
                {"productId": "string", "warehouseId": "string", "quantity": "int"},
                {"available": "bool", "currentStock": "int"},
                [
                    f"row = await lookup({table!r}, {{'warehouseId': data['warehouseId'], 'productId': data['productId']}})",
                    "return dict(available=row['quantity'] >= data['quantity'], currentStock=row['quantity'])",
                ],
                role="warehouse",
            )
            m.effect(k, "postgres", "select", table)
        for i, (wid, (rid, zid)) in enumerate(locations.items(), 1):
            body = {
                "productId": example,
                "quantity": 2,
                "customerId": "C000001",
                "warehouseId": wid,
                "zoneId": zid,
                "regionId": rid,
            }
            if create:
                body.update(orderId=f"O{i:08d}")
            fee = int(rid[1:]) * 100
            result = dict(
                body,
                unitCents=items[example],
                feeCents=fee,
                totalCents=2 * items[example] + fee,
            )
            if not create:
                result.update(available=True, days=1 + int(zid[1:]) % 3)
            route = m.public(key)
            m.case(
                "POST", route.path, body, route.successStatus, result=result, calls=4
            )
    route = m.public("checkout.getOrder", "GET")
    m.case(
        "GET",
        route.path.replace("{id}", "O00000001"),
        None,
        route.successStatus,
        result=m.cases[0]["result"],
        calls=0,
    )
    route = m.public("catalog.getProduct", "GET")
    m.case(
        "GET",
        route.path.replace("{id}", example),
        None,
        route.successStatus,
        result={"productId": example, "unitCents": items[example]},
        calls=0,
    )
    m.case(
        "POST",
        m.public("checkout.createOrder").path,
        dict(m.cases[0]["body"], quantity=11, orderId="O00000999"),
        409,
        result={"code": "OUT_OF_STOCK"},
        calls=4,
    )
