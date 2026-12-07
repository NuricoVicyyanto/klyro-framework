# Observability

Klyro provides structured logging, request/correlation IDs, metrics, health
checks, and optional OpenTelemetry request tracing. Sensitive values are redacted.

## Logging

```python
from klyro_infrastructure import configure_logging

configure_logging(level="INFO", json_output=True)
```

JSON logs include timestamp, level, logger, message, request/correlation IDs when
bound, and exception context. Do not log request bodies, authorization headers,
cookies, passwords, tokens, or raw SQL parameters.

## Metrics

`Metrics` supports counters, gauges, and histograms. Existing instrumentation
covers HTTP request count/duration, database pool gauges, queue depth/failed
counts, and testing profiler slow/N+1 signals.

```python
from klyro_infrastructure import DatabasePoolMetrics, QueueMetrics

DatabasePoolMetrics.collect(database_manager, metrics)
await QueueMetrics.collect(queue_manager, metrics)
```

Labels must remain low-cardinality. Do not put user IDs, emails, raw paths with
unbounded IDs, tokens, or request bodies into labels.

## Slow queries and N+1 diagnostics

`ProfilingMiddleware` records request duration, SQL statement count, slow-query
thresholds, repeated-query/N+1 signals, and optional memory usage. It can emit
`Server-Timing` headers and metrics. Profiling is opt-in and must stay disabled or
sampled in production; do not expose raw SQL parameters or request bodies in
profiling output.

See [Profiling](../testing/profiling.md).

## Tracing

`ObservabilityMiddleware` opens an `http.server.request` span with method/status
attributes. `OpenTelemetryTracer` delegates to the configured OpenTelemetry
provider. Queue/database span instrumentation is not yet complete; see the
limitations below.

```python
"observability": {
    "tracing_enabled": True,
    "service_name": "my-service",
}
```

Install the optional extra and configure an exporter in the application or
collector side:

```bash
pip install "klyro-infrastructure[otel]"
```

## OpenTelemetry Collector

A typical deployment sends OTLP to a local collector:

```yaml
receivers:
  otlp:
    protocols:
      http:
      grpc:

exporters:
  debug:
  # Add your vendor/exporter here.

service:
  pipelines:
    traces:
      receivers: [otlp]
      exporters: [debug]
    metrics:
      receivers: [otlp]
      exporters: [debug]
```

Configure sampling at the provider/exporter level. Request tracing must remain
optional and should not add expensive work when disabled.

## Health and readiness

The generated application exposes:

- `GET /health` — database health
- `GET /health/ready` — registered infrastructure readiness checks
- `GET /health/live` — process liveness

Use readiness for load-balancer routing and liveness for process supervision.
Health endpoints must not expose secrets or internal stack traces.

## Limitations

- No built-in metrics HTTP endpoint; export through the application's chosen
  OpenTelemetry/Prometheus integration.
- Database and queue tracing spans are not yet fully instrumented.
- Profiling is development-oriented and must be opt-in.
- No APM backend is included.
