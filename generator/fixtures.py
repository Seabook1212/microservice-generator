"""Independent case oracles for the reference checkout and simple explicit APIs."""

from functools import lru_cache
from importlib.resources import files
from urllib.parse import quote

from .spec import load, parse, require


@lru_cache
def checkout():
    root = files("generator")
    return parse(load(root.joinpath("checkout.yaml").read_bytes())), load(
        root.joinpath("checkout-test.yaml").read_bytes()
    )


def add_fixtures(m):
    reference, suite = checkout()
    if (
        m.s.services == reference.services
        and m.s.tables == reference.tables
        and m.routes == reference.gateway.routes
    ):
        for c in suite["cases"]:
            req, exp = c["request"], c["expect"]
            m.case(
                req["method"],
                req["path"],
                req.get("body"),
                exp["status"],
                result=exp["body"],
                calls=len(exp["calls"]),
                operations=exp["operations"],
                **{k: exp[k] for k in ("persisted", "absent") if k in exp},
            )
        return

    # Interpret the typed steps over an isolated copy of the seed rows.
    # This predicts HTTP results without evaluating generated application code.
    tables = {
        name: {row[t.primaryKey]: row for row in t.seedRows}
        for name, t in m.s.tables.items()
    }
    count = 0

    class Reject(Exception):
        pass

    def run(key, data):
        nonlocal count
        count += 1
        owner, name = key.split(".")
        operation = m.s.services[owner].operations[name]
        values = {"input": data}

        def field(expr):
            if isinstance(expr, dict):
                a, b = expr["gte"]
                return field(a) >= field(b)
            alias, k = expr.split(".")
            return values[alias][k]

        def project(fields):
            return {k: field(v) for k, v in fields.items()}

        for k, bounds in operation.constraints.items():
            v = data[k]
            if (
                isinstance(v, str)
                and len(v) < bounds.get("minLength", 0)
                or isinstance(v, int)
                and not bounds.get("min", v) <= v <= bounds.get("max", v)
            ):
                raise Reject(422, None)
        for step in operation.steps:
            if "parallel" in step or "call" in step:
                errors = []
                for sub in step.get("parallel", [step]):
                    try:
                        values[sub["as"]] = run(sub["call"], project(sub["args"]))
                    except Reject as exc:
                        errors.append(exc)
                if errors:
                    raise errors[0]
            elif "require" in step:
                if not field(step["require"]):
                    raise Reject(step.get("status", 409), step["error"])
            else:
                action = next(
                    k for k in ("selectOne", "cachedSelect", "insert") if k in step
                )
                table = step[action].split(".")[1]
                if action == "insert":
                    record = project(step["values"])
                    pk = record[m.s.tables[table].primaryKey]
                    if pk in tables[table]:
                        raise Reject(409, "DUPLICATE_KEY")
                    tables[table][pk] = record
                else:
                    record = tables[table].get(field(step["key"]))
                    if record is None:
                        raise Reject(404, "NOT_FOUND")
                values[step["as"]] = record
        return project(operation.result)

    for r in m.routes:
        if r.target not in m.ops:
            continue
        op = m.ops[r.target]
        inp = {}
        for k, kind in op["input"].items():
            limits = op["constraints"].get(k, {})
            value = {"string": "A01", "int": 1, "bool": True}[kind]
            for table in m.s.tables.values():
                if table.primaryKey == k and table.seedRows and table.fields[k] == kind:
                    value = table.seedRows[0][k]
                    break
            if kind == "int":
                value = min(
                    limits.get("max", max(value, limits.get("min", value))),
                    max(value, limits.get("min", value)),
                )
            if kind == "string":
                minimum = limits.get("minLength", 0)
                require(
                    minimum <= 4096,
                    r.target,
                    "String constraint exceeds fixture size budget",
                )
                value = value.ljust(minimum, "x")
            inp[k] = value
        count = 0
        status = r.successStatus
        try:
            result = run(r.target, inp)
        except Reject as exc:
            status, error = exc.args
            if error is None:
                continue
            result = {"code": error}
        path = r.path
        for k, v in inp.items():
            path = path.replace("{" + k + "}", quote(str(v), safe=""))
        m.case(
            r.method,
            path,
            inp if r.method == "POST" else None,
            status,
            result=result,
            calls=count - 1,
        )
