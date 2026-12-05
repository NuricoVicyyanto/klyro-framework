from __future__ import annotations

import importlib
import os
from typing import Any

from klyro import Application, ServiceProvider
from klyro_database import DatabaseManager
from klyro_infrastructure import EventDispatcher
from klyro_security.auth import Auth, AuthManager
from klyro_security.authorization import (
    AuthorizationManager,
    DatabaseAuthorizationStore,
    MemoryAuthorizationStore,
)
from klyro_security.config import SecurityConfig
from klyro_security.events import SecurityAudit
from klyro_security.exceptions import SecurityError
from klyro_security.middleware import (
    AuthenticationMiddleware,
    CorsMiddleware,
    CsrfMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
    SessionMiddleware,
    TrustedHostMiddleware,
)
from klyro_security.passwords import Argon2PasswordHasher, PasswordHasher
from klyro_security.rate_limit import RateLimiter, build_rate_limiter
from klyro_security.reset import (
    InMemoryPasswordResetStore,
    NullResetNotifier,
    PasswordResetManager,
    RedisPasswordResetStore,
    ResetNotifier,
)
from klyro_security.sessions import (
    InMemorySessionStore,
    RedisSessionStore,
    SessionManager,
    SessionStore,
)
from klyro_security.tokens import (
    DatabaseTokenStore,
    InMemoryTokenStore,
    TokenManager,
    TokenStore,
)
from klyro_security.users import DatabaseUserProvider, UserProvider

__all__ = ["SecurityServiceProvider"]


class _UnavailableUserProvider:
    async def retrieve_by_id(self, user_id: str) -> Any | None:
        del user_id
        return None

    async def retrieve_by_identifier(self, identifier: str) -> Any | None:
        del identifier
        return None

    def user_id(self, user: Any) -> str:
        return str(user.id)

    def identifier(self, user: Any) -> str | None:
        value = getattr(user, "email", None)
        return None if value is None else str(value)

    def password_hash(self, user: Any) -> str | None:
        value = getattr(user, "password_hash", None)
        return None if value is None else str(value)

    async def set_password_hash(self, user: Any, password_hash: str) -> None:
        del user, password_hash
        raise SecurityError("No user provider is configured")

    def is_active(self, user: Any) -> bool:
        return bool(getattr(user, "is_active", True))


def _import_object(path: str) -> Any:
    module_name, separator, attribute = path.rpartition(".")
    if not separator:
        raise SecurityError(f"Expected a dotted object path, got {path!r}")
    try:
        module = importlib.import_module(module_name)
    except ImportError as exc:
        raise SecurityError(f"Could not import {module_name!r} for user_model") from exc
    try:
        return getattr(module, attribute)
    except AttributeError as exc:
        raise SecurityError(f"{module_name!r} has no attribute {attribute!r}") from exc


class SecurityServiceProvider(ServiceProvider):
    """Register authentication, sessions, RBAC, and web security services.

    Service construction happens in ``register()`` so providers registered in the
    same batch (for example ``DatabaseServiceProvider``) have already run their
    registration step.
    """

    security_config: SecurityConfig
    audit: SecurityAudit
    user_provider: UserProvider
    passwords: PasswordHasher
    sessions: SessionManager
    tokens: TokenManager
    rate_limiter: RateLimiter
    authorization: AuthorizationManager
    auth_manager: AuthManager
    auth: Auth
    reset: PasswordResetManager
    _built: bool

    def __init__(self, app: Application) -> None:
        super().__init__(app)
        self.security_config = SecurityConfig.from_config(app.config)
        self._built = False

    def _dispatcher(self) -> EventDispatcher | None:
        if self.app.container.has(EventDispatcher):
            dispatcher = self.app.container.resolve(EventDispatcher)
            return dispatcher if isinstance(dispatcher, EventDispatcher) else None
        return None

    def _database(self) -> DatabaseManager | None:
        if self.app.container.has(DatabaseManager):
            manager = self.app.container.resolve(DatabaseManager)
            return manager if isinstance(manager, DatabaseManager) else None
        return None

    def _build(self) -> None:
        if self._built:
            return
        self.audit = SecurityAudit(self._dispatcher())
        self.user_provider = self._build_user_provider()
        self.passwords = Argon2PasswordHasher(self.security_config.password)
        self.sessions = self._build_sessions()
        self.tokens = TokenManager(self._build_token_store(), self.security_config.tokens)
        self.rate_limiter = build_rate_limiter(self.security_config.rate_limit)
        self.authorization = AuthorizationManager(
            self._build_authorization_store(),
            superuser_permission=self.security_config.superuser_permission,
            audit=self.audit,
        )
        self.auth_manager = AuthManager(
            self.user_provider,
            self.passwords,
            self.sessions,
            self.tokens,
            audit=self.audit,
            rate_limiter=self.rate_limiter,
            rate_limit=self.security_config.rate_limit,
        )
        self.auth = Auth(self.auth_manager, self.authorization)
        self.reset = PasswordResetManager(
            self.user_provider,
            self.passwords,
            self.tokens,
            self.sessions,
            self._build_reset_store(),
            config=self.security_config.reset,
            notifier=self._build_notifier(),
            audit=self.audit,
            rate_limiter=self.rate_limiter,
            rate_limit=self.security_config.rate_limit,
        )
        self._built = True

    def _build_user_provider(self) -> UserProvider:
        if self.app.container.has(UserProvider):
            provider = self.app.container.resolve(UserProvider)
            return provider
        model_path = self.security_config.user_model
        if not model_path:
            return _UnavailableUserProvider()
        database = self._database()
        if database is None:
            raise SecurityError("security.user_model requires DatabaseServiceProvider")
        model = _import_object(model_path)
        return DatabaseUserProvider(
            database,
            model,
            id_field=self.security_config.user_id_field,
            identifier_field=self.security_config.user_identifier_field,
            password_field=self.security_config.user_password_field,
            active_field=self.security_config.user_active_field,
            connection=self.security_config.database_connection,
        )

    def _build_sessions(self) -> SessionManager:
        config = self.security_config.session
        store: SessionStore
        if config.driver == "redis":
            if not config.redis_url:
                raise SecurityError("Redis sessions require security.session.redis_url")
            store = RedisSessionStore(config.redis_url, prefix=config.prefix)
        else:
            store = InMemorySessionStore()
        force_secure = bool(self.app.environment and self.app.environment.is_production)
        return SessionManager(
            config,
            store,
            force_secure=force_secure,
            trusted_proxies=self.security_config.trusted_proxies,
        )

    def _build_token_store(self) -> TokenStore:
        config = self.security_config.tokens
        if config.store == "database":
            database = self._database()
            if database is None:
                raise SecurityError("Database API tokens require DatabaseServiceProvider")
            return DatabaseTokenStore(
                database,
                connection=self.security_config.database_connection,
            )
        return InMemoryTokenStore()

    def _build_reset_store(self) -> InMemoryPasswordResetStore | RedisPasswordResetStore:
        config = self.security_config.reset
        if config.store == "redis":
            if not config.redis_url:
                raise SecurityError("Redis reset tokens require security.reset.redis_url")
            return RedisPasswordResetStore(config.redis_url, prefix=config.prefix)
        return InMemoryPasswordResetStore()

    def _build_authorization_store(self) -> Any:
        if self.security_config.authorization_store == "database":
            database = self._database()
            if database is None:
                raise SecurityError("Database RBAC requires DatabaseServiceProvider")
            return DatabaseAuthorizationStore(
                database,
                connection=self.security_config.database_connection,
            )
        return MemoryAuthorizationStore()

    def _build_notifier(self) -> ResetNotifier:
        if "KLYRO_SECURITY_NOTIFIER" in os.environ:
            notifier = _import_object(os.environ["KLYRO_SECURITY_NOTIFIER"])()
            if not isinstance(notifier, ResetNotifier):
                raise SecurityError("Configured security notifier is invalid")
            return notifier
        return NullResetNotifier()

    def register(self) -> None:
        self._build()
        self.app.container.instance(SecurityConfig, self.security_config)
        self.app.container.instance(UserProvider, self.user_provider)
        self.app.container.instance(PasswordHasher, self.passwords)
        self.app.container.instance(SessionManager, self.sessions)
        self.app.container.instance(TokenManager, self.tokens)
        self.app.container.instance(RateLimiter, self.rate_limiter)
        self.app.container.instance(AuthorizationManager, self.authorization)
        self.app.container.instance(AuthManager, self.auth_manager)
        self.app.container.instance(Auth, self.auth)
        self.app.container.instance(PasswordResetManager, self.reset)
        self.app.container.instance(SecurityAudit, self.audit)
        self.app.on_shutdown(self._shutdown)
        if not self.security_config.enabled:
            return
        self.app.add_middleware(TrustedHostMiddleware(self.security_config.trusted_hosts))
        self.app.add_middleware(CorsMiddleware(self.security_config.cors))
        self.app.add_middleware(
            SecurityHeadersMiddleware(
                self.security_config.security_headers,
                trusted_proxies=self.security_config.trusted_proxies,
            )
        )
        self.app.add_middleware(
            RateLimitMiddleware(
                self.rate_limiter,
                self.security_config.rate_limit,
                trusted_proxies=self.security_config.trusted_proxies,
            )
        )
        self.app.add_middleware(SessionMiddleware(self.sessions))
        self.app.add_middleware(AuthenticationMiddleware(self.auth))
        if self.security_config.csrf.enabled:
            self.app.add_middleware(CsrfMiddleware(self.security_config.csrf, self.sessions))

    async def boot(self) -> None:
        self._build()
        dispatcher = self._dispatcher()
        if dispatcher is not None:
            self.audit.dispatcher = dispatcher

    async def _shutdown(self) -> None:
        await self.auth.close()
        await self.reset.close()
        await self.audit.close()
