# 07 · Resource planning

[Middleware](06-middleware-planner.md) · [Next · telemetry](08-telemetry.md)

## Separate allocation from work

Resource requests and limits determine the intended deployment budget. Execution steps determine work such as database queries, payload processing, or bounded CPU tasks. Store both in the plan. Treat a CPU-intensive step, a reduced CPU limit, and an injected CPU fault as three different experimental conditions.

Use one Uvicorn worker per container and one replica per service for the initial reference run. Include only the clients, drivers, and instrumentation required by that service. Multiple workers and replicas should be explicit experimental choices.

## Starting values for calibration

These values are planning hypotheses. Validate them on the target Linux cluster with instrumentation enabled before running comparative experiments.

| Profile | CPU request | Memory request | Memory limit | Example role |
| --- | ---: | ---: | ---: | --- |
| Lightweight | 25m | 96 MiB | 192 MiB | Local rule evaluation |
| Standard | 50m | 128 MiB | 256 MiB | Routing and aggregation |
| Database intensive | 100m | 192 MiB | 384 MiB | Inventory lookup |
| Compute intensive | 200m | 192 MiB | 512 MiB | Synthetic processing |

A preliminary macOS process check used Python 3.13.3, one Uvicorn worker, ten concurrent clients, and 500 local requests per trial. Mean warm RSS over three trials was about 67 MiB for the minimal service, 73 MiB with HTTPX and Prometheus, and 113 MiB with database drivers and tracing libraries loaded. These observations exclude live database connections and telemetry export. They are informal development observations. No container capacity claim follows from them.

## Capacity report

Sum each application container's request multiplied by its replica count. List gateway, database, cache, collector, storage, workload generation, and cluster overhead separately. Report node-level fit and available scheduling capacity when those inputs are supplied. The generator itself needs no cluster access.

| Scenario | Application memory requests only |
| --- | ---: |
| 30 services, one replica, 128 MiB each | 3.75 GiB |
| 300 services, one replica, 128 MiB each | 37.5 GiB |
| 300 services, one replica, 192 MiB each | 56.25 GiB |
| 300 services, two replicas, 192 MiB each | 112.5 GiB |

Also check the sum of connection pool maxima per database, allowing for workers, replicas, initialization, and monitoring. With 18 clients and a maximum of three connections per process, the regional deployment could consume 54 application connections. A minimum pool size of zero is a starting option where supported.

## Calibration protocol

Measure warm and peak container working set, process RSS, CPU usage, throttling, connection counts, and dropped telemetry under representative loads. Repeat under the intended fault conditions. Document the safety margin and lock the selected profiles before comparisons. Record evictions, restarts, and out-of-memory events.

A fixed per-service budget increases total resources as the application grows. A fixed total budget reduces resources available to each service. Report them as separate studies. See [experimental controls](../research/experimental-design.md).
