# Events

Events decouple application modules without introducing global state.

```python
from dataclasses import dataclass

from klyro_infrastructure import Event, EventDispatcher


@dataclass(frozen=True, slots=True)
class UserRegistered(Event):
    user_id: str


dispatcher = EventDispatcher()
dispatcher.register(UserRegistered, send_welcome_email)
await dispatcher.dispatch(UserRegistered(user_id="1"))
```

Listeners may be sync or async, ordered by priority, discovered from packages, or
queued through the queue backend. Queued listeners require an `EventDispatcher`
with a queue and serialize the event payload; live objects never cross the queue
boundary.

## Subscribers

Implement `Subscriber.subscribe(dispatcher)` to group listeners. Use
`discover_listeners`/`discover_subscribers` for deterministic package discovery.

## Errors

Listener failures are collected. Set `raise_errors=True` to raise `EventError`
after all listeners run; otherwise use the configured error handler/log.

See [Infrastructure](../infrastructure/index.md).
