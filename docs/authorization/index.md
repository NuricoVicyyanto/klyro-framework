# Authorization

Authorization is deny-by-default. Permissions come from RBAC roles; gates and
resource policies may grant or deny explicitly.

```python
from klyro_security import AuthorizationManager, Principal

authorization = AuthorizationManager(store)
principal = Principal(id="1", user=user)

await authorization.create_role("editor")
await authorization.create_permission("posts.update")
await authorization.grant_permission("editor", "posts.update")
await authorization.assign_role("1", "editor")

assert await authorization.can(principal, "posts.update") is True
assert await authorization.can(principal, "posts.delete") is False
```

## Gates

```python
authorization.define("posts.delete", lambda who, resource: who.id == "1")
```

## Policies

```python
class PostPolicy(Policy):
    def update(self, principal: Principal, post: Post) -> bool:
        return post.owner_id == int(principal.id)


authorization.policy(Post, PostPolicy())
```

Policies are authoritative for their resource.

## Middleware

`AuthorizationMiddleware` checks route rules before protected handlers. Use it for
coarse access control and call `authorization.authorize(...)` for resource-level
decisions.

## Denial behavior

- No principal: `401 Authentication required`.
- Authenticated but denied: `403 Forbidden`.
- Audit events record denials without raw credentials.

See the full [authorization guide](../security/authorization.md).
