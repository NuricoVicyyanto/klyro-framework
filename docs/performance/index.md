# Performance

Klyro performance work is evidence-based. Benchmarks are local, reproducible, and
reported with environment details; no cross-framework superiority claim is made.

## Benchmark suite

```bash
uv run python benchmarks/run.py --iterations 2000
uv run klyro benchmark --iterations 2000 --output benchmarks/results/latest.json
uv run klyro benchmark --iterations 2000 --compare benchmarks/results/v0.9.0.json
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
| router.static | 618,047 | 0.001 | 0.002 | 0.002 |
| router.dynamic | 30,018 | 0.033 | 0.037 | 0.054 |
| di.instance | 1,485,774 | 0.001 | 0.001 | 0.001 |
| http.static | 23,453 | 0.041 | 0.050 | 0.075 |
| http.dynamic | 16,144 | 0.059 | 0.073 | 0.106 |
| cache.memory | 48,786 | 0.022 | 0.026 | 0.035 |
| queue.memory | 32,114 | 0.030 | 0.035 | 0.053 |
| database.sqlite | 579 | 1.605 | 2.442 | 2.782 |
| template.render | 1,029 | 0.885 | 1.523 | 1.956 |

These numbers are not portable performance guarantees. CPU, Python build,
antivirus, filesystem, and concurrent load materially affect results. Repeated
runs on the same machine vary; compare medians and ratios rather than a single
absolute run.

## Optimization decision

The router used a linear scan for every request. A static-route index was added
with registration-order preservation for dynamic/static conflicts. In local
pre/post runs, static router matching improved from approximately **47,000 ops/s**
to roughly **620,000–656,000 ops/s**; ASGI static requests improved modestly from
about **20,700** to **23,400 ops/s**. The baseline and comparison files are stored
in `benchmarks/results/`.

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
