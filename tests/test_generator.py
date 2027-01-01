import asyncio
import itertools
import json
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import httpx
import pytest
import yaml

from generator.api import app
from generator.planner import plan
from generator.render import archive, render
from generator.spec import Invalid, load

ROOT = Path(__file__).resolve().parents[1]


def sample(name):
    return load((ROOT / "examples" / (name + ".yaml")).read_bytes())


@pytest.mark.parametrize(
    "name,n,e,d",
    [
        ("chain", 5, 4, 4),
        ("star", 5, 4, 1),
        ("tree", 5, 4, 2),
        ("custom", 5, 5, 3),
        ("random-dag", 30, 45, 5),
        ("layered-300", 300, 600, 4),
        ("checkout", 3, 2, 1),
    ],
)
def test_graph(name, n, e, d):
    m = plan(sample(name))
    assert (len(m.graph), m.graph.number_of_edges(), m.report["stats"]["maxDepth"]) == (
        n,
        e,
        d,
    )
    assert m.report == plan(sample(name)).report
    assert m.cases


@pytest.mark.parametrize("n,z,w", [(14, 4, 4), (22, 8, 8), (30, 8, 16)])
def test_partition(n, z, w):
    spec = sample("regional-checkout")
    spec["business"]["partitions"].update(zone=z, warehouse=w)
    spec["topology"].update(serviceCount=n, edgeCount=n - 1)
    m = plan(spec)
    assert len(m.ops) == 2 * n + 1
    assert len(m.cases) == 35
    assert len(m.rows["orders"]) == 2000
    assert sum(len(v) for k, v in m.rows.items() if k.startswith("stock")) == 80000
    assert m.cases[10]["result"]["totalCents"] == 5300
    assert all(c["calls"] == 4 for c in m.cases[:32])
    assert m.cases[-1]["status"] == 409


@pytest.mark.parametrize(
    "invalid",
    [
        "name: a\nname: b",
        "a: &x []\nb: *x",
        "!!python/object:bad {}",
        "null: 2",
        "a: 2020-01-01",
    ],
)
def test_unsafe_yaml(invalid):
    with pytest.raises(Invalid):
        load(invalid)


@pytest.mark.parametrize(
    "change",
    [
        {"maxDepth": 2},
        {"edgeCount": 6},
        {"maxFanOut": 0},
        {"serviceCount": 9},
        {"maxServicesPerRequest": 4},
        {"maxCallsPerRequest": 3},
        {"checks": []},
        {"kind": "custom", "nodes": ["a", "b"], "edges": [["a", "b"], ["b", "a"]]},
    ],
)
def test_contradictions(change):
    s = sample("chain")
    s["topology"].update(change)
    with pytest.raises(Invalid):
        plan(s)


def test_malformed():
    s = sample("checkout")
    s["gateway"]["routes"].append(s["gateway"]["routes"][0])
    with pytest.raises(Invalid, match="Overlapping"):
        plan(s)
    s = sample("checkout")
    op = s["services"]["orders"]["operations"]["create"]
    op["steps"][0]["parallel"][1]["args"]["sku"] = "product.sku"
    with pytest.raises(Invalid, match="Undefined reference"):
        plan(s)
    s = sample("checkout")
    s["tables"]["stock"]["owner"] = "catalog"
    with pytest.raises(Invalid, match="unowned"):
        plan(s)


def test_api_archive_and_validation():
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as c:
            spec = sample("checkout")
            assert (await c.post("/v1/plan", json=spec)).json()["stats"][
                "edgeCount"
            ] == 2
            assert (
                await c.post("/v1/validate", content='{"a":4,"a":5}')
            ).status_code == 422
            assert (
                await c.post("/v1/generate", json=dict(spec, output="/tmp/xxx"))
            ).status_code == 422
            response = await c.post("/v1/generate", json=spec)
            assert response.status_code == 200
            assert response.content == archive(render(plan(spec)))
            with ZipFile(BytesIO(response.content)) as z:
                assert b"await insert" in z.read("services/orders/main.py")
                assert b"CREATE TABLE" in z.read("database/init.sql")
                assert ".env" not in z.namelist()
                assert json.loads(z.read("contracts/public.json"))["paths"][
                    "/api/orders"
                ]["post"]["responses"]["201"]
                manifests = list(yaml.safe_load_all(z.read("deploy/k8s.yaml")))
                assert sum(x["kind"] == "Deployment" for x in manifests) == 7

    asyncio.run(run())


def test_reference_cases():
    m = plan(sample("checkout"))
    assert [x["status"] for x in m.cases] == [201, 200, 200, 409]
    assert m.cases[0]["calls"] == 2 and m.cases[3]["absent"]["key"] == "A02"


def test_custom_explicit(tmp_path):
    spec = {
        "name": "echo-test",
        "apiVersion": "bench/v1alpha1",
        "services": {
            "echo": {
                "operations": {
                    "repeat": {
                        "input": {"a": "string"},
                        "steps": [],
                        "result": {"echo": "input.a"},
                    }
                }
            }
        },
        "gateway": {
            "routes": [{"method": "POST", "path": "/api/echo", "target": "echo.repeat"}]
        },
    }
    m = plan(spec)
    assert m.cases[0]["result"] == {"echo": "A01"}
    files = render(m)
    for mod in ["main.py", "runtime.py"]:
        (tmp_path / mod).write_text(files["services/echo/" + mod])
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from main import app; assert '/api/echo' in app.openapi()['paths']",
        ],
        cwd=tmp_path,
        check=True,
    )
    assert "asyncpg" not in files["services/echo/requirements.txt"]


def test_cli_no_overwrite(tmp_path):
    out = tmp_path / "out"
    cmd = [
        sys.executable,
        "-m",
        "generator",
        "generate",
        str(ROOT / "examples/chain.yaml"),
        "-o",
        str(out),
    ]
    subprocess.run(cmd, check=True)
    (out / "README.md").write_text("edit")
    assert subprocess.run(cmd, check=False).returncode != 0
    assert (out / "README.md").read_text() == "edit"


@pytest.mark.parametrize("name", ["checkout", "chain", "regional-checkout"])
def test_standard_schemas(name):
    import kubernetes_validate
    import openapi_spec_validator

    files = render(plan(sample(name)))
    for resource in yaml.safe_load_all(files["deploy/k8s.yaml"]):
        kubernetes_validate.validate(resource, desired_version="1.32.0", strict=True)
    for path, data in files.items():
        if path.startswith("contracts/"):
            openapi_spec_validator.validate(json.loads(data))


def test_layered_coverage():
    m = plan(sample("layered-300"))
    assert len(m.cases) == 470

    def service(i):
        return "review" if not i else f"check-{i:02d}"

    paths = {tuple(c["expectedPath"]) for c in m.cases}
    assert paths == {
        tuple(map(service, [0, 1 + j % 5, 6 + j % 25, 31 + j % 100, 131 + j % 169]))
        for j in range(470)
    }
    assert set(m.graph.edges) == {
        edge for path in paths for edge in itertools.pairwise(path)
    }
    assert sum(c["calls"] for c in m.cases) == 1880


def test_route_overrides():
    spec = sample("tree")
    spec["gateway"] = {
        "routes": [
            {
                "method": "POST",
                "path": "/api/review",
                "target": "review.evaluate",
                "successStatus": 202,
            }
        ]
    }
    assert all(
        (c["path"], c["status"]) == ("/api/review", 202) for c in plan(spec).cases
    )


def test_reference_fixture_matches_examples():
    for name in ("checkout", "checkout-test"):
        assert sample(name) == load(
            (ROOT / "generator" / (name + ".yaml")).read_bytes()
        )


def test_generated_partition_handlers(tmp_path, monkeypatch):
    """Run the actual business functions, replacing only the HTTP transport."""
    import importlib.util
    from types import SimpleNamespace

    from fastapi import FastAPI

    model = plan(sample("layered-300"))
    bundle = render(model)
    handlers = {}
    visited = []

    async def dispatch(target, payload):
        visited.append(target.split(".")[0])
        return await handlers[target](payload)

    for name in model.graph:
        path = tmp_path / f"{name}.py"
        path.write_text(bundle[f"services/{name}/main.py"])
        runtime = SimpleNamespace(
            app=FastAPI(), call=dispatch, Failure=ValueError, run=None, join=None
        )
        monkeypatch.setitem(sys.modules, "runtime", runtime)
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        handlers[name + ".evaluate"] = module.handle_evaluate

    async def verify():
        for case in json.loads(bundle["spec/coverage-plan.json"]):
            visited.clear()
            assert await dispatch("review.evaluate", case["body"]) == case["result"]
            assert visited == case["expectedPath"]
        with pytest.raises(ValueError, match="UNKNOWN_PARTITION"):
            await dispatch("review.evaluate", {"quantity": 1, "partition": -1})

    asyncio.run(verify())
