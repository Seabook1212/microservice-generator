"""Acceptance tests for a freshly initialized environment. Run from the archive root."""

import itertools
import json
import os
import subprocess
import time
from collections import Counter
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / "spec/application-model.json").read_text())
CASES = json.loads((ROOT / "spec/coverage-plan.json").read_text())
BASE = os.getenv("BENCH_URL", "http://127.0.0.1:8080")
JAEGER = os.getenv("JAEGER_URL", "http://127.0.0.1:16686")
COMPOSE = os.getenv("BENCH_COMPOSE") == "1"


def execute(service, *command):
    return subprocess.check_output(
        ["docker", "compose", "exec", "-T", service, *command], cwd=ROOT, text=True
    ).strip()


def inspect_trace(client, case, trace_id):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        r = client.get(JAEGER + "/api/traces/" + trace_id)
        if r.status_code == 200 and r.json().get("data"):
            trace = r.json()["data"][0]
            spans = trace["spans"]
            names = [s["operationName"] for s in spans]
            operations = [s for s in names if s in PLAN["operations"]]
            calls = [s for s in spans if s["operationName"].startswith("call ")]
            if (
                "ingress" in names
                and len(calls) == case["calls"]
                and len(operations) == 1 + len(calls)
                and Counter(names) >= Counter(case.get("operations", []))
            ):
                by_id = {s["spanID"]: s for s in spans}
                edges = []
                for s in calls:
                    target = s["operationName"][5:]
                    parent = by_id[s["references"][0]["spanID"]]["operationName"]
                    assert any(
                        child["operationName"] == target
                        and child["references"]
                        and child["references"][0]["spanID"] == s["spanID"]
                        for child in spans
                    )
                    edges.append((parent.split(".")[0], target.split(".")[0]))
                if "operations" in case:
                    assert Counter(n for n in names if n.count(".") == 2) == Counter(
                        case["operations"]
                    )
                if "expectedPath" in case:
                    path = case["expectedPath"]
                    assert Counter(edges) == Counter(itertools.pairwise(path))
                return set(operations), set(edges)
        time.sleep(0.25)
    raise AssertionError(f"Trace {trace_id} incomplete or unexpected for {case}")


def test_gateway():
    with httpx.Client(base_url=BASE, trust_env=False) as client:
        for path in ["/internal/v1/check", "/health", "/metrics", "/not-a-route"]:
            assert client.get(path).status_code == 404
        for route in PLAN["routes"]:
            op = PLAN["operations"][route["target"]]
            if route["method"] == "POST" and op["input"]:
                assert client.post(route["path"], json={}).status_code == 422


def test_workflows():
    if not CASES:
        import pytest

        pytest.skip(
            "No business fixture. Supply a coverage plan to test this explicit workflow."
        )
    traces = []
    with httpx.Client(base_url=BASE, trust_env=False, timeout=60) as client:
        for c in CASES:
            if "catalog.redis.miss" in c.get("operations", []):
                if COMPOSE:
                    execute("redis", "redis-cli", "DEL", PLAN["name"] + ":products:P01")
                elif traces:
                    time.sleep(61)
            r = client.request(c["method"], c["path"], json=c["body"])
            assert r.status_code == c["status"], (c, r.text)
            assert r.json() == c["result"]
            traces.append((c, r.headers["x-bench-trace-id"]))
            if COMPOSE and ("persisted" in c or "absent" in c):
                record = c.get("persisted", c.get("absent"))
                rows = execute(
                    "postgres",
                    "psql",
                    "-U",
                    "postgres",
                    "-d",
                    "bench",
                    "-At",
                    "-c",
                    """SELECT row_to_json(t) FROM db_orders.orders t WHERE id IN ('A01','A02')""",
                )
                records = {v["id"]: v for v in map(json.loads, rows.splitlines())}
                if "persisted" in c:
                    assert records[record["key"]] == c["result"]
                    key = PLAN["name"] + ":products:P01"
                    assert int(execute("redis", "redis-cli", "TTL", key)) > 0
                    assert (
                        json.loads(execute("redis", "redis-cli", "GET", key))[
                            "unitCents"
                        ]
                        == 2500
                    )
                else:
                    assert record["key"] not in records
        if os.getenv("BENCH_SKIP_TRACES") != "1":
            operations, edges = set(), set()
            for case, trace_id in traces:
                seen, links = inspect_trace(client, case, trace_id)
                operations.update(seen)
                edges.update(links)
            assert operations == set(PLAN["operations"])
            assert edges == set(map(tuple, PLAN["edges"]))
            print(
                f"Verified {len(traces)} requests, {len(operations)} operations and {len(edges)} service edges"
            )
