"""Shared application plan. Planner-owned Python statements never come from raw input."""

import keyword
import re

import networkx as nx
from pydantic import BaseModel

from .spec import require
from .topology import verify


class Model:
    def __init__(self, s):
        self.s = s
        self.ops = {}
        self.tables = {}
        self.graph = nx.DiGraph()
        self.calls = []
        self.effects = []
        self.cases = []
        self.rows = {}
        self.routes = list(s.gateway.routes)
        self.roles = {}

    def add(self, key, inputs, outputs, lines, *, constraints=None, role=None):
        for field in inputs.keys() | outputs.keys():
            require(
                not keyword.iskeyword(field)
                and not hasattr(BaseModel, field)
                and field not in ("Field", "ConfigDict", "str", "int", "bool"),
                key,
                "Reserved Python or Pydantic field name: " + field,
            )
        name = key.split(".")[0]
        self.graph.add_node(name)
        self.roles[name] = role or name
        self.ops[key] = {
            "input": inputs,
            "result": outputs,
            "body": lines,
            "constraints": constraints or {},
        }

    def call(self, source, target, guard=None):
        self.graph.add_edge(source.split(".")[0], target.split(".")[0])
        self.calls.append({"source": source, "target": target, "guard": guard})

    def effect(self, key, kind, action, resource):
        self.effects.append(
            {"operation": key, "kind": kind, "action": action, "resource": resource}
        )

    def table(self, name, owner, fields, key, rows):
        self.tables[name] = {"owner": owner, "fields": fields, "primaryKey": key}
        self.rows[name] = rows

    def case(self, method, path, body, status, **expect):
        self.cases.append(
            dict(method=method, path=path, body=body, status=status, **expect)
        )

    def public(self, target, method="POST"):
        found = next(
            (r for r in self.routes if r.target == target and r.method == method), None
        )
        require(found, "gateway.routes", f"Missing {method} route to {target}")
        return found

    def finalize(self):
        stats = verify(self.graph, self.s.topology)
        require(
            len(self.graph) <= 500 and self.graph.number_of_edges() <= 3000,
            "services",
            "Too many services or edges",
        )
        require(
            len(self.calls) <= 8000 and len(self.ops) <= 2000,
            "services",
            "Expansion limit exceeded",
        )
        reachable = set()
        for i, r in enumerate(self.routes):
            path = f"gateway.routes[{i}]"
            require(r.target in self.ops, path, "Unknown target")
            params = re.findall(r"{(\w+)}", r.path)
            require(
                (r.method == "POST" and not params)
                or (
                    r.method == "GET"
                    and len(params) == len(set(params))
                    and set(params) == set(self.ops[r.target]["input"])
                ),
                path,
                "Route parameters must match inputs",
            )
            for prev in self.routes[:i]:
                a, b = r.path.split("/"), prev.path.split("/")
                require(
                    prev.method != r.method
                    or len(a) != len(b)
                    or any(
                        x != y and not x.startswith("{") and not y.startswith("{")
                        for x, y in zip(a, b)
                    ),
                    path,
                    "Overlapping routes",
                )
            reachable.add(r.target)
        dag = nx.DiGraph()
        dag.add_nodes_from(self.ops)
        for c in self.calls:
            require(
                c["source"] in self.ops and c["target"] in self.ops,
                "calls",
                "Undefined operation",
            )
            dag.add_edge(c["source"], c["target"])
        for key in nx.topological_sort(dag):
            if key in reachable:
                reachable.update(dag.successors(key))
        missing = self.ops.keys() - reachable
        require(
            not missing,
            "gateway.routes",
            f"Unreachable operations: {sorted(missing)[:4]}",
        )
        used = {e["kind"] for e in self.effects}
        require(
            used == {c.kind for c in self.s.components.values()},
            "components",
            "Components must match the workflow's storage requirements",
        )
        db = {
            e["operation"].split(".")[0]
            for e in self.effects
            if e["kind"] == "postgres"
        }
        cache = {
            e["operation"].split(".")[0] for e in self.effects if e["kind"] == "redis"
        }
        services = {}
        for name in sorted(self.graph):
            cpu, mem, limit = (100, 192, 384) if name in db else (50, 128, 256)
            services[name] = {
                "role": self.roles[name],
                "postgres": name in db,
                "redis": name in cache,
                "cpuMillis": cpu,
                "memoryMiB": mem,
                "limitMiB": limit,
            }
        count = self.s.defaults.replicas
        stats.update(
            operationCount=len(self.ops),
            routeCount=len(self.routes),
            applicationPods=len(services) * count,
            cpuMillis=sum(x["cpuMillis"] for x in services.values()) * count,
            memoryMiB=sum(x["memoryMiB"] for x in services.values()) * count,
            componentCount=len(used),
            plannedRequests=len(self.cases),
        )
        self.report = {
            "name": self.s.name,
            "stats": stats,
            "services": services,
            "edges": sorted(self.graph.edges()),
            "calls": self.calls,
            "effects": self.effects,
            "tables": self.tables,
            "rows": {k: len(v) for k, v in self.rows.items()},
            "operations": {
                k: {f: v for f, v in o.items() if f != "body"}
                for k, o in self.ops.items()
            },
            "routes": [r.model_dump() for r in self.routes],
        }
        return self
