from __future__ import annotations

from pathlib import Path

from klyro import Application, Request
from klyro_database import (
    Base,
    Boolean,
    DatabaseManager,
    DatabaseServiceProvider,
    Mapped,
    Model,
    String,
    mapped_column,
)
from klyro_security import (
    ApiToken,
    Argon2PasswordHasher,
    Auth,
    AuthorizationManager,
    DatabaseAuthorizationStore,
    DatabaseTokenStore,
    DatabaseUserProvider,
    PasswordConfig,
    SecurityServiceProvider,
    SessionManager,
    TokenManager,
    UserProvider,
)


class SecurityUser(Model):
    __tablename__ = "security_test_users"

    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


async def _database(tmp_path: Path) -> DatabaseManager:
    manager = DatabaseManager.from_config(
        {"url": f"sqlite+aiosqlite:///{tmp_path / 'security.db'}"}
    )
    await manager.start()
    async with manager.engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    return manager


async def _user(
    manager: DatabaseManager,
    *,
    email: str = "ada@example.com",
    password: str = "correct horse battery staple",
) -> SecurityUser:
    hasher = Argon2PasswordHasher(
        PasswordConfig(time_cost=1, memory_cost=8192, parallelism=1, hash_len=16, salt_len=8)
    )
    async with manager.transaction() as session:
        return await session.query(SecurityUser).create(
            email=email,
            password_hash=await hasher.hash(password),
            is_active=True,
        )


async def test_database_user_provider_password_update_and_session(tmp_path: Path) -> None:
    manager = await _database(tmp_path)
    try:
        user = await _user(manager)
        provider = DatabaseUserProvider(manager, SecurityUser)
        found = await provider.retrieve_by_identifier("ada@example.com")
        assert found is not None
        assert provider.user_id(found) == str(user.id)
        assert provider.is_active(found)

        hasher = Argon2PasswordHasher(
            PasswordConfig(time_cost=1, memory_cost=8192, parallelism=1, hash_len=16, salt_len=8)
        )
        assert await hasher.verify(
            provider.password_hash(found) or "", "correct horse battery staple"
        )
        await provider.set_password_hash(found, await hasher.hash("new-password"))
        refreshed = await provider.retrieve_by_id(str(user.id))
        assert await hasher.verify(provider.password_hash(refreshed) or "", "new-password")
        assert await provider.retrieve_by_id("99999") is None
    finally:
        await manager.close()


async def test_database_token_store_hashes_and_revokes(tmp_path: Path) -> None:
    manager = await _database(tmp_path)
    try:
        store = DatabaseTokenStore(manager)
        tokens = TokenManager(store)
        issued = await tokens.issue("1", name="api")
        assert await tokens.authenticate(issued.raw) is not None
        async with manager.session() as session:
            row = (
                await session.query(ApiToken)
                .where(ApiToken.token_id == issued.record.token_id)
                .first()
            )
            assert row is not None
            assert row.token_hash != issued.raw
            assert issued.raw not in row.token_hash
        assert await tokens.revoke(issued.record.token_id)
        assert await tokens.authenticate(issued.raw) is None
        assert await tokens.revoke_for_user("1") == 0
    finally:
        await manager.close()


async def test_database_authorization_store(tmp_path: Path) -> None:
    manager = await _database(tmp_path)
    try:
        authorization = AuthorizationManager(DatabaseAuthorizationStore(manager))
        await authorization.create_role("admin")
        await authorization.create_permission("users.update")
        await authorization.create_permission("users.delete")
        await authorization.grant_permission("admin", "users.update")
        await authorization.assign_role("1", "admin")
        assert await authorization.roles_for("1") == frozenset({"admin"})
        assert await authorization.permissions_for("1") == frozenset({"users.update"})
        await authorization.revoke_role("1", "admin")
        assert await authorization.permissions_for("1") == frozenset()
    finally:
        await manager.close()


async def test_security_provider_registers_services_and_authenticates(
    tmp_path: Path,
) -> None:
    manager = await _database(tmp_path)
    user = await _user(manager)
    provider = DatabaseUserProvider(manager, SecurityUser)
    app = Application(
        config={
            "database": {"url": f"sqlite+aiosqlite:///{tmp_path / 'security.db'}"},
            "security": {
                "csrf": {"enabled": "false"},
                "rate_limit": {"enabled": "false"},
                "tokens": {"store": "memory"},
                "authorization_store": "memory",
                "session": {"lifetime": "60"},
            },
        }
    )
    app.container.instance(UserProvider, provider)
    app.register_providers(DatabaseServiceProvider, SecurityServiceProvider)
    await app.start()
    try:
        auth = app.container.resolve(Auth)
        principal = await auth.login(
            Request(),
            "ada@example.com",
            "correct horse battery staple",
        )
        assert principal.id == str(user.id)
        request = Request()
        await auth.login(request, "ada@example.com", "correct horse battery staple")
        assert await auth.check(request) is True
        assert await auth.user(request) is not None
        assert await auth.can(request, "users.update") is False
        issued = await auth.issue_token(request, str(user.id))
        token_principal = await auth.authenticate(
            Request(headers={"authorization": f"Bearer {issued.raw}"})
        )
        assert token_principal is not None
        assert app.container.resolve(SessionManager).config.lifetime == 60

        @app.post("/login")
        async def login(request: Request) -> dict[str, bool]:
            await auth.login(request, "ada@example.com", "correct horse battery staple")
            return {"ok": True}

        @app.get("/me")
        async def me(request: Request) -> dict[str, str]:
            user = await auth.user(request)
            return {"id": "" if user is None else str(user.id)}

        login_response = await app.handle_request(Request(method="POST", path="/login"))
        assert login_response.status_code == 200
        cookie = login_response.headers["set-cookie"].split(";", 1)[0]
        me_response = await app.handle_request(Request(path="/me", headers={"cookie": cookie}))
        assert me_response.status_code == 200
        assert me_response.body == b'{"id":"' + str(user.id).encode() + b'"}'
    finally:
        await app.shutdown()
        await manager.close()
