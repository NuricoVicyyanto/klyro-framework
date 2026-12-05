from __future__ import annotations

from klyro import ApplicationError

__all__ = [
    "CacheError",
    "CacheSerializationError",
    "InfrastructureError",
    "JobError",
    "JobNotFoundError",
    "JobTimeoutError",
    "PathSecurityError",
    "QueueError",
    "SchedulerError",
    "StorageError",
    "UploadTooLargeError",
]


class InfrastructureError(ApplicationError):
    """Base class for infrastructure failures."""


class CacheError(InfrastructureError):
    """Raised for cache driver or operation failures."""


class CacheSerializationError(CacheError):
    """Raised when a cache value cannot be safely serialized."""


class QueueError(InfrastructureError):
    """Raised for queue backend or dispatch failures."""


class JobError(InfrastructureError):
    """Raised when a job cannot be resolved or executed."""


class JobTimeoutError(JobError):
    """Raised when a job exceeds its configured timeout."""


class JobNotFoundError(JobError):
    """Raised when a job identifier cannot be found."""


class StorageError(InfrastructureError):
    """Raised for storage backend failures."""


class PathSecurityError(StorageError):
    """Raised when a storage path escapes its configured root."""


class UploadTooLargeError(StorageError):
    """Raised when an upload exceeds the configured byte limit."""


class SchedulerError(InfrastructureError):
    """Raised for scheduler configuration or execution failures."""
