from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from klyro import Config
from klyro_infrastructure.exceptions import InfrastructureError


def _namespace(config: Config, name: str) -> dict[str, Any]:
    if name not in config:
        return {}
    try:
        return config.namespace(name).to_dict()
    except Exception as exc:
        raise InfrastructureError(f"Invalid {name} configuration namespace") from exc


def _validation_error(namespace: str, exc: ValidationError) -> InfrastructureError:
    details = "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
        for error in exc.errors(include_url=False)
    )
    return InfrastructureError(f"Invalid {namespace} configuration: {details}")


def _coerce_bool(value: Any) -> Any:
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "on"}:
            return True
        if lowered in {"0", "false", "no", "off"}:
            return False
    return value


class CacheStoreConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    driver: str = "memory"
    prefix: str = "klyro"
    default_ttl: float | None = Field(default=300, gt=0)
    url: str | None = None

    @field_validator("driver")
    @classmethod
    def driver_lower(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"memory", "redis", "null"}:
            raise ValueError("cache driver must be memory, redis, or null")
        return normalized


class CacheConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    default: str = "default"
    prefix: str = "klyro"
    fallback: str | None = None
    stores: dict[str, CacheStoreConfig]

    @classmethod
    def from_config(cls, config: Config) -> CacheConfig:
        raw = _namespace(config, "cache")
        return cls.from_mapping(raw)

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> CacheConfig:
        try:
            raw = dict(values)
            if "stores" in raw:
                stores = {
                    name: CacheStoreConfig.model_validate(value)
                    for name, value in dict(raw["stores"]).items()
                }
                default = str(raw.get("default") or "default")
                prefix = str(raw.get("prefix", "klyro"))
                fallback = str(raw["fallback"]) if raw.get("fallback") else None
            else:
                driver = str(raw.get("driver", "memory")).lower()
                store = {
                    "driver": driver,
                    "prefix": raw.get("prefix", "klyro"),
                    "default_ttl": raw.get("default_ttl", 300),
                    "url": raw.get("url"),
                }
                stores = {"default": CacheStoreConfig.model_validate(store)}
                default = "default"
                prefix = str(raw.get("prefix", "klyro"))
                fallback = str(raw["fallback"]) if raw.get("fallback") else None
            if not stores:
                raise ValueError("at least one cache store is required")
            return cls(
                default=default,
                prefix=prefix,
                fallback=fallback,
                stores=stores,
            )
        except ValidationError as exc:
            raise _validation_error("cache", exc) from exc
        except (TypeError, ValueError) as exc:
            raise InfrastructureError(f"Invalid cache configuration: {exc}") from exc


class QueueConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    driver: str = "memory"
    queue: str = "default"
    url: str | None = None
    max_attempts: int = Field(default=3, ge=1)
    retry_delay: float = Field(default=5, ge=0)
    job_timeout: float = Field(default=300, gt=0)
    poll_interval: float = Field(default=0.1, gt=0)
    worker_concurrency: int = Field(default=1, ge=1, le=256)
    max_queue_size: int | None = Field(default=None, ge=1)
    retry_backoff: bool = True
    retry_max_delay: float = Field(default=300, ge=0)
    retry_jitter: float = Field(default=0.1, ge=0, le=1)
    idempotency_ttl: float = Field(default=86400, gt=0)

    @field_validator("retry_backoff", mode="before")
    @classmethod
    def coerce_bool(cls, value: Any) -> Any:
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"1", "true", "yes", "on"}:
                return True
            if lowered in {"0", "false", "no", "off", ""}:
                return False
        return value

    @field_validator("driver")
    @classmethod
    def driver_lower(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"memory", "redis"}:
            raise ValueError("queue driver must be memory or redis")
        return normalized

    @classmethod
    def from_config(cls, config: Config) -> QueueConfig:
        raw = _namespace(config, "queue")
        try:
            return cls.model_validate(raw)
        except ValidationError as exc:
            raise _validation_error("queue", exc) from exc


class StorageDiskConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    driver: str = "local"
    root: str = "storage/app"
    public_base_url: str | None = None
    bucket: str | None = None
    region: str | None = None
    endpoint_url: str | None = None
    access_key: str | None = None
    secret_key: str | None = None
    upload_limit: int = Field(default=20 * 1024 * 1024, gt=0)

    @field_validator("driver")
    @classmethod
    def driver_lower(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"local", "s3"}:
            raise ValueError("storage driver must be local or s3")
        return normalized


class StorageConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    default: str = "local"
    disks: dict[str, StorageDiskConfig]

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> StorageConfig:
        return cls.from_config(Config({"storage": dict(values)}))

    @classmethod
    def from_config(cls, config: Config) -> StorageConfig:
        raw = _namespace(config, "storage")
        try:
            if "disks" in raw:
                disks = {
                    name: StorageDiskConfig.model_validate(value)
                    for name, value in dict(raw["disks"]).items()
                }
                default = str(raw.get("default", "local"))
            else:
                disks = {"local": StorageDiskConfig.model_validate(raw or {})}
                default = "local"
            return cls(default=default, disks=disks)
        except ValidationError as exc:
            raise _validation_error("storage", exc) from exc
        except (TypeError, ValueError) as exc:
            raise InfrastructureError(f"Invalid storage configuration: {exc}") from exc


class SchedulerConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    timezone: str = "UTC"
    lock_driver: str = "memory"
    redis_url: str | None = None
    lock_timeout: float = Field(default=3600, gt=0)

    @field_validator("lock_driver")
    @classmethod
    def lock_lower(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"memory", "redis"}:
            raise ValueError("scheduler lock driver must be memory or redis")
        return normalized

    @classmethod
    def from_config(cls, config: Config) -> SchedulerConfig:
        raw = _namespace(config, "scheduler")
        try:
            return cls.model_validate(raw)
        except ValidationError as exc:
            raise _validation_error("scheduler", exc) from exc


class ObservabilityConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    json_logging: bool = True
    log_level: str = "INFO"
    metrics_enabled: bool = True
    tracing_enabled: bool = False
    service_name: str = "klyro-app"
    health_on_startup: bool = False
    request_middleware: bool = True

    @field_validator(
        "json_logging",
        "metrics_enabled",
        "tracing_enabled",
        "health_on_startup",
        "request_middleware",
        mode="before",
    )
    @classmethod
    def parse_bool(cls, value: Any) -> Any:
        return _coerce_bool(value)

    @classmethod
    def from_config(cls, config: Config) -> ObservabilityConfig:
        raw = _namespace(config, "observability")
        try:
            return cls.model_validate(raw)
        except ValidationError as exc:
            raise _validation_error("observability", exc) from exc
