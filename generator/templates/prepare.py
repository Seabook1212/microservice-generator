"""Create local credentials or emit Secrets for an isolated Kubernetes namespace."""

import json
import os
import pathlib
import secrets
import sys

os.umask(0o077)
inventory = json.loads(pathlib.Path("deploy/inventory.json").read_text())
path = pathlib.Path(".env")
if not path.exists():
    vals = {"PG_ADMIN": secrets.token_hex(24)}
    for key in inventory["secrets"].get("database-init", {}):
        if key.startswith("DB_"):
            vals[key] = secrets.token_hex(24)
            vals["URL_" + key] = (
                f"postgresql://{key.lower()}:{vals[key]}@postgres:5432/bench"
            )
    with path.open("x") as f:
        for k, v in vals.items():
            print(f"{k}={v}", file=f)
if "--k8s" in sys.argv:
    values = dict(x.split("=", 1) for x in path.read_text().splitlines() if "=" in x)
    items = [
        {
            "apiVersion": "v1",
            "kind": "Secret",
            "metadata": {"name": "auth-" + name, "namespace": inventory["name"]},
            "stringData": {k: values[v] for k, v in env.items()},
        }
        for name, env in inventory["secrets"].items()
    ]
    print(json.dumps({"apiVersion": "v1", "kind": "List", "items": items}))
