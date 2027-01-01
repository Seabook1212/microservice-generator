def identity(name):
    return "db_" + name.replace("-", "_")


def sql(m):
    """Run in psql in a new database. Passwords are supplied at deployment."""
    lines = [
        r"\set ON_ERROR_STOP on",
        "BEGIN;",
        "REVOKE CREATE ON SCHEMA public FROM PUBLIC;",
    ]
    types = {"string": "TEXT", "int": "BIGINT", "bool": "BOOLEAN"}
    for owner in sorted({t["owner"] for t in m.tables.values()}):
        user = identity(owner)
        lines.extend(
            [
                f"\\getenv password {user.upper()}",
                f"CREATE ROLE {user} LOGIN PASSWORD :'password';",
                f"CREATE SCHEMA {user} AUTHORIZATION {user};",
                f"ALTER ROLE {user} SET search_path TO {user};",
            ]
        )

    def literal(v):
        if isinstance(v, str):
            return "'" + v.replace("'", "''") + "'"
        return str(v)

    for name, t in m.tables.items():
        user = identity(t["owner"])
        table = f'{user}."{name}"'
        cols = ", ".join(f'"{k}" {types[v]} NOT NULL' for k, v in t["fields"].items())
        pks = ", ".join(f'"{k}"' for k in t["primaryKey"])
        lines.append(f"CREATE TABLE {table} ({cols}, PRIMARY KEY ({pks}));")
        lines.append(f"GRANT SELECT, INSERT ON {table} TO {user};")
        rows = m.rows[name]
        for i in range(0, len(rows), 500):
            values = ",\n".join(
                "(" + ",".join(literal(row[k]) for k in t["fields"]) + ")"
                for row in rows[i : i + 500]
            )
            lines.append(f"INSERT INTO {table} VALUES\n{values};")
    import hashlib

    digest = hashlib.sha256("\n".join(lines).encode()).hexdigest()
    before = [
        lines[0],
        "CREATE TABLE IF NOT EXISTS public.bench_initialization (digest text PRIMARY KEY);",
        f"SELECT EXISTS (SELECT 1 FROM public.bench_initialization WHERE digest='{digest}') AS initialized \\gset",
        r"\if :initialized",
        r"\echo Dataset already initialized",
        r"\else",
    ]
    return "\n".join(
        before
        + lines[1:]
        + [
            f"INSERT INTO public.bench_initialization VALUES ('{digest}');",
            "COMMIT;",
            r"\endif",
            "",
        ]
    )
