"""Background job example with the in-memory queue."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from klyro import Application, Container, JSONResponse, Request
from klyro_infrastructure import (
    InMemoryQueue,
    Job,
    JobContext,
    JobRegistry,
    QueueConfig,
    QueueManager,
)

PROCESSED: list[str] = []


@dataclass(slots=True)
class RecordEvent(Job):
    name: str

    async def handle(self, context: JobContext) -> None:
        PROCESSED.append(self.name)


config = QueueConfig(driver="memory", poll_interval=0.001)
registry = JobRegistry()
registry.register(RecordEvent)
manager = QueueManager(
    config,
    InMemoryQueue(config),
    registry=registry,
    container=Container(),
)
app = Application()


@app.post("/jobs")
async def dispatch_job(request: Request) -> JSONResponse:
    payload: Any = request.json()
    job_id = await manager.dispatch(RecordEvent(name=str(payload.get("name", "event"))))
    return JSONResponse({"id": job_id})


@app.post("/jobs/run")
async def run_job() -> JSONResponse:
    before = len(PROCESSED)
    await manager.work(once=True)
    return JSONResponse({"processed": len(PROCESSED) - before})


@app.get("/jobs")
async def list_jobs() -> JSONResponse:
    return JSONResponse({"processed": PROCESSED, "pending": await manager.size()})
