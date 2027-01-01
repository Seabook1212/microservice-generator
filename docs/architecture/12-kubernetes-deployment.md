# 12 · Kubernetes deployment

[Architecture](01-generator-architecture.md) · [Experimental design](../research/experimental-design.md)

## Generated resources

The generator produces manifests and instructions without cluster access. A separate benchmark framework applies them to an isolated namespace, checks readiness, and archives the effective configuration. Native Kubernetes YAML is the initial output. Environment overlays may vary image registries, namespaces, and explicitly recorded resource settings.

| Component | Resources and checks |
| --- | --- |
| Application service | Deployment, ClusterIP Service, readiness and liveness probes, requests and limits, optional settings and Secret references |
| Envoy Proxy | Deployment, Service, static routing ConfigMap, request IDs, access logs, timeouts, and trace propagation |
| PostgreSQL and Redis | Deployment or stateful workload as appropriate, Service, data volume policy, credentials, startup checks |
| Initialization | Job that loads and verifies the [dataset manifest](05-data-generation.md) |
| Observability | Collector settings, scrape targets, identity enrichment, and export destinations |
| Network isolation | NetworkPolicies derived from allowed callers, ports, DNS, monitoring, and infrastructure access |

## Gateway and service discovery

Envoy Proxy is the only public application entry point. The gateway renderer compiles method and path templates into static routes. It forwards the original path and body and addresses upstream services by Kubernetes DNS name. Internal clients call ClusterIP Services directly. No Envoy Gateway controller or mesh is required.

Only declared paths are routable. The regional preset exposes four public routes targeting checkout and catalog. Region, zone, and warehouse endpoints remain internal. A descendant can be public without becoming a graph root. The generator management API is outside the application deployment.

Default access is from inside the test cluster or through port forwarding. Disable automatic retries and autoscaling for the baseline. A different gateway renderer must preserve route matching, deadline behavior, request IDs, and trace propagation.

## Experiment lifecycle

1. Create the namespace, resolve image digests and Secret references, and verify the resource budget. Check that the cluster can enforce the requested network policies.
2. Start middleware, wait for readiness, run the initialization Job, and verify row counts and data ownership. Stop on failure.
3. Start telemetry collection and deploy application services and the gateway. Confirm expected replica counts and resolve Service names.
4. Run smoke checks and the [acceptance suite](11-test-generation.md). Verify trace continuity and collection completeness before declaring the environment ready.
5. Restore the dataset, apply the specified cache state, and start the measured protocol. Record restarts, Pod identities, and actual resource settings.
6. Remove injected faults even if the workload fails. Export observations and records before deleting experiment-owned resources. Leave unrelated namespaces and shared services intact.

For the 30-service example, one replica per service gives 30 application Pods at steady state. Count Envoy, collector, middleware, and temporary Jobs separately. A deployment run must record the actual count and any replacement Pods.
