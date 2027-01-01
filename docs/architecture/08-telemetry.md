# 08 · Telemetry and fault evidence

[Resources](07-resource-planner.md) · [Next · application model](09-application-model.md)

## Instrumentation contract

The generator emits instrumentation and collection settings. The benchmark framework operates the collectors and stores raw observations. Services use OpenTelemetry and structured JSON logs. The initial design uses a shared collector and avoids a mandatory per-Pod service mesh proxy.

| Signal | Minimum content | How it is used |
| --- | --- | --- |
| Metrics | Request and error counts, latency histograms, downstream timeouts, database operation duration, cache hits and misses | Estimate rates and latency by service, operation, and time window |
| Infrastructure metrics | Pod CPU use and throttling, memory working set, network bytes, restarts | Distinguish service symptoms from resource pressure |
| Logs | UTC timestamp, severity, service, Pod identity, operation, event, outcome, optional dependency, trace and span IDs | Explain events and associate them with requests |
| Traces | Trace ID, span ID, parent ID, kind, timestamps, operation, status, peer and resource attributes | Reconstruct request paths and timings |

Use stable route templates, operation names, and status classes for metric labels. Keep request IDs, order IDs, trace IDs, and raw URLs out of metric labels. Collect cluster, namespace, service, and Pod UID as resource identity. Align timestamps in UTC and record clock synchronization checks.

## Example trace

The regional order for W0011 should have the following structure. The illustration collapses matching HTTP client and server spans into one call. It omits cache-dependent catalog reads.

```text
Envoy → checkout.createOrder
         ├── catalog.getPrice
         ├── region-03.checkDelivery
         │   └── zone-06.resolveWarehouse
         │       └── warehouse-11.checkStock
         │           └── PostgreSQL SELECT inventory
         └── PostgreSQL INSERT orders
```

The application graph receives four service calls. The gateway hop and SQL spans belong to the complete trace and separate dependency views. Span durations can overlap. Do not sum nested durations to estimate the end-to-end latency.

Propagate W3C Trace Context through every generated client. Link the gateway request ID to the trace ID via the access log. Pair spans by trace and parent relationships, retaining separate attempts. A client timeout without a server span provides evidence of an attempt only. Mark delivery unknown when corroborating evidence is absent.

## Validation and workload modes

During acceptance, request full sampling, wait for a bounded export interval, and inspect exporter losses and missing parent spans. Missing evidence prevents a verified pass. During measured runs, record the sampling policy, collector capacity, export failures, and missing intervals. Define windows by request start time or event time consistently and document how calls crossing a boundary are handled.

For each pair of services and time window, report observed call count, failure and timeout counts, and latency distribution. A window can lose a downstream edge when an upstream guard rejects a request. Its absence alone does not identify a root cause.

## Ground truth

Store the run ID, target service or infrastructure component, Pod name and UID, fault type, intensity, planned interval, verified onset and recovery, and verification evidence in a separate record. Distinguish the initiating component from affected callers. Preserve Pod replacements and failed injection attempts. Exclude unconfirmed faults from labeled positive cases.

An application may log a downstream timeout. The fault controller alone records the injected cause. Exclude injection metadata, scenario names that encode the answer, and ground-truth labels from business responses and model features. Define any allowed topology inputs in the [evaluation protocol](../research/experimental-design.md).
