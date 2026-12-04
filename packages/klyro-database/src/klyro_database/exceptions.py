from __future__ import annotations

from klyro import ApplicationError

__all__ = [
    "ConstraintError",
    "DatabaseConfigurationError",
    "DatabaseConnectionError",
    "DatabaseError",
    "DriverError",
    "FactoryError",
    "MigrationError",
    "MigrationSafetyError",
    "ModelError",
    "PoolExhaustedError",
    "QueryError",
    "SchemaError",
    "SeederError",
    "TransactionError",
]


class DatabaseError(ApplicationError):
    """Base class for database-layer errors."""


class DatabaseConfigurationError(DatabaseError):
    """Raised for invalid database configuration."""


class DriverError(DatabaseConfigurationError):
    """Raised for unsupported or unavailable database drivers."""


class DatabaseConnectionError(DatabaseError):
    """Raised when a connection cannot be established or used."""


class PoolExhaustedError(DatabaseConnectionError):
    """Raised when the connection pool cannot provide a connection in time."""


class TransactionError(DatabaseError):
    """Raised for invalid transaction state or nesting."""


class ModelError(DatabaseError):
    """Raised for invalid ORM model operations."""


class QueryError(DatabaseError):
    """Raised when a query cannot be built or executed."""


class ConstraintError(QueryError):
    """Raised when a database constraint rejects an operation."""


class SchemaError(DatabaseError):
    """Raised for schema mutation failures."""


class MigrationError(DatabaseError):
    """Raised for Alembic migration failures."""


class MigrationSafetyError(MigrationError):
    """Raised when a destructive migration lacks explicit approval."""


class SeederError(DatabaseError):
    """Raised for seeder discovery or execution failures."""


class FactoryError(DatabaseError):
    """Raised for invalid factory definitions or execution."""
