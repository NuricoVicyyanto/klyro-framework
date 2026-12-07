# Performance

Klyro performance work is evidence-based. Benchmarks are local, reproducible, and
reported with environment details; no cross-framework superiority claim is made.

## Benchmark suite

```bash
uv run python benchmarks/run.py --iterations 2000
uv run klyro benchmark --iterations 2000 --output benchmarks/results/latest.json
uv run klyro benchmark --iterations 2000 --compare benchmarks/results/v1.0.0.json
```

The suite covers router static/dynamic matching, dependency resolution, ASGI
request handling, memory cache operations, in-memory queue dispatch/execution,
SQLite ORM query execution, and optional Jinja2 rendering.

Results are JSON with environment metadata, Python/package versions, throughput,
mean/p50/p95/p99 latency, and duration. See `benchmarks/README.md`.

## Current baseline

Measured locally on 2026-12-07:

- Windows 11, AMD64, Intel64 Family 6, 8 logical CPUs
- CPython 3.12.10
- 2,000 iterations per synchronous benchmark; smaller iteration counts for DB/template
- Single process, local SQLite, no external services

| Benchmark | ops/s | p50 ms | p95 ms | p99 ms |
| --- | ---: | ---: | ---: | ---: |
| router.static | 296,270 | 0.003 | 0.003 | 0.010 |
| router.dynamic | 20,259 | 0.038 | 0.082 | 0.092 |
| di.instance | 1,478,306 | 0.001 | 0.001 | 0.001 |
| http.static | 17,776 | 0.048 | 0.096 | 0.107 |
| http.dynamic | 11,881 | 0.074 | 0.138 | 0.237 |
| cache.memory | 76,093 | 0.011 | 0.021 | 0.025 |
| queue.memory | 17,868 | 0.051 | 0.112 | 0.259 |
| database.sqlite | 441 | 1.933 | 3.673 | 4.580 |
| template.render | 933 | 0.959 | 1.794 | 2.252 |

These numbers are not portable performance guarantees. CPU, Python build,
antivirus, filesystem, and concurrent load materially affect results. Repeated
runs on the same machine vary; compare medians and ratios rather than a single
absolute run.

## Optimization decision

The router used a linear scan for every request. A static-route index was added
with registration-order preservation for dynamic/static conflicts. In local
pre/post runs, static router matching improved from approximately **47,000 ops/s**
to hundreds of thousands of ops/s; repeated runs varied substantially with host
load. ASGI static requests improved modestly. The baseline and comparison files
are stored in `benchmarks/results/`. Treat absolute numbers as environment-specific
and compare same-machine ratios rather than separate runs.

Further changes should follow the same cycle: measure, profile, optimize, rerun,
and retain the machine-readable result.

## Profiling

Use the testing profiler for request/SQL/N+1 analysis and `Server-Timing`:

```python
from klyro_testing import ProfilingMiddleware

app.add_middleware(ProfilingMiddleware.from_app(app, database=database))
```

Profiling is opt-in and disabled unless debug mode or explicit configuration
enables it.
