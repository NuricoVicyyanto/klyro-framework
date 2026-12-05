from __future__ import annotations

import asyncio
import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol, cast, runtime_checkable

from sqlalchemy import select

from klyro_database import DatabaseManager
from klyro_security.events import PermissionChanged, RoleChanged, SecurityAudit
from klyro_security.exceptions import AuthorizationDenied, PolicyError
from klyro_security.models import Permission, Role, RolePermission, UserRole
from klyro_security.principals import Principal

__all__ = [
    "AuthorizationManager",
    "AuthorizationStore",
    "DatabaseAuthorizationStore",
    "MemoryAuthorizationStore",
    "Policy",
]

GateCallback = Callable[[Principal, Any], bool | Awaitable[bool]]


async def _resolve(value: Any) -> Any:
    return await value if inspect.isawaitable(value) else value


@runtime_checkable
class AuthorizationStore(Protocol):
    async def create_role(self, name: str, *, label: str | None = None) -> None: ...

    async def create_permission(self, name: str, *, label: str | None = None) -> None: ...

    async def grant_permission(self, role: str, permission: str) -> None: ...

    async def assign_role(self, user_id: str, role: str) -> None: ...

    async def revoke_role(self, user_id: str, role: str) -> None: ...

    async def roles_for(self, user_id: str) -> frozenset[str]: ...

    async def permissions_for(self, user_id: str) -> frozenset[str]: ...

    async def close(self) -> None: ...


class MemoryAuthorizationStore:
    """Process-local RBAC store for development and tests."""

    def __init__(self) -> None:
        self._roles: dict[str, set[str]] = {}
        self._permissions: set[str] = set()
        self._users: dict[str, set[str]] = {}
        self._lock = asyncio.Lock()

    async def create_role(self, name: str, *, label: str | None = None) -> None:
        del label
        if not name:
            raise PolicyError("Role names must be non-empty")
        async with self._lock:
            self._roles.setdefault(name, set())

    async def create_permission(self, name: str, *, label: str | None = None) -> None:
        del label
        if not name:
            raise PolicyError("Permission names must be non-empty")
        async with self._lock:
            self._permissions.add(name)

    async def grant_permission(self, role: str, permission: str) -> None:
        async with self._lock:
            if role not in self._roles:
                raise PolicyError(f"Unknown role: {role!r}")
            self._permissions.add(permission)
            self._roles[role].add(permission)

    async def assign_role(self, user_id: str, role: str) -> None:
        async with self._lock:
            if role not in self._roles:
                raise PolicyError(f"Unknown role: {role!r}")
            self._users.setdefault(str(user_id), set()).add(role)

    async def revoke_role(self, user_id: str, role: str) -> None:
        async with self._lock:
            self._users.get(str(user_id), set()).discard(role)

    async def roles_for(self, user_id: str) -> frozenset[str]:
        async with self._lock:
            return frozenset(self._users.get(str(user_id), set()))

    async def permissions_for(self, user_id: str) -> frozenset[str]:
        async with self._lock:
            roles = self._users.get(str(user_id), set())
            permissions: set[str] = set()
            for role in roles:
                permissions.update(self._roles.get(role, set()))
            return frozenset(permissions)

    async def close(self) -> None:
        async with self._lock:
            self._roles.clear()
            self._permissions.clear()
            self._users.clear()


class DatabaseAuthorizationStore:
    """SQLAlchemy-backed RBAC store using the package's generic models."""

    def __init__(
        self,
        manager: DatabaseManager,
        *,
        connection: str | None = None,
    ) -> None:
        self.manager = manager
        self.connection = connection

    async def create_role(self, name: str, *, label: str | None = None) -> None:
        async with self.manager.transaction(self.connection) as session:
            existing = await session.query(Role).where(Role.name == name).first()
            if existing is None:
                await session.query(Role).create(name=name, label=label)

    async def create_permission(self, name: str, *, label: str | None = None) -> None:
        async with self.manager.transaction(self.connection) as session:
            existing = await session.query(Permission).where(Permission.name == name).first()
            if existing is None:
                await session.query(Permission).create(name=name, label=label)

    async def grant_permission(self, role: str, permission: str) -> None:
        async with self.manager.transaction(self.connection) as session:
            role_row = await session.query(Role).where(Role.name == role).first()
            if role_row is None:
                raise PolicyError(f"Unknown role: {role!r}")
            permission_row = (
                await session.query(Permission).where(Permission.name == permission).first()
            )
            if permission_row is None:
                permission_row = await session.query(Permission).create(name=permission)
            existing = (
                await session.query(RolePermission)
                .where(
                    RolePermission.role_id == role_row.id,
                    RolePermission.permission_id == permission_row.id,
                )
                .first()
            )
            if existing is None:
                await session.query(RolePermission).create(
                    role_id=role_row.id,
                    permission_id=permission_row.id,
                )

    async def assign_role(self, user_id: str, role: str) -> None:
        async with self.manager.transaction(self.connection) as session:
            role_row = await session.query(Role).where(Role.name == role).first()
            if role_row is None:
                raise PolicyError(f"Unknown role: {role!r}")
            existing = (
                await session.query(UserRole)
                .where(
                    UserRole.user_id == str(user_id),
                    UserRole.role_id == role_row.id,
                )
                .first()
            )
            if existing is None:
                await session.query(UserRole).create(
                    user_id=str(user_id),
                    role_id=role_row.id,
                )

    async def revoke_role(self, user_id: str, role: str) -> None:
        async with self.manager.transaction(self.connection) as session:
            role_row = await session.query(Role).where(Role.name == role).first()
            if role_row is not None:
                await (
                    session.query(UserRole)
                    .where(
                        UserRole.user_id == str(user_id),
                        UserRole.role_id == role_row.id,
                    )
                    .delete()
                )

    async def roles_for(self, user_id: str) -> frozenset[str]:
        statement = (
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == str(user_id))
        )
        async with self.manager.session(self.connection) as session:
            result = await session.scalars(statement)
            return frozenset(str(item) for item in result.all())

    async def permissions_for(self, user_id: str) -> frozenset[str]:
        statement = (
            select(Permission.name)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(UserRole, UserRole.role_id == RolePermission.role_id)
            .where(UserRole.user_id == str(user_id))
            .distinct()
        )
        async with self.manager.session(self.connection) as session:
            result = await session.scalars(statement)
            return frozenset(str(item) for item in result.all())

    async def close(self) -> None:
        return None


class Policy:
    """Base class for resource policies. Deny is the default."""

    def before(self, principal: Principal, resource: Any) -> bool | None:
        del principal, resource
        return None


@dataclass(frozen=True, slots=True)
class _Gate:
    callback: GateCallback


class AuthorizationManager:
    """Deny-by-default gate, policy, and RBAC evaluation."""

    def __init__(
        self,
        store: AuthorizationStore,
        *,
        superuser_permission: str | None = None,
        audit: SecurityAudit | None = None,
    ) -> None:
        self.store = store
        self.superuser_permission = superuser_permission
        self.audit = audit
        self._gates: dict[str, _Gate] = {}
        self._policies: dict[type[Any], Any] = {}

    def define(self, ability: str, callback: GateCallback) -> None:
        if not ability or not callable(callback):
            raise PolicyError("Gates require an ability and callable")
        self._gates[ability] = _Gate(callback)

    def policy(self, subject: type[Any], policy: Policy | type[Policy]) -> None:
        if not isinstance(subject, type):
            raise PolicyError("Policy subjects must be classes")
        instance = policy() if isinstance(policy, type) else policy
        if not isinstance(instance, Policy):
            raise PolicyError("Policies must inherit Policy")
        self._policies[subject] = instance

    async def can(
        self,
        principal: Principal | None,
        ability: str,
        resource: Any = None,
    ) -> bool:
        if principal is None or not principal.id or not ability:
            return False
        permissions = await self.store.permissions_for(principal.id)
        if self.superuser_permission and self.superuser_permission in permissions:
            return True
        policy = self._policy_for(resource)
        if policy is not None:
            before = await _resolve(policy.before(principal, resource))
            if before is True:
                return True
            if before is False:
                return False
            method = self._policy_method(policy, ability)
            if method is None:
                return False
            return bool(await _resolve(method(principal, resource)))
        gate = self._gates.get(ability)
        if gate is not None:
            return bool(await _resolve(gate.callback(principal, resource)))
        return ability in permissions

    async def authorize(
        self,
        principal: Principal | None,
        ability: str,
        resource: Any = None,
    ) -> None:
        if not await self.can(principal, ability, resource):
            raise AuthorizationDenied()

    async def create_role(self, name: str, *, label: str | None = None) -> None:
        await self.store.create_role(name, label=label)
        if self.audit is not None:
            await self.audit.record(RoleChanged(role=name, action="created"))

    async def create_permission(self, name: str, *, label: str | None = None) -> None:
        await self.store.create_permission(name, label=label)
        if self.audit is not None:
            await self.audit.record(PermissionChanged(permission=name, action="created"))

    async def grant_permission(self, role: str, permission: str) -> None:
        await self.store.grant_permission(role, permission)
        if self.audit is not None:
            await self.audit.record(
                PermissionChanged(permission=permission, action="granted", role=role)
            )

    async def assign_role(self, user_id: str, role: str) -> None:
        await self.store.assign_role(user_id, role)
        if self.audit is not None:
            await self.audit.record(RoleChanged(role=role, action="assigned", user_id=str(user_id)))

    async def revoke_role(self, user_id: str, role: str) -> None:
        await self.store.revoke_role(user_id, role)
        if self.audit is not None:
            await self.audit.record(RoleChanged(role=role, action="revoked", user_id=str(user_id)))

    async def roles_for(self, user_id: str) -> frozenset[str]:
        return await self.store.roles_for(user_id)

    async def permissions_for(self, user_id: str) -> frozenset[str]:
        return await self.store.permissions_for(user_id)

    async def close(self) -> None:
        await self.store.close()

    def _policy_for(self, resource: Any) -> Any | None:
        if resource is None:
            return None
        for subject, policy in self._policies.items():
            if isinstance(resource, subject) or resource is subject:
                return policy
        return None

    @staticmethod
    def _policy_method(policy: Any, ability: str) -> Callable[..., Any] | None:
        names = [ability.replace(".", "_"), ability.rsplit(".", 1)[-1], ability]
        for name in dict.fromkeys(names):
            method = getattr(policy, name, None)
            if callable(method):
                return cast(Callable[..., Any], method)
        return None
