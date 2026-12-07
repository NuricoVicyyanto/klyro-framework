# Scheduling

Schedules run recurring tasks with APScheduler triggers and overlap prevention.

```python
from klyro_infrastructure import ScheduleRegistry


def register_schedules(schedules: ScheduleRegistry) -> None:
    schedules.interval("cleanup", cleanup, seconds=300)
    schedules.daily("digest", send_digest, hour=8, minute=0)
    schedules.weekly("report", send_report, day_of_week="mon", hour=9)
```

```bash
klyro schedule:run
klyro schedule:list
```

## Coordination

- Tasks run with `max_instances=1` and coalescing.
- Failures are logged/reported without stopping other tasks.
- Run exactly one scheduler process per schedule set unless the Redis lock is used.
- Set `scheduler.lock_driver=redis` and `scheduler.redis_url` for shared locking.

## Timezones

Triggers use the configured scheduler timezone (default `UTC`) unless a task
specifies another timezone.

Scheduling is in-memory/APScheduler-based; Redis locks are optional and not
live-certified without a Redis service. See
[Infrastructure](../infrastructure/index.md).
