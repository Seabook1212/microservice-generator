# Configurable Benchmark Generator for Executable Microservice Applications

**Research design** — This document defines the target architecture, configuration, runtime behavior and acceptance criteria. See the [0.1.0 implementation guide](implementation.md) for the executable subset and [quick start](../README.md#run-the-checkout-benchmark) for a local deployment. The current application exposes HTTP APIs through Envoy Proxy. Browser interaction is planned for a later release.

## Documentation map

The first release targets deterministic, LLM-independent generation of Python and FastAPI applications. In topology mode the planner fixes the requested graph, then combines core business operations, supporting roles, and optional synthetic work subject to data and workflow constraints. All possible HTTP destinations are fixed during generation. At runtime a business rule can select among those destinations.

| Architecture chapter | Design question |
| --- | --- |
| [01 · Generator architecture](architecture/01-generator-architecture.md) | What belongs to the generator, the application, and the experiment framework? |
| [02 · Business model library](architecture/02-business-model-library.md) | Which domain definitions can be reused across services? |
| [03 · Topology generator](architecture/03-topology-generator.md) | How are six graph families constructed and checked, including a 300-service example? |
| [04 · Service and API planner](architecture/04-service-api-planner.md) | How are operations, data partitions, and calls assigned in the 30-service example? |
| [05 · Data generation](architecture/05-data-generation.md) | How do seed rows and request fixtures stay consistent? |
| [06 · Middleware planner](architecture/06-middleware-planner.md) | Which services access each PostgreSQL or Redis instance? |
| [07 · Resource planner](architecture/07-resource-planner.md) | How are memory, CPU, replica, and connection budgets estimated? |
| [08 · Telemetry](architecture/08-telemetry.md) | How do traces, logs, metrics, and fault evidence relate? |
| [09 · Application model](architecture/09-application-model.md) | What intermediate representation is frozen for replay? |
| [10 · Code generation](architecture/10-code-generation.md) | How do renderers create independent, editable services? |
| [11 · Test generation](architecture/11-test-generation.md) | How are coverage cases distinguished from performance traffic? |
| [12 · Kubernetes deployment](architecture/12-kubernetes-deployment.md) | What does the framework deploy and verify? |

The [application specification](specification/application-specification.md) and [business model specification](specification/business-model-specification.md) define the proposed input formats. The research notes cover [experimental design](research/experimental-design.md), [evaluation metrics](research/evaluation-metrics.md), and [related work](research/related-work.md).

### Reference cases

| Case | Purpose | Expected properties |
| --- | --- | --- |
| [Explicit checkout](../examples/checkout.yaml) | Smallest integration target | 3 services, 2 service edges, 3 public routes |
| [Chain](../examples/chain.yaml) and [star](../examples/star.yaml) | Compare the same review rules under different graphs | 5 services, 4 calls, depths of 4 and 1 |
| [Regional checkout](../examples/regional-checkout.yaml) | Vary the placement of 16 warehouses | 14, 22, or 30 services with 4 calls per successful order |
| [Large graph construction](architecture/03-topology-generator.md#a-reproducible-300-service-construction) | Demonstrate bounded paths across many services | 300 services, 600 edges, 5 services per request in the DAG case |

The counts are structural expectations. Each case has a separate purpose and scope. In particular, the minimal checkout below omits the regional delivery fee and uses a smaller product fixture.

## 1. Design objectives

The design addresses three questions.

1. Can a single specification produce multiple services that developers can edit, build, and deploy independently on Kubernetes?
2. For a request sent through the gateway, what evidence shows that the application called the intended services and performed the specified middleware operations?
3. When researchers vary the service count or dependency topology, how can they identify other experimental conditions that changed?

The design separates the **application specification**, which defines what to generate, from the **run plan**, which defines the workload and fault schedule. A **run record** captures what actually happened. This separation allows researchers to reuse one application build across multiple control and fault injection runs.

## 2. System architecture and scope

```mermaid
flowchart LR
  subgraph Build["Generation"]
    Spec["Application specification"] --> Check["Structural and semantic validation"]
    Check --> Plan["Services, operations, and call graph"]
    Plan --> Emit["Generate code and configuration"]
    Emit --> Bundle["Standalone application directory"]
  end
  subgraph Run["Execution"]
    Bundle --> Deploy["Build images and deploy to Kubernetes"]
    Clients["Integration tests and load generator"] --> GW["API gateway"]
    Deploy -.->|"Deploy"| GW
    Deploy -.->|"Deploy"| App["Application services and middleware"]
    GW --> App
    GW --> Data["Metrics, logs, and traces"]
    App --> Data
  end
  Plan --> Verify["Compare expected and observed behavior"]
  Data --> Verify
  Clients --> Verify
```

| Component | Responsibilities | Scope |
| --- | --- | --- |
| Generator | Validate the specification, expand the topology, and generate code, gateway configuration, manifests, and tests | Requires no cluster access and can exit once generation finishes |
| Generated application | Handle requests, make network calls, read and write data, and emit telemetry | Includes its own dependency and build files and runs independently of the generator |
| Benchmark framework | Deploy the application, prepare data, control traffic, inject and remove faults, and collect and archive results | Can evolve independently. The application gateway exposes no fault injection controls. |
| Evaluation software | Measure anomaly detection and fault localization performance from the collected data | Operates outside the application request path |

**Service count** includes only distinct application services. A service with three replicas counts as one service. The run record also reports the actual Pod count and lists the gateway, middleware, telemetry components, and load generator separately.

The service call graph contains only edges between application services. The framework records gateway routes and middleware dependencies separately and retains both in the full traces.

## 3. Minimal checkout application

The [checkout specification](../examples/checkout.yaml) defines three Python services built with FastAPI, one PostgreSQL instance, and one Redis instance. The `orders`, `catalog`, and `inventory` services each own a table and have separate access privileges.

The first release checks stock and records orders. Inventory deductions, payments, and cross-service transactions are outside its scope. This limits the number of writes and makes failure paths easier to verify.

```mermaid
sequenceDiagram
    participant T as API client
    participant G as API gateway
    participant O as orders
    participant C as catalog
    participant I as inventory
    participant R as Redis
    participant D as PostgreSQL
    T->>G: POST /api/orders
    G->>O: POST /api/orders
    par Look up the price
        O->>C: lookup(sku)
        C->>R: GET checkout-demo:products:P01
        opt Cache miss
            C->>D: SELECT products
            C->>R: SET + TTL
        end
        C-->>O: unitCents
    and Check stock
        O->>I: check(sku, quantity)
        I->>D: SELECT stock
        I-->>O: available
    end
    alt Sufficient stock
        O->>D: INSERT orders
        O-->>G: 201 and the stored order
    else Insufficient stock
        O-->>G: 409 OUT_OF_STOCK
    end
    G-->>T: HTTP status and JSON body
```

### Gateway and API contracts

The first release will use **Envoy Proxy** as a standalone API gateway. The generator will produce a Kubernetes Deployment, a Service, and a ConfigMap containing the static `envoy.yaml` configuration. This design requires no Envoy Gateway controller or service mesh.

The gateway is the sole entry point for external application traffic. It matches the HTTP method and path against the declared routes, then forwards the original path and request body to the target FastAPI handler. Each path variable matches one complete segment. Unknown paths return HTTP 404.

The gateway manages timeouts, request IDs, access logs, and trace context propagation. Application services implement the business rules.

The optional `gateway.type` field selects the gateway implementation. It defaults to `envoy`, the only supported value in the first release. The generator will reject unsupported values during validation. Each gateway renderer will translate the same `gateway.routes` entries into its own configuration and deployment files. Future renderers must pass the same routing and trace propagation tests without changes to the application services.

| External endpoint | Target operation | Request and response |
| --- | --- | --- |
| `POST /api/orders` | `orders.create` | Accepts an order ID, product identifier (SKU), and quantity. Returns 201 and the stored order on success. |
| `GET /api/orders/{id}` | `orders.get` | Returns 200 and the order, or 404 if the order does not exist. |
| `GET /api/products/{sku}` | `catalog.lookup` | Returns 200 with the SKU and unit price, or 404 if the product does not exist. |

The following request creates an order for two units of product `P01`. All monetary amounts are expressed in whole cents.

```http
POST /api/orders HTTP/1.1
Content-Type: application/json

{"id":"A01","sku":"P01","quantity":2}
```

On success, the service returns HTTP 201 with the stored order.

```json
{"id":"A01","sku":"P01","quantity":2,"unitCents":2500}
```

### Request handling and deployment

- **Routing.** External GET requests supply inputs through path parameters. POST requests use JSON bodies. Internal calls use `POST /internal/v1/{operation}` and address services by their Kubernetes Service names. For example, `orders` calls `http://catalog:8000/internal/v1/lookup`. External and internal handlers share the same business function. The gateway excludes internal routes, health probes, and metrics endpoints.
- **Validation and errors.** Order IDs and SKUs must be nonempty, and quantities must be positive integers. Invalid inputs return 422. Duplicate order IDs and insufficient stock both return 409 with distinct, stable error codes such as `{"code":"OUT_OF_STOCK"}`. A failed connection to a dependency returns 502, and a timeout returns 504. The service must obtain successful results from both dependencies before inserting an order.
- **Deadlines and retries.** Retries are disabled by default to avoid extra calls and duplicate writes. The request has a total time budget of `timeoutMs`. Each downstream call inherits the remaining budget, and the gateway allows additional time for transport. A parallel group waits for all branches to finish or for the deadline to expire. If multiple branches fail, their order in the specification determines which error to report. After a write timeout, clients can query the order ID to check whether the write succeeded.
- **Deployment and access.** Each service has its own process entry point and container image. Internal services use ClusterIP. Test clients access the application through the gateway. Network policies derived from the topology restrict sources and ports while allowing health probes, DNS, and telemetry traffic. By default, the experimental gateway is accessible from within the cluster or through port forwarding.

## 4. From specification to source code

### Two ways to specify an application

An application specification uses either `services` or `topology`. Both forms share the same validation and generation process.

**Explicit mode** uses `services`. The number of entries determines the service count. Each operation declares its inputs, an ordered sequence of steps, and a result. The generator derives dependencies from `call` steps and middleware operations, so authors do not need to maintain a separate edge list. Individual services can override the default language and replica count. The first release accepts only `python-fastapi` as the implementation option.

**Topology mode** uses `topology`. Authors choose a workflow preset, service count, call pattern, and business parameters. The generator expands these settings into an editable explicit specification and applies the same validator used for handwritten specifications. Authors can edit the expanded specification to adjust individual services. Section 5 describes the first preset.

| Specification element | Generated behavior | Validation before generation |
| --- | --- | --- |
| `input`, `result` | Pydantic request and response models and OpenAPI contracts | Check declared fields and types. Infer result types from expressions. |
| `call`, `args`, `as` | A typed asynchronous HTTP client that binds the response to a local name | Check that the target exists, arguments match its parameters, and aliases are unique. |
| `parallel` | Independent calls execute concurrently. Their results become available when the group completes. | Each branch can read only variables defined before the group. |
| `require` | A failed condition stops execution and returns the specified error. | The condition must be Boolean and the error code must have an explicit mapping. |
| `selectOne`, `insert` | Parameterized SQL, connection pool access, and transaction boundaries | Verify table ownership, primary keys, column names, and field types. |
| `cachedSelect` | Read from Redis. On a miss, query the database and cache the result with a time to live (TTL). | Verify the cache type, a positive TTL, and a key prefix containing the application and table names. |
| `tables` | Table creation scripts, primary key constraints, seed data, and service-specific access privileges | Verify that primary keys exist and seed rows conform to the schema and satisfy uniqueness constraints. |

The generated HTTP handler sets the route's `successStatus`, which defaults to 200. Test cases identify calls as `caller.operation->callee.operation` in `calls`. Entries in `operations` follow the format `service.tableOrCacheType.action`. For example, in `orders.orders.insert`, the first `orders` identifies the service and the second identifies the table. A cache hit or miss records the outcome of an actual Redis GET.

Field expressions support references and predefined operators such as `gte`, `between`, `oneOf`, and `and`. A workflow preset can supply input constraints and error mappings, which become part of the expanded specification. The generator does not execute arbitrary Python, SQL, or template code supplied in a specification. It renders ordinary Python source files so developers can edit routes, business functions, and data access code directly.

### Generation process

1. Parse YAML using a safe loader. Use Pydantic to validate versions, enumerated values, names, and numeric ranges. Reject duplicate keys and unknown fields.
2. Expand defaults and presets. Build a symbol table for operations, resolve calls and arguments, and check that gateway routes are unique and unambiguous. Every business operation must be reachable from at least one gateway route.
3. Build the operation graph, the service call graph, and the list of middleware operations separately. The first release supports synchronous calls in acyclic service graphs. Report errors at the exact configuration path. For example, `services.orders.operations.create.steps[0].parallel[1].call` could refer to an unknown operation.
4. Infer output types in dependency order. Create a common intermediate representation containing services, APIs, steps, tables, deployment parameters, and stable operation identifiers. Use it to generate all artifacts.
5. Check template support before generation. After generation, verify that modules can be imported, OpenAPI contracts agree with gateway routes, and manifest references resolve. Write to a new directory and refuse to overwrite existing projects by default. Save the normalized specification, generator and template versions, and file digests. Record timestamps and other run metadata separately.

The proposed implementation uses Python, Pydantic, and Jinja2. Graph validation can use the Python standard library or NetworkX. Generated services use FastAPI, the HTTPX asynchronous client, and asynchronous PostgreSQL and Redis drivers. Supporting another language will require a new renderer that passes the same HTTP contract and behavior tests.

## 5. Controlled comparison of dependency topologies

The [chain specification](../examples/chain.yaml) and [star specification](../examples/star.yaml) differ only in `topology.kind`. Both expose `POST /api/orders/review` and check the same order for quantity, unit price, shipping region, and payment method, in that order. This preset isolates the topology comparison from the database writes in the checkout application.

| Property | Chain | Star |
| --- | --- | --- |
| Application services | 5 | 5 |
| Call pattern | review → check-01 → check-02 → check-03 → check-04 | review calls check-01, check-02, check-03, and check-04 directly, in sequence |
| Internal calls per request | 4 | 4 |
| Longest path between services | 4 edges | 1 edge |
| Scheduling | Sequential | Sequential. Parallel execution would be a separate experiment. |

### Expected behavior

Both topologies should return `200 {"approved":true}` for the following order.

```json
{"quantity":2,"unitCents":2500,"region":"TH","method":"card"}
```

Changing the quantity to 11 should produce `200 {"approved":false}` in both applications. The endpoint returns a review decision without creating an order.

Every internal call carries the same order and returns a single Boolean result. In the chain, each service combines its result with the downstream result. In the star, the entry service combines all results. All checks must run even when an earlier rule rejects the order. The framework records technical failures separately from business decisions.

### Varying the service count

For *M* rules and *N* services, the preset requires `2 ≤ N ≤ M + 1`. One service handles incoming requests. The generator divides the rules into contiguous groups across the remaining *N* − 1 services, preserving their order. It distributes any remainder by assigning one extra rule to each of the first few services.

With four rules and three services, each of the two checking services evaluates two rules. The total number of rules stays constant. Larger experiments require enough rules for the largest application in the comparison. All configurations must reuse the same rules. Unreachable placeholder services are excluded.

Record hardware, resource limits, replica counts, image digests, request sequence, traffic rate, timeouts, and sampling rate. Report entry-point throughput, per-service traffic, and observed internal request counts separately. In the star topology, the entry service makes more outbound calls. Changing the service count can also change communication volume. The analysis should account for both effects.

## 6. Generator API and output

The proposed generator exposes a dedicated FastAPI management API. Clients submit a JSON specification. Local tools can load equivalent YAML through the same Python library. The management API and the generated application's business API have independent lifecycles.

| Management endpoint | Behavior |
| --- | --- |
| `POST /v1/validate` | Returns service and route counts and any warnings. Invalid input returns 422 with the relevant field paths. |
| `POST /v1/plan` | Returns the expanded specification, expected call edges, middleware operations, and gateway routes for review. |
| `POST /v1/generate` | Revalidates the specification and returns a ZIP archive containing source code and deployment files. |

Generation requests accept only supported configuration options. Clients cannot specify output paths on the host. The server uses isolated temporary directories and limits application size, nesting depth, and output volume. A separate experiment workflow handles image builds and cluster deployment.

The proposed archive for `checkout-demo` has the following structure.

```text
checkout-demo/
  spec/                 # Original and expanded specifications, expected graph, versions
  services/
    orders/             # app/ contains routes, models, business logic, clients, data access, telemetry
    catalog/            # Each service has its own Dockerfile, dependency lockfile, and tests
    inventory/
  gateway/envoy.yaml    # Routes, upstream services, timeouts, and tracing
  contracts/            # External OpenAPI contract and internal service contracts
  database/             # Table definitions, privileges, and seed data
  deploy/k8s/           # Base manifests, network policies, configuration, and environment overrides
  telemetry/            # Collection settings and resource attribute mappings
  tests/                # pytest API cases, expected calls, and data assertions
  workloads/            # Load scripts and datasets derived from the external API
  README.md             # Independent build, deployment, verification, and cleanup instructions
```

For each application service and the gateway, the Kubernetes manifests include a Deployment, a Service, readiness and liveness probes, and resource requests and limits. The manifests also define the experimental database, cache, and initialization Job. Passwords are supplied through Kubernetes Secret references. Deployment parameters specify the image registry, namespace, and resource budget so that researchers can deploy the same artifacts in different environments.

## 7. Acceptance criteria and experimental data

### Verifying application behavior

The [handwritten acceptance cases](../examples/checkout-test.yaml) provide an independent reference for the generated tests. They can reveal a shared error if the generator and its tests both interpret the specification incorrectly.

| Case | Required evidence | Example failure |
| --- | --- | --- |
| Create an order with a cold cache | Both downstream calls complete. The catalog service reads the product from the database and populates Redis. The inventory service reads stock. The order is inserted exactly once. | The endpoint returns 201 without inserting a row, or either downstream call is missing. |
| Retrieve the order | A lookup by primary key `A01` returns the stored order. | The service returns a hardcoded object or queries the wrong key. |
| Look up a product with a warm cache | Redis returns the product before the TTL expires. No product database query occurs. | The service still queries the database after a cache hit. |
| Reject an order for insufficient stock | Both branches complete. The request for `A02` returns 409 and no row exists for `A02`. | The service writes the order before returning an error. |

Run the cases sequentially. The first three share an isolated environment. Reset the test data before the final case. Limit cleanup to the database and cache namespace assigned to the current test. Verify writes through a separate read-only database connection as well as through traces. Inspect the actual cache keys, values, and TTLs. Generate additional cases for invalid inputs, unknown paths, denied access to internal routes, and downstream timeouts.

### Evaluating the evidence

1. **Reconstruct calls.** Capture all traces during validation. Use the request ID returned to the client to find the trace ID in the gateway logs. Allow a bounded interval for telemetry export. Reconstruct calls from parent–child relationships between client and server spans. Count each matched pair once.
2. **Check each request.** Compare expected and observed operations, call counts, and middleware actions. Parallel branches can finish in either order, but both must finish before the order is written. Extra calls, duplicate writes, or missing evidence prevent a pass. Report incomplete telemetry separately from incorrect application behavior.
3. **Measure coverage.** Report gateway route coverage, inter-service edge coverage, and middleware operation coverage separately. For each measure, divide the number of distinct declared items observed by the total number declared in the specification. Mark a measure as inapplicable when its denominator is zero. The first release requires full coverage of the reference example and passing response and state assertions for every request. Measure coverage again during the workload runs.
4. **Preserve graph provenance.** Save the expected graph from the specification, the observed validation graph, and the graphs reconstructed for each time window of the experimental workload. The experiment protocol must identify which graph is used for training or online evaluation. Only graphs reconstructed from observations qualify as measured runtime graphs.

### Control and fault injection runs

The [example run plan](../examples/checkout-run.yaml) defines two runs of 210 seconds each. Generate a request schedule once with a fixed seed and replay it in both runs. At 10 scheduled requests per second, each run contains 2,100 requests. Report the 300 warm-up requests separately. The `weight` field controls the relative probability of selecting a route, and `{sequence}` denotes the request number within the run.

Restore the same initial state in an isolated environment before each run. In the second run, introduce a delay on response traffic from one `inventory` Pod to the `orders` service from 90 to 150 seconds after the start of the run. The example request rate and delay require calibration. Ground-truth labels use the verified interval during which the fault was active.

This experiment examines how latency propagates along the inventory request path. Repeated requests for a single SKU should produce mostly cache hits. A study of database load would require a separate workload with multiple SKUs and a controlled cache hit rate. Report the observed hit rate for that workload.

### Telemetry and ground-truth labels

- **Metrics.** Collect request counts, error counts, latency histograms, and per-Pod CPU and memory usage. Use stable service names, route templates, and status classes as metric labels. Exclude request IDs, order IDs, and trace IDs.
- **Logs and traces.** Emit structured JSON logs, instrument services with OpenTelemetry, and propagate W3C Trace Context. Record spans for the gateway, HTTP clients and servers, database operations, and cache operations. Distinguish cache hits from misses. Align metrics, logs, and traces by UTC timestamp, cluster, namespace, service name, and Pod UID.
- **Run procedure.** Wait for deployment readiness, run acceptance tests, reset the environment, warm up the application, measure the baseline, apply the fault, observe recovery, and archive the results. The control run follows the same schedule and duration without fault injection. Hold the request arrival rate, seed, route mix, initial cache state, and order ID sequence constant. Check the actual request rate and number of dropped requests. Mark validation and warm-up data separately.
- **Ground truth.** Associate each run ID with the application specification digest and image digests. Store the initiating service, target Pod name and UID, fault type, scheduled times, observed onset and recovery times, and verification evidence in a separate fault record. Exclude unverified injections from the set of valid fault cases. Track identity changes when Kubernetes replaces a Pod. Keep labels out of model inputs and application responses.
- **Fault scope.** Begin with network delay on one inventory Pod and observe its effects on the order service and gateway. Later experiments can cover resource contention, service termination, runtime exceptions, and storage faults. Restrict fault injection tools to the isolated experiment namespace and remove all injected faults on exit.

## 8. Proposed milestones

| Milestone | Completion criteria |
| --- | --- |
| M1 — Executable checkout application | Use the generator API to produce three FastAPI services, a gateway, a database, a cache, Kubernetes manifests, telemetry instrumentation, and API tests. Deploy in a clean environment and pass all four handwritten cases and the generated tests. |
| M2 — Topology generation | Implement chain, star, tree, layered DAG, random DAG, and custom graphs. Test constraints and incompatible inputs for each. Compare the same review rules with three and five services. |
| M3 — Hybrid planning | Generate the regional checkout variants with 14, 22, and 30 services. Verify the fixed dataset, business responses, call counts, and actual coverage. |
| M4 — Benchmark integration | Run paired control and fault injection experiments. Export aligned telemetry and separate ground-truth labels. Report feasibility and measured results for larger applications up to the 300-service target. |
| Future extensions | Additional languages and gateways, asynchronous messaging, experiment matrix management, and browser workflows. Message-based workflows require correlation IDs, delivery policies, and bounded completion checks. |
