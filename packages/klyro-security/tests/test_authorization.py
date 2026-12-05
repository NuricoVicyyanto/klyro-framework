from __future__ import annotations

from dataclasses import dataclass

import pytest

from klyro_infrastructure import EventDispatcher
from klyro_security import (
    AuthorizationDenied,
    AuthorizationManager,
    MemoryAuthorizationStore,
    PermissionChanged,
    Policy,
    PolicyError,
    Principal,
    RoleChanged,
    SecurityAudit,
)


@dataclass
class User:
    id: int
    owner_id: int


class UserPolicy(Policy):
    def view(self, principal: Principal, resource: User) -> bool:
        return resource.owner_id == int(principal.id)

    def update(self, principal: Principal, resource: User) -> bool:
        return self.view(principal, resource)


async def test_rbac_permissions_gates_and_policies() -> None:
    events: list[object] = []
    dispatcher = EventDispatcher()

    def capture(event: object) -> None:
        events.append(event)

    dispatcher.register(object, capture)
    store = MemoryAuthorizationStore()
    authorization = AuthorizationManager(store, audit=SecurityAudit(dispatcher))
    principal = Principal(id="1", user=object())

    assert await authorization.can(principal, "users.update") is False
    await authorization.create_role("editor")
    await authorization.create_permission("users.update")
    await authorization.grant_permission("editor", "users.update")
    await authorization.assign_role("1", "editor")
    assert await authorization.can(principal, "users.update") is True
    assert await authorization.can(principal, "users.delete") is False

    authorization.define("users.delete", lambda who, resource: who.id == "1")
    assert await authorization.can(principal, "users.delete") is True

    resource = User(id=5, owner_id=1)
    authorization.policy(User, UserPolicy)
    assert await authorization.can(principal, "users.update", resource) is True
    assert (
        await authorization.can(
            Principal(id="2", user=object()),
            "users.update",
            resource,
        )
        is False
    )

    async def deny(who: object, subject: object) -> bool:
        return False

    authorization.policy(User, type("DenyPolicy", (Policy,), {"view": deny})())
    assert await authorization.can(principal, "users.update", resource) is False


async def test_deny_by_default_authorize_and_events() -> None:
    events: list[object] = []
    dispatcher = EventDispatcher()

    def capture(event: object) -> None:
        events.append(event)

    dispatcher.register(object, capture)
    authorization = AuthorizationManager(
        MemoryAuthorizationStore(),
        superuser_permission="system.admin",
        audit=SecurityAudit(dispatcher),
    )
    principal = Principal(id="1", user=object())
    with pytest.raises(AuthorizationDenied):
        await authorization.authorize(principal, "missing")

    await authorization.create_role("root")
    await authorization.create_permission("system.admin")
    await authorization.grant_permission("root", "system.admin")
    await authorization.assign_role("1", "root")
    assert await authorization.can(principal, "anything") is True
    assert any(isinstance(event, RoleChanged) for event in events)
    assert any(isinstance(event, PermissionChanged) for event in events)


async def test_store_validation_and_revocation() -> None:
    store = MemoryAuthorizationStore()
    with pytest.raises(PolicyError, match="Unknown role"):
        await store.assign_role("1", "missing")
    with pytest.raises(PolicyError, match="Unknown role"):
        await store.grant_permission("missing", "users.update")
    await store.create_role("member")
    await store.create_permission("posts.read")
    await store.grant_permission("member", "posts.read")
    await store.assign_role("1", "member")
    assert await store.roles_for("1") == frozenset({"member"})
    assert await store.permissions_for("1") == frozenset({"posts.read"})
    await store.revoke_role("1", "member")
    assert await store.roles_for("1") == frozenset()

    authorization = AuthorizationManager(store)
    with pytest.raises(PolicyError, match="Gates require"):
        authorization.define("", lambda principal, resource: True)
    with pytest.raises(PolicyError, match="inherit Policy"):
        authorization.policy(User, object)  # type: ignore[arg-type]
