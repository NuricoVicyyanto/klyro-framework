# Cache

`klyro-infrastructure` provides memory, Redis, null, and failover cache stores.

```python
from klyro_infrastructure import CacheConfig, CacheManager

manager = CacheManager.from_mapping(
    {
        "default": "default",
        "stores": {"default": {"driver": "memory", "default_ttl": 300}},
    }
)
await manager.start()
store = manager.store()
await store.set("user:1", {"name": "Ada"}, ttl=60)
assert await store.get("user:1") == {"name": "Ada"}
await manager.close()
```

Values are JSON-serialized. TTLs are seconds. Namespaces isolate keys.

## Redis

```python
CacheConfig.from_mapping(
    {"stores": {"default": {"driver": "redis", "url": "redis://localhost:6379/0"}}}
)
```

Install `klyro-infrastructure[redis]`. Redis is contract-tested with fakeredis but
not live-certified in this repository.

## Failover

```python
CacheConfig.from_mapping(
    {
        "default": "default",
        "fallback": "memory",
        "stores": {
            "default": {"driver": "redis", "url": "redis://localhost/0"},
            "memory": {"driver": "memory"},
        },
    }
)
```

`FailoverCache` uses the fallback only for `CacheError`. Health checks still
report each raw store.

## Lifecycle

Call `start()`/`close()` on the manager or let
`InfrastructureServiceProvider` manage it. In-memory stores are process-local.

See [Infrastructure](../infrastructure/index.md).
