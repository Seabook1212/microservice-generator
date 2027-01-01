"""Validate and lower the public DSL. All input strings are emitted as literals."""

import re

import networkx as nx

from .spec import require
from .topology import verify

TYPES = {"string": str, "bool": bool, "int": int}


def refs(expr, scope, path):
    if isinstance(expr, dict):
        require(
            list(expr) == ["gte"]
            and isinstance(expr["gte"], list)
            and len(expr["gte"]) == 2,
            path,
            "Expected gte with two inputs",
        )
        a, b = [refs(v, scope, path) for v in expr["gte"]]
        require(a[1] == b[1] == "int", path, "gte needs integers")
        return f"{a[0]} >= {b[0]}", "bool"
    require(
        isinstance(expr, str) and expr.count(".") == 1, path, "Expected alias.field"
    )
    alias, field = expr.split(".")
    require(field in scope.get(alias, {}), path, f"Undefined reference {expr}")
    return f"values[{alias!r}][{field!r}]", scope[alias][field]


def project(exprs, scope, path, expected=None):
    require(isinstance(exprs, dict), path, "Expected an argument mapping")
    values = {k: refs(v, scope, path) for k, v in exprs.items()}
    types = {k: t for k, (_, t) in values.items()}
    require(
        expected is None or expected == types,
        path,
        f"Expected {expected}, received {types}",
    )
    return "{" + ", ".join(f"{k!r}: {v}" for k, (v, _) in values.items()) + "}", types


def explicit(m):
    s = m.s
    for name, t in s.tables.items():
        path = f"tables.{name}"
        require(
            t.owner in s.services
            and t.component in s.components
            and s.components[t.component].kind == "postgres",
            path,
            "Invalid owner or database",
        )
        require(t.primaryKey in t.fields, path, "Missing primary key")
        seen = set()
        for row in t.seedRows:
            require(
                row.keys() == t.fields.keys()
                and all(type(row[k]) == TYPES[v] for k, v in t.fields.items()),
                path,
                "Invalid seed row",
            )
            require(row[t.primaryKey] not in seen, path, "Duplicate primary key")
            seen.add(row[t.primaryKey])
        m.table(name, t.owner, t.fields, [t.primaryKey], t.seedRows)

    ops = {
        f"{n}.{k}": o
        for n, svc in s.services.items()
        for k, o in svc.operations.items()
    }
    m.graph.add_nodes_from(s.services)
    for key, o in ops.items():
        for i, step in enumerate(o.steps):
            calls = step.get("parallel", [step] if "call" in step else [])
            path = f"services.{key}.steps[{i}]"
            require(
                isinstance(calls, list) and len(calls) <= 64,
                path,
                "Expected a list of calls",
            )
            for c in calls:
                require(
                    isinstance(c, dict)
                    and isinstance(c.get("call"), str)
                    and c["call"] in ops,
                    path,
                    "Unknown operation",
                )
                m.call(key, c["call"])
    verify(m.graph)
    cost = {}
    for service in reversed(list(nx.topological_sort(m.graph))):
        for name, op in s.services[service].operations.items():
            key = f"{service}.{name}"
            cost[key] = sum(
                1 + cost[c["target"]] for c in m.calls if c["source"] == key
            )
            require(cost[key] <= 5000, key, "Too many downstream calls")
            lower(m, key, op)
    require(
        set(s.tables) == {e["resource"] for e in m.effects if e["kind"] == "postgres"},
        "tables",
        "Unreferenced table",
    )
    from .fixtures import add_fixtures

    add_fixtures(m)


def lower(m, key, o):
    service, op = key.split(".")
    path = f"services.{service}.operations.{op}"
    scope = {"input": o.input}
    lines = ["values = {'input': data}"]
    for f, limits in o.constraints.items():
        require(
            f in o.input
            and all(
                (k == "minLength" and o.input[f] == "string" and v >= 0)
                or (k in ("min", "max") and o.input[f] == "int")
                for k, v in limits.items()
            ),
            path,
            "Invalid constraints",
        )
        require(
            not {"min", "max"} <= limits.keys() or limits["min"] <= limits["max"],
            path,
            "Conflicting bounds",
        )
    for i, step in enumerate(o.steps):
        p = f"{path}.steps[{i}]"

        def alias(obj, path=p):
            a = obj.get("as")
            require(
                isinstance(a, str)
                and re.fullmatch("[a-zA-Z][a-zA-Z0-9_]*", a)
                and a not in scope,
                path,
                "Missing or duplicate alias",
            )
            return a

        if "parallel" in step or "call" in step:
            calls = step.get("parallel", [step])
            require(
                calls and ("parallel" not in step or len(step) == 1),
                p,
                "Invalid call group",
            )
            pending = {}
            args = []
            for c in calls:
                require(
                    set(c) == {"as", "call", "args"}, p, "Expected call, args and as"
                )
                out = alias(c)
                require(out not in pending, p, "Duplicate parallel alias")
                target = c["call"]
                opdef = m.ops[target]
                params, _ = project(c["args"], scope, p, opdef["input"])
                args.append(f"call({target!r}, {params})")
                pending[out] = opdef["result"]
            if len(args) > 1:
                lines.append(
                    ", ".join(f"values[{a!r}]" for a in pending)
                    + " = await join("
                    + ", ".join(args)
                    + ")"
                )
            else:
                lines.append(f"values[{out!r}] = await {args[0]}")
            scope.update(pending)
        elif "require" in step:
            expr, kind = refs(step["require"], scope, p)
            status = step.get("status", 409)
            require(
                set(step) <= {"require", "error", "status"}
                and kind == "bool"
                and isinstance(step.get("error"), str)
                and type(status) == int
                and 400 <= status < 500,
                p,
                "Invalid guard",
            )
            lines.append(f"if not ({expr}): raise Failure({status}, {step['error']!r})")
        else:
            kinds = set(step) & {"selectOne", "cachedSelect", "insert"}
            require(len(kinds) == 1, p, "Unknown execution step")
            kind = kinds.pop()
            source = step[kind]
            require(
                isinstance(source, str) and source.count(".") == 1,
                p,
                "Expected component.table",
            )
            component, table = source.split(".")
            t = m.s.tables.get(table)
            require(
                t and t.component == component and t.owner == service,
                p,
                "Missing or unowned table",
            )
            out = alias(step)
            if kind == "insert":
                require(set(step) == {kind, "values", "as"}, p, "Invalid insert")
                values, _ = project(step["values"], scope, p, t.fields)
                lines.append(f"values[{out!r}] = await insert({table!r}, {values})")
            else:
                arg, typ = refs(step.get("key"), scope, p)
                require(typ == t.fields[t.primaryKey], p, "Invalid lookup key")
                ttl = 0
                if kind == "cachedSelect":
                    cache = step.get("cache")
                    ttl = step.get("ttlSeconds")
                    require(
                        isinstance(cache, str)
                        and cache in m.s.components
                        and m.s.components[cache].kind == "redis"
                        and type(ttl) == int
                        and 0 < ttl <= 86400,
                        p,
                        "Invalid cache or TTL",
                    )
                    for action in ("hit", "miss", "set"):
                        m.effect(key, "redis", action, table)
                require(
                    set(step)
                    == {kind, "key", "as"}
                    | ({"cache", "ttlSeconds"} if ttl else set()),
                    p,
                    "Invalid lookup",
                )
                lines.append(
                    f"values[{out!r}] = await lookup({table!r}, {{{t.primaryKey!r}: {arg}}}, {ttl})"
                )
            m.effect(key, "postgres", "insert" if kind == "insert" else "select", table)
            scope[out] = t.fields
    result, types = project(o.result, scope, path + ".result")
    lines.append("return " + result)
    m.add(key, o.input, types, lines, constraints=o.constraints)
