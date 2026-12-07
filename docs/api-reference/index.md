# API Reference

The authoritative public surface is each package's `__all__`. Names beginning
with `_` and private modules are not public API.

This reference lists importable public symbols. See the package guides for
behavior and examples. Signatures can be inspected at runtime with
`help(symbol)` or `inspect.signature(symbol)`.

## Core entry points

| Symbol | Import | Purpose |
| --- | --- | --- |
| `Application` | `from klyro import Application` | Application kernel and ASGI callable |
| `Request`, `Response` | `from klyro import Request, Response` | HTTP boundaries |
| `JSONResponse`, `TextResponse` | `from klyro import JSONResponse, TextResponse` | Response types |
| `Container` | `from klyro import Container` | Dependency container |
| `ServiceProvider` | `from klyro import ServiceProvider` | Provider lifecycle |
| `Config` | `from klyro import Config` | Immutable dotted configuration |
| `Router` | `from klyro import Router` | Route registry and matching |
| `klyro` CLI | `klyro --help` | Project and runtime commands |

## `klyro`

Core kernel, HTTP, routing, DI, providers, configuration

| Symbol | Kind |
| --- | --- |
| `Application` | class |
| `ApplicationError` | class |
| `CircularDependencyError` | class |
| `Config` | class |
| `ConfigurationError` | class |
| `ConfigurationLoader` | class |
| `Container` | class |
| `ContainerError` | class |
| `ContainerResolutionError` | class |
| `Controller` | class |
| `ControllerError` | class |
| `Environment` | class |
| `EnvironmentProfile` | class |
| `ExceptionHandler` | _CallableGenericAlias |
| `HTTPException` | class |
| `HTTPStatus` | class |
| `Handler` | _CallableGenericAlias |
| `HandlerError` | class |
| `Headers` | class |
| `JSONResponse` | class |
| `KlyroError` | class |
| `LifecycleError` | class |
| `Lifetime` | class |
| `MethodNotAllowedError` | class |
| `Middleware` | class |
| `MiddlewareLike` | UnionType |
| `NextHandler` | _CallableGenericAlias |
| `NotFoundError` | class |
| `ProviderDependencyError` | class |
| `ProviderError` | class |
| `ProviderRegistrationError` | class |
| `QueryParams` | class |
| `RedirectResponse` | class |
| `Request` | class |
| `Response` | class |
| `ResponseValue` | UnionType |
| `Route` | class |
| `RouteConflictError` | class |
| `RouteError` | class |
| `Router` | class |
| `Secret` | class |
| `Service` | class |
| `ServiceProvider` | class |
| `StreamingResponse` | class |
| `TextResponse` | class |
| `discover_providers` | function |

## `klyro_cli`

CLI version and command package

| Symbol | Kind |
| --- | --- |

## `klyro_database`

Async ORM, query builder, migrations, seeders

| Symbol | Kind |
| --- | --- |
| `Base` | class |
| `Boolean` | class |
| `Column` | class |
| `ConnectionConfig` | class |
| `ConstraintError` | class |
| `DatabaseConfig` | class |
| `DatabaseConfigurationError` | class |
| `DatabaseConnectionError` | class |
| `DatabaseDriver` | class |
| `DatabaseError` | class |
| `DatabaseManager` | class |
| `DatabaseSeeder` | class |
| `DatabaseServiceProvider` | class |
| `DatabaseSession` | class |
| `Date` | class |
| `DateTime` | class |
| `DriverError` | class |
| `Factory` | class |
| `FactoryError` | class |
| `Float` | class |
| `ForeignKey` | class |
| `HealthCheckResult` | class |
| `Index` | class |
| `Integer` | class |
| `JSON` | class |
| `LargeBinary` | class |
| `LoadStrategy` | _LiteralGenericAlias |
| `Mapped` | class |
| `MetaData` | class |
| `MigrationError` | class |
| `MigrationManager` | class |
| `MigrationSafetyError` | class |
| `MigrationStatus` | class |
| `Model` | class |
| `ModelError` | class |
| `Numeric` | class |
| `PoolExhaustedError` | class |
| `QueryBuilder` | class |
| `QueryError` | class |
| `SchemaBuilder` | class |
| `SchemaError` | class |
| `SeederError` | class |
| `SeederRunner` | class |
| `String` | class |
| `Table` | class |
| `TableAlteration` | class |
| `Text` | class |
| `Time` | class |
| `TransactionError` | class |
| `UniqueConstraint` | class |
| `belongs_to` | function |
| `discover_seeders` | function |
| `func` | _FunctionGenerator |
| `has_many` | function |
| `has_one` | function |
| `many_to_many` | function |
| `mapped_column` | function |
| `registered_models` | function |
| `relationship` | function |
| `text` | function |

## `klyro_infrastructure`

Cache, queues, events, storage, scheduler, observability

| Symbol | Kind |
| --- | --- |
| `CacheConfig` | class |
| `CacheError` | class |
| `CacheManager` | class |
| `CacheNamespace` | class |
| `CacheSerializationError` | class |
| `CacheSerializer` | class |
| `CacheStore` | class |
| `CacheStoreConfig` | class |
| `DatabasePoolMetrics` | class |
| `DispatchResult` | class |
| `ErrorReporter` | class |
| `Event` | class |
| `EventDispatcher` | class |
| `EventError` | class |
| `FailedJob` | class |
| `FailoverCache` | class |
| `HealthRegistry` | class |
| `HealthReport` | class |
| `HealthResult` | class |
| `InMemoryCache` | class |
| `InMemoryLock` | class |
| `InMemoryMetrics` | class |
| `InMemoryQueue` | class |
| `InfrastructureError` | class |
| `InfrastructureServiceProvider` | class |
| `Job` | class |
| `JobContext` | class |
| `JobEnvelope` | class |
| `JobError` | class |
| `JobExecutor` | class |
| `JobNotFoundError` | class |
| `JobRegistry` | class |
| `JobTimeoutError` | class |
| `JsonFormatter` | class |
| `ListenerSpec` | class |
| `LocalStorage` | class |
| `Lock` | class |
| `LoggingErrorReporter` | class |
| `MetricPoint` | class |
| `Metrics` | class |
| `MetricsSnapshot` | class |
| `NoopErrorReporter` | class |
| `NoopMetrics` | class |
| `NullCache` | class |
| `NullTracer` | class |
| `ObservabilityConfig` | class |
| `ObservabilityError` | class |
| `ObservabilityMiddleware` | class |
| `OpenTelemetryTracer` | class |
| `PathSecurityError` | class |
| `QueueBackend` | class |
| `QueueConfig` | class |
| `QueueError` | class |
| `QueueManager` | class |
| `QueueMetrics` | class |
| `QueuedListenerJob` | class |
| `RedisCache` | class |
| `RedisLock` | class |
| `RedisQueue` | class |
| `S3Storage` | class |
| `ScheduleRegistry` | class |
| `ScheduledTask` | class |
| `SchedulerConfig` | class |
| `SchedulerError` | class |
| `SchedulerRunner` | class |
| `StorageConfig` | class |
| `StorageDiskConfig` | class |
| `StorageDriver` | class |
| `StorageError` | class |
| `StorageManager` | class |
| `Subscriber` | class |
| `Tracer` | class |
| `UploadTooLargeError` | class |
| `build_lock` | function |
| `configure_logging` | function |
| `current_correlation_id` | function |
| `current_request_id` | function |
| `discover_listeners` | function |
| `discover_subscribers` | function |
| `listener` | function |
| `request_context` | function |

## `klyro_security`

Authentication, authorization, sessions, web security

| Symbol | Kind |
| --- | --- |
| `ApiToken` | class |
| `Argon2PasswordHasher` | class |
| `Auth` | class |
| `AuthGuard` | class |
| `AuthManager` | class |
| `AuthenticationError` | class |
| `AuthenticationFailed` | class |
| `AuthenticationMiddleware` | class |
| `AuthenticationRequired` | class |
| `AuthenticationSucceeded` | class |
| `AuthorizationDenied` | class |
| `AuthorizationDeniedEvent` | class |
| `AuthorizationManager` | class |
| `AuthorizationMiddleware` | class |
| `AuthorizationRule` | class |
| `AuthorizationStore` | class |
| `CorsConfig` | class |
| `CorsMiddleware` | class |
| `CsrfConfig` | class |
| `CsrfError` | class |
| `CsrfMiddleware` | class |
| `DatabaseAuthorizationStore` | class |
| `DatabaseTokenStore` | class |
| `DatabaseUserProvider` | class |
| `InMemoryPasswordResetStore` | class |
| `InMemoryRateLimiter` | class |
| `InMemorySessionStore` | class |
| `InMemoryTokenStore` | class |
| `InMemoryUserProvider` | class |
| `InvalidCredentials` | class |
| `IssuedToken` | class |
| `LogoutSucceeded` | class |
| `MemoryAuthorizationStore` | class |
| `MemoryUser` | class |
| `NullResetNotifier` | class |
| `PasswordChanged` | class |
| `PasswordConfig` | class |
| `PasswordHasher` | class |
| `PasswordResetCompleted` | class |
| `PasswordResetConfig` | class |
| `PasswordResetError` | class |
| `PasswordResetManager` | class |
| `PasswordResetRecord` | class |
| `PasswordResetRequested` | class |
| `PasswordResetStore` | class |
| `Permission` | class |
| `PermissionChanged` | class |
| `Policy` | class |
| `PolicyError` | class |
| `Principal` | class |
| `RateLimitConfig` | class |
| `RateLimitExceeded` | class |
| `RateLimitMiddleware` | class |
| `RateLimitResult` | class |
| `RateLimiter` | class |
| `RedisPasswordResetStore` | class |
| `RedisRateLimiter` | class |
| `RedisSessionStore` | class |
| `ResetNotifier` | class |
| `Role` | class |
| `RoleChanged` | class |
| `RolePermission` | class |
| `SecurityAudit` | class |
| `SecurityConfig` | class |
| `SecurityError` | class |
| `SecurityEvent` | class |
| `SecurityHeadersConfig` | class |
| `SecurityHeadersMiddleware` | class |
| `SecurityServiceProvider` | class |
| `Session` | class |
| `SessionConfig` | class |
| `SessionError` | class |
| `SessionGuard` | class |
| `SessionManager` | class |
| `SessionMiddleware` | class |
| `SessionState` | class |
| `SessionStore` | class |
| `TokenConfig` | class |
| `TokenCreated` | class |
| `TokenError` | class |
| `TokenGuard` | class |
| `TokenManager` | class |
| `TokenRecord` | class |
| `TokenRevoked` | class |
| `TokenStore` | class |
| `TrustedHostMiddleware` | class |
| `UserProvider` | class |
| `UserRole` | class |
| `build_rate_limiter` | function |
| `client_ip` | function |
| `csrf_token` | function |
| `current_principal` | function |
| `current_user` | function |
| `host_allowed` | function |
| `is_safe_redirect` | function |
| `request_is_secure` | function |

## `klyro_view`

Jinja2 views, assets, forms, HTML responses

| Symbol | Kind |
| --- | --- |
| `Alpine` | class |
| `AlpineConfig` | class |
| `AssetConfig` | class |
| `AssetError` | class |
| `AssetManager` | class |
| `ErrorPages` | class |
| `FileResponse` | class |
| `Flash` | class |
| `Form` | class |
| `FormValidationError` | class |
| `HTMLResponse` | class |
| `Htmx` | class |
| `HtmxConfig` | class |
| `HtmxMiddleware` | class |
| `StaticFilesMiddleware` | class |
| `TemplateNotFoundError` | class |
| `TemplateRenderError` | class |
| `View` | class |
| `ViewConfig` | class |
| `ViewConfigurationError` | class |
| `ViewContextMiddleware` | class |
| `ViewEngine` | class |
| `ViewError` | class |
| `ViewResponse` | class |
| `ViewServiceProvider` | class |
| `ViteAssets` | class |
| `is_htmx` | function |

## `klyro_api`

Resources, pagination, OpenAPI

| Symbol | Kind |
| --- | --- |
| `ApiDocs` | class |
| `ApiError` | class |
| `CursorPage` | class |
| `CursorPaginator` | class |
| `InvalidCursorError` | class |
| `OffsetPage` | class |
| `OffsetPaginator` | class |
| `OpenAPIConfig` | class |
| `OpenAPIError` | class |
| `OpenAPIGenerator` | class |
| `PageParams` | class |
| `PaginationError` | class |
| `ReDocUI` | class |
| `Resource` | class |
| `ResourceCollection` | class |
| `ResourceError` | class |
| `SensitiveFieldError` | class |
| `SwaggerUI` | class |

## `klyro_vite`

Vite manifest and development helpers

| Symbol | Kind |
| --- | --- |
| `Vite` | class |
| `ViteConfig` | class |
| `ViteConfigurationError` | class |
| `ViteEntry` | class |
| `ViteError` | class |
| `ViteManifest` | class |

## `klyro_testing`

Test client, database harness, factories, diagnostics

| Symbol | Kind |
| --- | --- |
| `ApplicationTestCase` | class |
| `BenchmarkResult` | class |
| `CheckResult` | class |
| `DatabaseSafetyError` | class |
| `DatabaseTestHarness` | class |
| `DebugError` | class |
| `DebugMiddleware` | class |
| `Doctor` | class |
| `DoctorReport` | class |
| `Factory` | class |
| `FactoryConfigurationError` | class |
| `JobProfile` | class |
| `KlyroTestCase` | class |
| `ProfileReport` | class |
| `ProfilingError` | class |
| `ProfilingMiddleware` | class |
| `SQLQueryProfiler` | class |
| `TEST_DATABASE_URL` | str |
| `TestClient` | class |
| `TestClientError` | class |
| `TestResponse` | class |
| `TestingError` | class |
| `assert_destructive_database` | function |
| `assert_safe_database_url` | function |
| `benchmark_environment` | function |
| `compare_results` | function |
| `create_test_database` | function |
| `format_exception` | function |
| `inspect_container` | function |
| `inspect_middleware` | function |
| `inspect_routes` | function |
| `override_dependency` | function |
| `profile_job` | function |
| `redact_headers` | function |
| `redact_mapping` | function |
| `run_benchmarks` | function |
| `safe_config` | function |
| `snapshot_request` | function |
| `test_config` | function |
