# Background Jobs

In-memory queue dispatch and worker execution.

## Run

```bash
uv run uvicorn examples.background_jobs.app:app --reload
```

```bash
curl -X POST http://127.0.0.1:8000/jobs -H "Content-Type: application/json" -d '{"name":"welcome-email"}'
curl -X POST http://127.0.0.1:8000/jobs/run
curl http://127.0.0.1:8000/jobs
```

## Test

```bash
uv run pytest tests/integration/test_examples.py -q
```

## What it shows

- Dataclass `Job` with a JSON-serializable payload.
- `JobRegistry` registration.
- `QueueManager.dispatch()` and `work(once=True)`.
- Queue size inspection.

The in-memory queue is process-local. Use the Redis/arq backend for jobs shared
between web and worker processes. Job handlers should be idempotent because
delivery is at-least-once.
