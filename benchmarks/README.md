# Klyro Benchmarks

Reproducible local benchmarks for Klyro components.

```bash
uv run python benchmarks/run.py --iterations 2000
uv run klyro benchmark --iterations 2000 --output benchmarks/results/latest.json
```

The suite measures router static/dynamic matching, dependency resolution, ASGI
request handling, memory cache operations, in-memory queue dispatch/execution,
SQLite ORM query execution, and optional template rendering.

Results include environment metadata, Python/package versions, throughput,
mean/p50/p95/p99 latency, duration, and optional peak memory. Store baselines in
`benchmarks/results/` and compare with:

```bash
uv run klyro benchmark --iterations 2000 --compare benchmarks/results/post-optimization.json
```

Regression comparison reports operations/second ratios below the configured
threshold. Benchmarks are environment-specific; do not compare results from
different hardware, Python versions, or load conditions as if they were equivalent.
