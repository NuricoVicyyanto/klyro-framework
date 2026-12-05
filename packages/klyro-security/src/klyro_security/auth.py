from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from klyro import Request
from klyro_security.authorization import AuthorizationManager
from klyro_security.config import RateLimitConfig
from klyro_security.events import (
    AuthenticationFailed,
    AuthenticationSucceeded,
    LogoutSucceeded,
    SecurityAudit,
    TokenCreated,
    TokenRevoked,
)
from klyro_security.events import (
    AuthorizationDenied as AuthorizationDeniedEvent,
)
from klyro_security.exceptions import (
    AuthenticationError,
    AuthenticationRequired,
    AuthorizationDenied,
    InvalidCredentials,
    RateLimitExceeded,
    SecurityError,
)
from klyro_security.passwords import PasswordHasher
from klyro_security.principals import Principal
from klyro_security.rate_limit import RateLimiter
from klyro_security.sessions import SessionManager
from klyro_security.tokens import IssuedToken, TokenManager
from klyro_security.users import UserProvider

__all__ = [
    "Auth",
    "AuthGuard",
    "AuthManager",
    "SessionGuard",
    "TokenGuard",
]

PRINCIPAL_KEY = "principal"
GUARD_KEY = "auth_guard"
AUTH_ERROR_KEY = "auth_error"


class AuthGuard(ABC):
    """Resolve and establish identities for one authentication mechanism."""

    name = "guard"
    supports_login = True

    @abstractmethod
    async def user(self, request: Request) -> Any | None: ...

    @abstractmethod
    async def establish(self, request: Request, user: Any) -> Principal: ...

    @abstractmethod
    async def logout(self, request: Request, principal: Principal | None) -> None: ...


class SessionGuard(AuthGuard):
    name = "session"

    def __init__(
        self,
        provider: UserProvider,
        sessions: SessionManager,
    ) -> None:
        self.provider = provider
        self.sessions = sessions

    async def user(self, request: Request) -> Any | None:
        session = await self.sessions.load(request)
        user_id = session.user_id
        if user_id is None:
            return None
        user = await self.provider.retrieve_by_id(user_id)
        if user is None or not self.provider.is_active(user):
            session.invalidate()
            return None
        return user

    async def establish(self, request: Request, user: Any) -> Principal:
        session = await self.sessions.load(request)
        session.regenerate()
        session.set("user_id", self.provider.user_id(user))
        return Principal(
            id=self.provider.user_id(user),
            user=user,
            guard=self.name,
        )

    async def logout(self, request: Request, principal: Principal | None) -> None:
        del principal
        session = await self.sessions.load(request)
        session.invalidate()


class TokenGuard(AuthGuard):
    name = "token"
    supports_login = False

    def __init__(self, provider: UserProvider, tokens: TokenManager) -> None:
        self.provider = provider
        self.tokens = tokens

    async def user(self, request: Request) -> Any | None:
        raw = self._bearer(request)
        if raw is None:
            return None
        record = await self.tokens.authenticate(raw)
        if record is None:
            return None
        user = await self.provider.retrieve_by_id(record.user_id)
        if user is None or not self.provider.is_active(user):
            return None
        return user

    async def establish(self, request: Request, user: Any) -> Principal:
        del request, user
        raise AuthenticationError("Token guards cannot establish session logins", scheme="Bearer")

    async def logout(self, request: Request, principal: Principal | None) -> None:
        del principal
        raw = self._bearer(request)
        if raw is not None:
            await self.tokens.revoke_raw(raw)

    @staticmethod
    def _bearer(request: Request) -> str | None:
        value = request.headers.get("authorization", "")
        scheme, separator, token = value.partition(" ")
        if not separator or scheme.lower() != "bearer":
            return None
        token = token.strip()
        return token or None


class AuthManager:
    """Coordinate guards, password verification, tokens, and audit events."""

    def __init__(
        self,
        provider: UserProvider,
        passwords: PasswordHasher,
        sessions: SessionManager,
        tokens: TokenManager,
        *,
        audit: SecurityAudit | None = None,
        rate_limiter: RateLimiter | None = None,
        rate_limit: RateLimitConfig | None = None,
        default_guard: str = "session",
    ) -> None:
        self.provider = provider
        self.passwords = passwords
        self.sessions = sessions
        self.tokens = tokens
        self.audit = audit or SecurityAudit()
        self.rate_limiter = rate_limiter
        self.rate_limit = rate_limit or RateLimitConfig()
        self.default_guard = default_guard
        self._guards: dict[str, AuthGuard] = {
            "session": SessionGuard(provider, sessions),
            "token": TokenGuard(provider, tokens),
        }
        self._dummy_hash: str | None = None

    def register_guard(self, guard: AuthGuard) -> None:
        if not guard.name:
            raise SecurityError("Authentication guards require a name")
        self._guards[guard.name] = guard

    def guard(self, name: str | None = None) -> AuthGuard:
        resolved = name or self.default_guard
        try:
            return self._guards[resolved]
        except KeyError as exc:
            raise SecurityError(f"Unknown authentication guard: {resolved!r}") from exc

    async def authenticate(self, request: Request, *, guard: str | None = None) -> Principal | None:
        if PRINCIPAL_KEY in request.state:
            cached = request.state[PRINCIPAL_KEY]
            cached_guard = request.state.get(GUARD_KEY)
            if guard is None or cached_guard == guard:
                return cached if isinstance(cached, Principal) else None
        if guard is None and request.headers.get("authorization", "").lower().startswith("bearer "):
            guard = "token"
        resolved = self.guard(guard)
        try:
            user = await resolved.user(request)
        except AuthenticationError:
            user = None
        principal = (
            None
            if user is None
            else Principal(
                id=self.provider.user_id(user),
                user=user,
                guard=resolved.name,
            )
        )
        request.state[PRINCIPAL_KEY] = principal
        request.state[GUARD_KEY] = resolved.name
        return principal

    async def login(
        self,
        request: Request,
        identifier: str,
        password: str,
        *,
        guard: str | None = None,
    ) -> Principal:
        resolved = self.guard(guard)
        if not resolved.supports_login:
            raise AuthenticationError("This guard does not support password login")
        key = f"login:{resolved.name}:{identifier.strip().lower()}"
        address = request.client[0] if request.client else None
        ip_key = None if address is None else f"login-ip:{resolved.name}:{address}"
        if self.rate_limiter is not None:
            result = await self.rate_limiter.hit(
                key,
                limit=self.rate_limit.login_limit,
                window=self.rate_limit.login_window,
            )
            ip_result = None
            if ip_key is not None:
                ip_result = await self.rate_limiter.hit(
                    ip_key,
                    limit=self.rate_limit.login_limit * 4,
                    window=self.rate_limit.login_window,
                )
            if not result.allowed or (ip_result is not None and not ip_result.allowed):
                retry_after = (
                    ip_result.retry_after
                    if ip_result is not None and not ip_result.allowed
                    else result.retry_after
                )
                await self.audit.record(
                    AuthenticationFailed(
                        guard=resolved.name,
                        reason="rate_limited",
                        request_id=_request_id(request),
                    )
                )
                raise RateLimitExceeded(retry_after)
        user = await self.provider.retrieve_by_identifier(identifier)
        hashed = None if user is None else self.provider.password_hash(user)
        if hashed is None:
            dummy = await self._dummy()
            await self.passwords.verify(dummy, password)
            await self._failed(request, resolved.name, "invalid_credentials")
            raise InvalidCredentials()
        if user is None:
            await self._failed(request, resolved.name, "invalid_credentials")
            raise InvalidCredentials()
        valid = await self.passwords.verify(hashed, password)
        if not valid or not self.provider.is_active(user):
            await self._failed(request, resolved.name, "invalid_credentials")
            raise InvalidCredentials()
        if await self.passwords.needs_rehash(hashed):
            await self.provider.set_password_hash(user, await self.passwords.hash(password))
        principal = await self.guard_establish(resolved, request, user)
        if self.rate_limiter is not None:
            await self.rate_limiter.reset(key)
            if ip_key is not None:
                await self.rate_limiter.reset(ip_key)
        await self.audit.record(
            AuthenticationSucceeded(
                user_id=principal.id,
                guard=resolved.name,
                request_id=_request_id(request),
            )
        )
        return principal

    async def logout(self, request: Request, *, guard: str | None = None) -> None:
        resolved = self.guard(guard)
        principal = request.state.get(PRINCIPAL_KEY)
        resolved_principal = principal if isinstance(principal, Principal) else None
        await resolved.logout(request, resolved_principal)
        request.state[PRINCIPAL_KEY] = None
        if resolved_principal is not None:
            await self.audit.record(
                LogoutSucceeded(
                    user_id=resolved_principal.id,
                    guard=resolved.name,
                    request_id=_request_id(request),
                )
            )

    async def issue_token(
        self,
        request: Request | None,
        user_id: str,
        *,
        name: str | None = None,
        expires_in: float | None = None,
    ) -> IssuedToken:
        issued = await self.tokens.issue(user_id, name=name, expires_in=expires_in)
        await self.audit.record(
            TokenCreated(
                user_id=str(user_id),
                token_id=issued.record.token_id,
                name=name,
                request_id=None if request is None else _request_id(request),
            )
        )
        return issued

    async def revoke_token(
        self,
        token_id: str,
        *,
        user_id: str | None = None,
        request: Request | None = None,
    ) -> bool:
        revoked = await self.tokens.revoke(token_id)
        if revoked:
            await self.audit.record(
                TokenRevoked(
                    token_id=token_id,
                    user_id=user_id or "",
                    request_id=None if request is None else _request_id(request),
                )
            )
        return revoked

    async def revoke_user_tokens(self, user_id: str) -> int:
        return await self.tokens.revoke_for_user(user_id)

    async def guard_establish(
        self,
        guard: AuthGuard,
        request: Request,
        user: Any,
    ) -> Principal:
        principal = await guard.establish(request, user)
        request.state[PRINCIPAL_KEY] = principal
        request.state[GUARD_KEY] = guard.name
        return principal

    async def _failed(self, request: Request, guard: str, reason: str) -> None:
        await self.audit.record(
            AuthenticationFailed(
                guard=guard,
                reason=reason,
                request_id=_request_id(request),
            )
        )

    async def _dummy(self) -> str:
        if self._dummy_hash is None:
            self._dummy_hash = await self.passwords.hash("klyro-invalid-password-placeholder")
        return self._dummy_hash


def _request_id(request: Request) -> str | None:
    value = request.state.get("request_id")
    return None if value is None else str(value)


class Auth:
    """Developer-facing facade for authentication and authorization."""

    def __init__(
        self,
        manager: AuthManager,
        authorization: AuthorizationManager,
    ) -> None:
        self.manager = manager
        self.authorization = authorization

    async def authenticate(
        self,
        request: Request,
        *,
        guard: str | None = None,
    ) -> Principal | None:
        return await self.manager.authenticate(request, guard=guard)

    async def principal(
        self,
        request: Request,
        *,
        guard: str | None = None,
    ) -> Principal | None:
        return await self.manager.authenticate(request, guard=guard)

    async def user(self, request: Request, *, guard: str | None = None) -> Any | None:
        principal = await self.manager.authenticate(request, guard=guard)
        return None if principal is None else principal.user

    async def check(self, request: Request, *, guard: str | None = None) -> bool:
        return await self.manager.authenticate(request, guard=guard) is not None

    async def login(
        self,
        request: Request,
        identifier: str,
        password: str,
        *,
        guard: str | None = None,
    ) -> Principal:
        return await self.manager.login(request, identifier, password, guard=guard)

    async def logout(self, request: Request, *, guard: str | None = None) -> None:
        await self.manager.logout(request, guard=guard)

    async def can(self, request: Request, ability: str, resource: Any = None) -> bool:
        principal = await self.manager.authenticate(request)
        allowed = await self.authorization.can(principal, ability, resource)
        if not allowed:
            await self._denied(request, principal, ability, resource)
        return allowed

    async def authorize(self, request: Request, ability: str, resource: Any = None) -> None:
        principal = await self.manager.authenticate(request)
        if not await self.authorization.can(principal, ability, resource):
            await self._denied(request, principal, ability, resource)
            raise AuthenticationRequired() if principal is None else AuthorizationDenied()

    async def _denied(
        self,
        request: Request,
        principal: Principal | None,
        ability: str,
        resource: Any,
    ) -> None:
        await self.manager.audit.record(
            AuthorizationDeniedEvent(
                user_id=None if principal is None else principal.id,
                ability=ability,
                resource=None if resource is None else type(resource).__name__,
                request_id=_request_id(request),
            )
        )

    async def issue_token(
        self,
        request: Request | None,
        user_id: str,
        *,
        name: str | None = None,
        expires_in: float | None = None,
    ) -> IssuedToken:
        return await self.manager.issue_token(
            request,
            user_id,
            name=name,
            expires_in=expires_in,
        )

    async def revoke_token(
        self,
        token_id: str,
        *,
        user_id: str | None = None,
        request: Request | None = None,
    ) -> bool:
        return await self.manager.revoke_token(token_id, user_id=user_id, request=request)

    async def roles(self, user_id: str) -> frozenset[str]:
        return await self.authorization.roles_for(user_id)

    async def permissions(self, user_id: str) -> frozenset[str]:
        return await self.authorization.permissions_for(user_id)

    async def close(self) -> None:
        await self.authorization.close()
        await self.manager.sessions.close()
        await self.manager.tokens.close()
        if self.manager.rate_limiter is not None:
            await self.manager.rate_limiter.close()
