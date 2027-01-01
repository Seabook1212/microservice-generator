# 10 · Source code and artifact generation

[Application model](09-application-model.md) · [Next · tests and workloads](11-test-generation.md)

## Renderer contract

Each renderer declares the model versions, step kinds, protocols, and middleware it implements. The generator checks capabilities before writing files. A missing implementation produces a diagnostic naming the operation and unsupported step. It must never silently replace a database operation with a constant response.

The first service renderer uses Python, FastAPI, Pydantic, and Jinja2. Templates produce ordinary editable source files. They receive validated identifiers, typed expressions, and resolved references. They never evaluate executable input from an application specification.

```text
services/checkout/
  app/
    main.py           # Process entry point and lifespan hooks
    config.py         # Typed environment settings
    api/              # Public and internal HTTP handlers
    schemas/          # Request and response models
    services/         # Business functions, guards, and error handling
    clients/          # Fixed downstream clients and request mappings
    repositories/     # Parameterized queries for owned records
    telemetry/        # Metrics, structured logging, trace setup
  tests/
  Dockerfile
  requirements.txt
  README.md
```

Only generate required modules. A pure rule checker needs no database driver. Reuse dependency layers for images with the same locked packages. Keep each service independently buildable and runnable after generation.

## Translating the execution plan

| Step or binding | Generated implementation | Check |
| --- | --- | --- |
| Input and constraint | Typed request model and validation handler | Invalid quantity returns 422 |
| Call | Typed asynchronous HTTPX client with fixed Service name | Operation, arguments, and deadline match the plan |
| Parallel group | Concurrent calls and an explicit join | Both results exist before a dependent write |
| Conditional branch | Selection among named, predeclared callees | Unrecognized partition keys fail before dispatch |
| Cached read | Redis GET, database lookup on miss, and SET with TTL | A warm hit skips the database |
| Insert | Parameterized statement in an explicit transaction | A successful creation commits exactly once |

For the regional order, the renderer emits the predetermined region, zone, and warehouse mapping. For the three-service checkout, it emits two independent downstream calls in parallel. These are different workflow schedules.

## Other outputs

- Export one public OpenAPI document and internal contracts by service. Generate standalone Envoy Proxy routes from the public bindings. Keep the gateway renderer independent of the Python templates.
- Generate database definitions, privileges, initialization inputs, Kubernetes manifests, and telemetry configuration from the same model.
- Generate pytest cases, workload inputs, and a standalone README with build, deployment, verification, and cleanup procedures.

Validate syntax, importability in an isolated build environment, route and contract agreement, deployment references, and missing dependencies. Stage artifacts in a fresh directory and package them only after checks pass. Refuse to overwrite an edited project by default. Preserve a manifest so local edits can be distinguished from generator changes.

A future Go or Java renderer must pass the same operation, data, error, telemetry, and coverage cases. Technology comparisons also need comparable resource and workload controls.
