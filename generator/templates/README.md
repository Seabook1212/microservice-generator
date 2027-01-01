# Generated microservice benchmark

This directory is a standalone application. Inspect the public API in `contracts/public.json`, the graph in `spec/service-graph.json`, and the planned requests in `spec/coverage-plan.json`. Edit business handlers in `services/<name>/main.py`.

## Local deployment

Use a fresh project directory and unused ports. Run the following commands here with Docker Compose v2.20.2 or newer, Python 3.11 or newer, pytest and HTTPX.

```sh
python3 prepare.py
docker compose build
docker compose up -d --wait --wait-timeout 120
docker compose ps -a
BENCH_COMPOSE=1 python3 -m pytest tests -q -s
```

Wait for the initialization job to exit successfully and the services to start before testing. The gateway listens on http://127.0.0.1:8080 and Jaeger on http://127.0.0.1:16686. Override host ports with GATEWAY_PORT and TRACE_PORT and set BENCH_URL and JAEGER_URL for pytest. Use a unique COMPOSE_PROJECT_NAME when running variants concurrently. Credentials are generated locally in .env. Keep that file private.

Acceptance tests assume an initialized, unused dataset and write real orders. BENCH_COMPOSE=1 enables direct storage checks for the reference checkout. Without it, the checkout suite waits for cache expiry between cold cases. Use BENCH_SKIP_TRACES=1 only for an HTTP smoke test. A trace-free run cannot establish coverage.

Run `python3 workloads/replay.py --count 100 --rate 10` after verification for a short open-loop workload. Use a fresh baseline for repeatable experiments. The default workload cycles through successful fixtures. Use --run-id trial1 to choose a repeatable prefix for new order IDs on /api/orders. Reads refer to acceptance fixtures. Use --file path.jsonl to replay a custom sequence without rewriting any IDs.

The database and trace store are disposable. To discard **this project's** test state and containers, use `docker compose down -v`. Recreate the stack for a fresh acceptance run.

## Kubernetes

Use an isolated development cluster. The namespace and local image tags are listed in `deploy/inventory.json`. Build with Compose first. Load all listed images into the cluster or replace the generated image references with your own published tags. No registry push is performed here.

```sh
NS=$(python3 -c 'import json; print(json.load(open("deploy/inventory.json"))["name"])')
kubectl create namespace "$NS"
python3 prepare.py --k8s | kubectl apply -f -
kubectl apply -f deploy/k8s.yaml
kubectl -n "$NS" get jobs,pods
```

Stop if the namespace already exists. For stateless examples there are no database secrets and the prepare step with --k8s can be skipped. Wait for database-init when present and check deployment readiness. In separate terminals, port-forward service/gateway on 8080 and service/jaeger on 16686, then run the tests without BENCH_COMPOSE. Inspect logs with kubectl logs and scrape /metrics on port 8000 inside the namespace. The manifests assume a network policy provider and an in-namespace scraper labeled app=monitoring. No external load balancer or permanent telemetry storage is provisioned.

Use a fresh namespace per experiment. Verify your kubectl context and namespace before removing experiment resources. Never delete shared infrastructure.
