import re

import yaml


def envoy(m):
    def address(host, port):
        return {"socket_address": {"address": host, "port_value": port}}

    def cluster(name, port):
        return {
            "name": name,
            "type": "STRICT_DNS",
            "connect_timeout": "1s",
            "load_assignment": {
                "cluster_name": name,
                "endpoints": [
                    {"lb_endpoints": [{"endpoint": {"address": address(name, port)}}]}
                ],
            },
        }

    hosts = sorted({r.target.split(".")[0] for r in m.routes})
    clusters = [cluster(h, 8000) for h in hosts] + [
        dict(
            cluster("jaeger", 4317),
            typed_extension_protocol_options={
                "envoy.extensions.upstreams.http.v3.HttpProtocolOptions": {
                    "@type": "type.googleapis.com/envoy.extensions.upstreams.http.v3.HttpProtocolOptions",
                    "explicit_http_config": {"http2_protocol_options": {}},
                }
            },
        )
    ]
    routes = []
    for r in m.routes:
        regex = re.sub(r"\{[a-zA-Z0-9_]+\}", "[^/]+", r.path)
        match = {
            "safe_regex": {"regex": regex},
            "headers": [{"name": ":method", "string_match": {"exact": r.method}}],
        }
        routes.append(
            {
                "match": match,
                "route": {
                    "cluster": r.target.split(".")[0],
                    "timeout": f"{(m.s.defaults.timeoutMs + 500) / 1000:.3f}s",
                },
            }
        )
    routes.append({"match": {"prefix": "/"}, "direct_response": {"status": 404}})

    def config(type_name, **kwargs):
        return {
            "@type": "type.googleapis.com/envoy."
            + ("" if type_name.startswith("config.") else "extensions.")
            + type_name,
            **kwargs,
        }

    tracing = config(
        "config.trace.v3.OpenTelemetryConfig",
        service_name="gateway",
        grpc_service={"envoy_grpc": {"cluster_name": "jaeger"}},
    )
    log = config(
        "access_loggers.stream.v3.StdoutAccessLog",
        log_format={
            "json_format": {
                "path": "%REQ(:PATH)%",
                "status": "%RESPONSE_CODE%",
                "request_id": "%REQ(X-REQUEST-ID)%",
                "trace_id": "%RESP(X-BENCH-TRACE-ID)%",
                "duration_ms": "%DURATION%",
            }
        },
    )
    manager = config(
        "filters.network.http_connection_manager.v3.HttpConnectionManager",
        stat_prefix="gateway",
        generate_request_id=True,
        always_set_request_id_in_response=True,
        tracing={
            "provider": {"name": "envoy.tracers.opentelemetry", "typed_config": tracing}
        },
        access_log=[{"name": "envoy.access_loggers.stdout", "typed_config": log}],
        route_config={
            "name": "api",
            "virtual_hosts": [{"name": "api", "domains": ["*"], "routes": routes}],
        },
        http_filters=[
            {
                "name": "envoy.filters.http.router",
                "typed_config": config("filters.http.router.v3.Router"),
            }
        ],
    )
    listener = {
        "name": "http",
        "address": address("0.0.0.0", 8080),
        "filter_chains": [
            {
                "filters": [
                    {
                        "name": "envoy.filters.network.http_connection_manager",
                        "typed_config": manager,
                    }
                ]
            }
        ],
    }
    return yaml.safe_dump(
        {"static_resources": {"listeners": [listener], "clusters": clusters}},
        sort_keys=False,
    )
