from __future__ import annotations

import asyncio
import json
import signal
from pathlib import Path
from typing import Any

import click

from klyro import Application, ContainerError
from klyro_cli.loader import ApplicationLoadError, load_application
from klyro_infrastructure import CacheManager, QueueManager, SchedulerRunner
from klyro_infrastructure.exceptions import InfrastructureError

DEFAULT_APP = "bootstrap.app:app"

__all__ = [
    "cache_clear_command",
    "queue_failed_command",
    "queue_flush_command",
    "queue_retry_command",
    "queue_work_command",
    "schedule_list_command",
    "schedule_run_command",
]


def _load_app() -> Application:
    try:
        return load_application(DEFAULT_APP, Path.cwd())
    except ApplicationLoadError as exc:
        raise click.ClickException(str(exc)) from exc


def _resolve(app: Application, service: type[Any]) -> Any:
    try:
        return app.container.resolve(service)
    except ContainerError as exc:
        raise click.ClickException(
            "InfrastructureServiceProvider is not registered in this application"
        ) from exc


def _install_signal_handlers(stop: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError):
            continue


@click.command("cache:clear")
@click.option("--store", default=None, help="Cache store name.")
@click.option("--namespace", default=None, help="Only clear one namespace.")
def cache_clear_command(store: str | None, namespace: str | None) -> None:
    """Clear cached values."""
    app = _load_app()
    cache: CacheManager = _resolve(app, CacheManager)

    async def clear() -> int:
        await app.start()
        try:
            return await cache.store(store).clear(namespace=namespace)
        finally:
            await app.shutdown()

    try:
        removed = asyncio.run(clear())
    except Exception as exc:
        raise click.ClickException(f"Cache clear failed: {type(exc).__name__}: {exc}") from exc
    click.echo(f"Cleared {removed} cache key(s).")


@click.command("queue:work")
@click.option("--once", is_flag=True, help="Process one available job and exit.")
def queue_work_command(once: bool) -> None:
    """Run the asynchronous queue worker."""
    app = _load_app()
    manager: QueueManager = _resolve(app, QueueManager)

    async def work() -> None:
        stop = asyncio.Event()
        _install_signal_handlers(stop)
        await app.start()
        click.echo(f"Queue worker started for {manager.config.queue!r}.")
        try:
            await manager.work(once=once, stop_event=stop)
        finally:
            await app.shutdown()
        click.echo("Queue worker stopped.")

    try:
        asyncio.run(work())
    except KeyboardInterrupt:
        click.echo("Queue worker stopped.")
    except InfrastructureError as exc:
        raise click.ClickException(str(exc)) from exc


@click.command("queue:failed")
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
def queue_failed_command(as_json: bool) -> None:
    """List failed jobs."""
    app = _load_app()
    manager: QueueManager = _resolve(app, QueueManager)

    async def failed() -> tuple[Any, ...]:
        await manager.start()
        try:
            return await manager.failed()
        finally:
            await manager.close()

    try:
        jobs = asyncio.run(failed())
    except InfrastructureError as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        click.echo(
            json.dumps(
                [
                    {
                        "id": job.id,
                        "job": job.job_key,
                        "queue": job.queue,
                        "attempts": job.attempts,
                        "failed_at": job.failed_at.isoformat(),
                        "error": job.error,
                    }
                    for job in jobs
                ],
                indent=2,
            )
        )
        return
    if not jobs:
        click.echo("No failed jobs.")
        return
    for job in jobs:
        click.echo(f"{job.id}  {job.job_key}  attempts={job.attempts}  {job.failed_at.isoformat()}")
        click.echo(f"  {job.error}")


@click.command("queue:retry")
@click.argument("job_id", required=False)
@click.option("--all", "retry_all", is_flag=True, help="Retry every failed job.")
def queue_retry_command(job_id: str | None, retry_all: bool) -> None:
    """Retry one failed job or all failed jobs."""
    if job_id is None and not retry_all:
        raise click.UsageError("Provide JOB_ID or use --all")
    app = _load_app()
    manager: QueueManager = _resolve(app, QueueManager)

    async def retry() -> list[str]:
        await manager.start()
        try:
            jobs = await manager.failed()
            selected = [job.id for job in jobs] if retry_all else [job_id or ""]
            return [await manager.retry_failed(selected_id) for selected_id in selected]
        finally:
            await manager.close()

    try:
        new_ids = asyncio.run(retry())
    except InfrastructureError as exc:
        raise click.ClickException(str(exc)) from exc
    for new_id in new_ids:
        click.echo(f"Retried as job {new_id}.")


@click.command("queue:flush")
@click.option("--force", is_flag=True, help="Approve flushing failed jobs.")
def queue_flush_command(force: bool) -> None:
    """Delete all failed jobs."""
    if not force:
        click.confirm("Flush all failed jobs?", abort=True)
    app = _load_app()
    manager: QueueManager = _resolve(app, QueueManager)

    async def flush() -> int:
        await manager.start()
        try:
            return await manager.flush_failed()
        finally:
            await manager.close()

    try:
        count = asyncio.run(flush())
    except InfrastructureError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Flushed {count} failed job(s).")


@click.command("schedule:run")
def schedule_run_command() -> None:
    """Run the scheduler in the foreground without an HTTP server."""
    app = _load_app()

    async def run() -> None:
        stop = asyncio.Event()
        _install_signal_handlers(stop)
        await app.start()
        try:
            runner: SchedulerRunner = _resolve(app, SchedulerRunner)
            click.echo(f"Scheduler started with {len(runner.registry.tasks)} task(s).")
            await runner.serve(stop_event=stop)
        finally:
            await app.shutdown()

    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        click.echo("Scheduler stopped.")
    except (InfrastructureError, ContainerError) as exc:
        raise click.ClickException(str(exc)) from exc


@click.command("schedule:list")
def schedule_list_command() -> None:
    """List registered schedules and their next run times."""
    app = _load_app()
    runner: SchedulerRunner = _resolve(app, SchedulerRunner)
    if not runner.registry.tasks:
        click.echo("No schedules registered.")
        return
    click.echo("NAME                 NEXT RUN                           TRIGGER")
    for task, next_run in zip(
        runner.registry.tasks,
        (next_run for _, next_run in runner.next_runs()),
        strict=True,
    ):
        next_value = next_run.isoformat() if next_run is not None else "(not scheduled)"
        click.echo(f"{task.name:<20} {next_value:<34} {task.trigger}")
