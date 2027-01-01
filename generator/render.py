"""Build standalone source trees and reproducible in-memory archives."""

import hashlib
import io
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .deploy import deploy

TEMPLATES = Path(__file__).parent / "templates"
env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
)
env.filters["py"] = repr
TYPES = {"string": "str", "int": "int", "bool": "bool"}
KEYS = {"min": "ge", "max": "le", "minLength": "min_length"}
JSON_TYPES = {"string": "string", "int": "integer", "bool": "boolean"}
COMMON = """fastapi==0.115.12
uvicorn==0.34.2
httpx==0.28.1
opentelemetry-exporter-otlp-proto-http==1.32.1
opentelemetry-sdk==1.32.1
prometheus-client==0.21.1
"""


def encode(value):
    return json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def contract(m, title, routes):
    paths = {}
    for r in routes:
        op = m.ops[r["target"]]

        def schema(fields):
            return {
                "type": "object",
                "required": list(fields),
                "properties": {k: {"type": JSON_TYPES[t]} for k, t in fields.items()},
                "additionalProperties": False,
            }

        req = schema(op["input"])
        for k, limits in op["constraints"].items():
            for lim, v in limits.items():
                req["properties"][k][
                    {"min": "minimum", "max": "maximum", "minLength": "minLength"}[lim]
                ] = v
        method = r["method"].lower()
        uid = r["target"] + "." + str(len(paths)) + "." + method
        spec = {
            "operationId": uid,
            "responses": {
                str(r["successStatus"]): {
                    "description": "Success",
                    "content": {"application/json": {"schema": schema(op["result"])}},
                }
            },
        }
        if method == "get":
            spec["parameters"] = [
                {"in": "path", "name": k, "required": True, "schema": v}
                for k, v in req["properties"].items()
            ]
        else:
            spec["requestBody"] = {
                "required": True,
                "content": {"application/json": {"schema": req}},
            }
        paths.setdefault(r["path"], {})[method] = spec
    return encode(
        {"openapi": "3.1.0", "info": {"title": title, "version": "1.0"}, "paths": paths}
    )


def render(m):
    files = {}
    files["spec/input.yaml"] = yaml.safe_dump(
        m.s.model_dump(exclude_unset=True), sort_keys=False
    )
    files["spec/application-model.json"] = encode(m.report)
    files["spec/resolved-spec.yaml"] = yaml.safe_dump(
        m.s.model_dump(exclude_none=True), sort_keys=False
    )
    files["spec/service-graph.json"] = encode(
        {"nodes": list(m.report["services"]), "edges": m.report["edges"]}
    )
    files["spec/endpoint-graph.json"] = encode(m.calls)
    files["spec/middleware-graph.json"] = encode(m.effects)
    files["spec/coverage-plan.json"] = encode(m.cases)
    files["contracts/public.json"] = contract(m, m.s.name, m.report["routes"])
    called = {c["target"] for c in m.calls}
    for service, meta in m.report["services"].items():
        base = "services/" + service + "/"
        deps = COMMON
        if meta["postgres"]:
            deps += "asyncpg==0.30.0\n"
        if meta["redis"]:
            deps += "redis==5.2.1\n"
        files[base + "requirements.txt"] = deps
        files[base + "Dockerfile"] = (TEMPLATES / "Dockerfile").read_text()
        handlers = []
        internal = []
        for k, o in m.ops.items():
            if k.split(".")[0] != service:
                continue
            routes = [r for r in m.report["routes"] if r["target"] == k]
            if k in called:
                route = {
                    "target": k,
                    "path": "/internal/v1/" + k.split(".")[1],
                    "method": "POST",
                    "successStatus": 200,
                }
                internal.append(route)
                routes.append(route)
            fields = {
                name: {
                    KEYS[lim]: v for lim, v in o["constraints"].get(name, {}).items()
                }
                for name in o["input"]
            }
            handlers.append(dict(**o, key=k, fields=fields, routes=routes))
        files["contracts/" + service + ".internal.json"] = contract(
            m, service, internal
        )
        for module in ["main", "runtime"]:
            src = env.get_template(module + ".py.j2").render(
                service=service,
                types=TYPES,
                handlers=handlers,
                app_name=m.s.name,
                timeout=m.s.defaults.timeoutMs,
                **meta,
            )
            compile(src, base + module + ".py", "exec")
            files[base + module + ".py"] = src
    deploy(m, files)
    for key in ["prepare.py", "tests/test_api.py", "workloads/replay.py", "README.md"]:
        files[key] = (TEMPLATES / Path(key).name).read_text()
    files[".gitignore"] = ".env\n__pycache__/\n.pytest_cache/\n"
    files["workloads/requests.jsonl"] = "".join(
        json.dumps({k: c[k] for k in ("method", "path", "body")}) + "\n"
        for c in m.cases
        if c["status"] < 400
    )
    files["spec/generation-report.json"] = encode(
        {
            "generator": "0.1.0",
            "stats": m.report["stats"],
            "sha256": {
                p: hashlib.sha256(content.encode()).hexdigest()
                for p, content in sorted(files.items())
            },
        }
    )
    return files


def archive(files):
    output = io.BytesIO()
    with ZipFile(output, "w") as z:
        for path, body in sorted(files.items()):
            info = ZipInfo(path)
            info.external_attr = 0o100644 << 16
            z.writestr(info, body, compress_type=ZIP_DEFLATED)
    return output.getvalue()
