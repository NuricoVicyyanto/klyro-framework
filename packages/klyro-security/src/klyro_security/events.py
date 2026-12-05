from __future__ import annotations

import logging
from dataclasses import dataclass

from klyro_infrastructure import Event, EventDispatcher

__all__ = [
    "AuthenticationFailed",
    "AuthenticationSucceeded",
    "AuthorizationDenied",
    "LogoutSucceeded",
    "PasswordChanged",
    "PasswordResetCompleted",
    "PasswordResetRequested",
    "PermissionChanged",
    "RoleChanged",
    "SecurityAudit",
    "SecurityEvent",
    "TokenCreated",
    "TokenRevoked",
]

logger = logging.getLogger("klyro.security.audit")


@dataclass(frozen=True, slots=True)
class SecurityEvent(Event):
    request_id: str | None = None


@dataclass(frozen=True, slots=True)
class AuthenticationSucceeded(SecurityEvent):
    user_id: str = ""
    guard: str = "session"


@dataclass(frozen=True, slots=True)
class AuthenticationFailed(SecurityEvent):
    guard: str = "session"
    reason: str = "invalid_credentials"


@dataclass(frozen=True, slots=True)
class LogoutSucceeded(SecurityEvent):
    user_id: str = ""
    guard: str = "session"


@dataclass(frozen=True, slots=True)
class PasswordChanged(SecurityEvent):
    user_id: str = ""


@dataclass(frozen=True, slots=True)
class PasswordResetRequested(SecurityEvent):
    user_id: str = ""


@dataclass(frozen=True, slots=True)
class PasswordResetCompleted(SecurityEvent):
    user_id: str = ""


@dataclass(frozen=True, slots=True)
class TokenCreated(SecurityEvent):
    user_id: str = ""
    token_id: str = ""
    name: str | None = None


@dataclass(frozen=True, slots=True)
class TokenRevoked(SecurityEvent):
    user_id: str = ""
    token_id: str = ""


@dataclass(frozen=True, slots=True)
class AuthorizationDenied(SecurityEvent):
    user_id: str | None = None
    ability: str = ""
    resource: str | None = None


@dataclass(frozen=True, slots=True)
class RoleChanged(SecurityEvent):
    role: str = ""
    action: str = ""
    user_id: str | None = None


@dataclass(frozen=True, slots=True)
class PermissionChanged(SecurityEvent):
    permission: str = ""
    action: str = ""
    role: str | None = None


class SecurityAudit:
    """Publish security events without ever receiving raw credentials."""

    def __init__(self, dispatcher: EventDispatcher | None = None) -> None:
        self.dispatcher = dispatcher

    async def record(self, event: SecurityEvent) -> None:
        logger.info("Security event: %s", type(event).__name__)
        if self.dispatcher is None:
            return
        result = await self.dispatcher.dispatch(event)
        for error in result.errors:
            logger.error("Security audit listener failed: %s", type(error).__name__)

    async def close(self) -> None:
        return None
