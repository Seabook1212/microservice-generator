"""Render a single deployment inventory into Compose and Kubernetes resources."""

import json

import yaml

from .database import identity, sql
from .gateway import envoy

ENVOY = "envoyproxy/envoy:v1.34.2"
JAEGER = "jaegertracing/all-in-one:1.67.0"
PG = "postgres:16-alpine"
REDIS = "redis:7-alpine"


def dump(x):
    return yaml.safe_dump(x, sort_keys=False, width=110)


def deploy(m, files):
    namespace = m.s.name
    jobs = {}
    creds = {}
    ports = {"gateway": [8080], "jaeger": [4317, 4318, 16686]}
    environments = {"jaeger": {"COLLECTOR_OTLP_ENABLED": "true"}, "gateway": {}}
    images = {"gateway": ENVOY, "jaeger": JAEGER}
    services = m.report["services"]
    if m.tables:
        ports["postgres"] = [5432]
        images["postgres"] = PG
        creds["postgres"] = {"POSTGRES_PASSWORD": "PG_ADMIN"}
        environments["postgres"] = {"POSTGRES_DB": "bench"}
        jobs["database-init"] = "database"
        environments["database-init"] = {
            "PGHOST": "postgres",
            "PGDATABASE": "bench",
            "PGUSER": "postgres",
        }
        creds["database-init"] = {"PGPASSWORD": "PG_ADMIN"}
        files["database/init.sql"] = sql(m)
        files["database/Dockerfile"] = f"""FROM {PG}
COPY init.sql /init.sql
ENTRYPOINT ["sh","-ec","until pg_isready -q; do sleep 1; done; exec psql -X -f /init.sql"]
"""
    if any(x["redis"] for x in services.values()):
        ports["redis"] = [6379]
        images["redis"] = REDIS
        environments["redis"] = {}
    for name, svc in services.items():
        ports[name] = [8000]
        jobs[name] = "services/" + name
        env = environments[name] = {"OTEL_EXPORTER_OTLP_ENDPOINT": "http://jaeger:4318"}
        if svc["postgres"]:
            key = identity(name).upper()
            creds["database-init"][key] = key
            creds[name] = {"DATABASE_URL": "URL_" + key}
        if svc["redis"]:
            env["REDIS_URL"] = "redis://redis:6379"
    images.update({n: f"{namespace}/{n}:v1" for n in jobs})
    compose = {}
    resources = [
        {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": namespace}}
    ]

    def add(kind, name, **attrs):
        ver = {
            "Deployment": "apps/v1",
            "Job": "batch/v1",
            "NetworkPolicy": "networking.k8s.io/v1",
        }.get(kind, "v1")
        resources.append(
            dict(
                apiVersion=ver,
                kind=kind,
                metadata={"name": name, "namespace": namespace},
                **attrs,
            )
        )

    files["gateway/envoy.yaml"] = envoy(m)
    add("ConfigMap", "gateway", data={"envoy.yaml": files["gateway/envoy.yaml"]})
    for name, image in images.items():
        env = environments[name]
        secret = creds.get(name, {})
        comp = compose[name] = {
            "image": image,
            "environment": {
                **env,
                **{
                    k: "${" + v + ":?Run python prepare.py first}"
                    for k, v in secret.items()
                },
            },
        }
        if name in jobs:
            comp.update(build="./" + jobs[name], pull_policy="never")
        if name == "gateway":
            comp.update(
                ports=["127.0.0.1:${GATEWAY_PORT:-8080}:8080"],
                volumes=["./gateway/envoy.yaml:/etc/envoy/envoy.yaml:ro"],
            )
        if name == "jaeger":
            comp.update(ports=["127.0.0.1:${TRACE_PORT:-16686}:16686"])
        if name == "database-init":
            comp["depends_on"] = ["postgres"]
        if name in services:
            comp["healthcheck"] = {
                "test": [
                    "CMD",
                    "python",
                    "-c",
                    "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/ready', timeout=2)",
                ],
                "interval": "10s",
                "timeout": "4s",
                "start_period": "15s",
                "start_interval": "2s",
                "retries": 6,
            }
        if name in services and m.tables:
            comp["depends_on"] = {
                "database-init": {"condition": "service_completed_successfully"}
            }
        labels = {"app": name}
        container = {
            "name": name,
            "image": image,
            "imagePullPolicy": "IfNotPresent",
            "env": [{"name": k, "value": v} for k, v in env.items()]
            + [
                {
                    "name": k,
                    "valueFrom": {"secretKeyRef": {"name": "auth-" + name, "key": k}},
                }
                for k in secret
            ],
        }
        pod = {"containers": [container], "automountServiceAccountToken": False}
        if name == "database-init":
            pod["restartPolicy"] = "Never"
            add(
                "Job",
                name,
                spec={
                    "backoffLimit": 1,
                    "activeDeadlineSeconds": 300,
                    "template": {"metadata": {"labels": labels}, "spec": pod},
                },
            )
            continue
        if name == "gateway":
            container["volumeMounts"] = [
                {"name": "config", "mountPath": "/etc/envoy", "readOnly": True}
            ]
            pod["volumes"] = [{"name": "config", "configMap": {"name": "gateway"}}]
        if name in services:
            svc = services[name]
            container["env"] += [
                {
                    "name": key,
                    "valueFrom": {"fieldRef": {"fieldPath": "metadata." + field}},
                }
                for key, field in [
                    ("POD_UID", "uid"),
                    ("POD_NAME", "name"),
                    ("POD_NAMESPACE", "namespace"),
                ]
            ]
            container["resources"] = {
                "requests": {
                    "cpu": f"{svc['cpuMillis']}m",
                    "memory": f"{svc['memoryMiB']}Mi",
                },
                "limits": {"memory": f"{svc['limitMiB']}Mi"},
            }
        for probe, path in [("readinessProbe", "/ready"), ("livenessProbe", "/health")]:
            handler = (
                {"httpGet": {"path": path, "port": 8000}}
                if name in services
                else {"tcpSocket": {"port": ports[name][0]}}
            )
            container[probe] = dict(
                **handler, periodSeconds=5, timeoutSeconds=2, failureThreshold=6
            )
        container["ports"] = [{"containerPort": p} for p in ports[name]]
        meta = {"labels": labels}
        if name in services:
            meta["annotations"] = {
                "prometheus.io/scrape": "true",
                "prometheus.io/port": "8000",
                "prometheus.io/path": "/metrics",
            }
        add(
            "Deployment",
            name,
            spec={
                "replicas": m.s.defaults.replicas if name in services else 1,
                "selector": {"matchLabels": labels},
                "template": {"metadata": meta, "spec": pod},
            },
        )
        add(
            "Service",
            name,
            spec={
                "selector": labels,
                "ports": [
                    {"name": "tcp-" + str(p), "port": p, "targetPort": p}
                    for p in ports[name]
                ],
            },
        )
        if name not in {"gateway", "jaeger"}:
            if name in services:
                callers = set(m.graph.predecessors(name))
                if any(r.target.split(".")[0] == name for r in m.routes):
                    callers.add("gateway")
                callers.add("monitoring")
            else:
                callers = {n for n, svc in services.items() if svc[name]}
                if name == "postgres":
                    callers.add("database-init")
            ingress = {
                "from": [
                    {"podSelector": {"matchLabels": {"app": c}}}
                    for c in sorted(callers)
                ],
                "ports": [{"protocol": "TCP", "port": ports[name][0]}],
            }
            add(
                "NetworkPolicy",
                "allow-" + name,
                spec={
                    "podSelector": {"matchLabels": labels},
                    "policyTypes": ["Ingress"],
                    "ingress": [ingress],
                },
            )
    files["compose.yaml"] = dump({"name": namespace, "services": compose})
    files["deploy/k8s.yaml"] = "---\n".join(dump(o) for o in resources)
    files["deploy/inventory.json"] = json.dumps(
        {"name": namespace, "secrets": creds, "images": {k: images[k] for k in jobs}},
        indent=2,
    )
