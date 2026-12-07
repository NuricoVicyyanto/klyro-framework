# Authorization

Authorization is deny-by-default. Grant access through RBAC permissions, explicit
gates, or resource policies. A missing check never means allowed.

```python
from klyro import Request
from klyro_security import Auth

auth = app.container.resolve(Auth)


async def update_user(request: Request, user_id: int) -> dict[str, bool]:
    if not await auth.can(request, "users.update"):
        return {"allowed": False}
    ...
```

## Roles and permissions

```python
authorization = app.container.resolve(AuthorizationManager)

await authorization.create_role("editor")
await authorization.create_permission("users.update")
await authorization.grant_permission("editor", "users.update")
await authorization.assign_role(str(user.id), "editor")

assert await authorization.can(principal, "users.update") is True
```

Authorization stores:

- `MemoryAuthorizationStore` — process-local, development/tests only.
- `DatabaseAuthorizationStore` — tables `roles`, `permissions`,
  `role_permissions`, and `user_roles`, using `DatabaseServiceProvider`.

Select with `security.authorization_store = "memory" | "database"`.
Database tables must be created by an application migration.

## Gates

```python
authorization.define(
    "reports.export",
    lambda principal, report: principal.id == str(report.owner_id),
)
```

Gate callbacks may be synchronous or asynchronous and return a boolean. They
receive the authenticated `Principal` and an optional resource.

## Policies

```python
from klyro_security import Policy, Principal


class UserPolicy(Policy):
    def view(self, principal: Principal, user: User) -> bool:
        return user.id == int(principal.id)

    async def update(self, principal: Principal, user: User) -> bool:
        return await is_admin(principal) or self.view(principal, user)

    def before(self, principal: Principal, user: User) -> bool | None:
        if principal.id == "system":
            return True
        return None
```

Register with the resource class:

```python
authorization.policy(User, UserPolicy)
allowed = await authorization.can(principal, "users.update", user)
```

Ability names may be full names (`users.update`) or short policy methods
(`update`). A registered policy is authoritative for its resource: if it lacks a
matching method or returns `None` from that method, access is denied. `before()`
may explicitly allow or deny before method evaluation.

## Superusers

```python
authorization = AuthorizationManager(
    store,
    superuser_permission="system.admin",
)
```

The configured permission bypasses ordinary gate/policy checks. Use it sparingly.

## Authorization middleware

Middleware rules run before the route handler, so direct route access cannot
skip a configured check:

```python
from klyro_security import AuthorizationMiddleware, AuthorizationRule

app.add_middleware(
    AuthorizationMiddleware(
        auth,
        (
            AuthorizationRule(path="/admin", ability="admin.access"),
            AuthorizationRule(path="/admin/*", ability="admin.access"),
            AuthorizationRule(path="/billing/*", ability="billing.manage", method="POST"),
        ),
    )
)
```

`auth.authorize()` raises `401 Authentication required` for anonymous requests
and `403 Forbidden` for authenticated denials. `auth.can()` returns a boolean and
still emits `AuthorizationDenied` audit events when denied.

Always use an authorization middleware rule or an explicit `Auth.authorize`
check in the handler. Hiding a route in the UI is not access control.

## Events

`RoleChanged`, `PermissionChanged`, and `AuthorizationDenied` events are emitted
through `SecurityAudit`. Events contain names and ids, never credentials.

## Database models

The package provides generic models: `ApiToken`, `Role`, `Permission`,
`RolePermission`, and `UserRole`. User ids are stored as strings to support
integer or UUID application keys. Add them to the application migration
environment before enabling database-backed RBAC or token storage.

## Limitations

- No policy auto-discovery; register policies explicitly.
- No role hierarchy or wildcard permission language.
- No multi-tenant scoping built in; include tenant ids in abilities/resources.
- Memory RBAC is not distributed.
