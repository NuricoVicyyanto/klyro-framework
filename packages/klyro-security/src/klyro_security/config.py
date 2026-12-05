from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from klyro import Config
from klyro_security.exceptions import SecurityError


def _namespace(config: Config, name: str) -> dict[str, Any]:
    if name not in config:
        return {}
    try:
        return config.namespace(name).to_dict()
    except Exception as exc:
        raise SecurityError(f"Invalid {name} configuration namespace") from exc


def _validation_error(namespace: str, exc: ValidationError) -> SecurityError:
    details = "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
        for error in exc.errors(include_url=False)
    )
    return SecurityError(f"Invalid {namespace} configuration: {details}")


def _bool(value: Any) -> Any:
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "on"}:
            return True
        if lowered in {"0", "false", "no", "off", ""}:
            return False
    return value


class PasswordConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    time_cost: int = Field(default=3, ge=1, le=10)
    memory_cost: int = Field(default=65536, ge=8)
    parallelism: int = Field(default=4, ge=1, le=16)
    hash_len: int = Field(default=32, ge=16, le=64)
    salt_len: int = Field(default=16, ge=8, le=64)


class SessionConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    driver: Literal["memory", "redis"] = "memory"
    cookie_name: str = "klyro_session"
    cookie_path: str = "/"
    cookie_domain: str | None = None
    cookie_secure: bool = False
    cookie_httponly: bool = True
    cookie_same_site: Literal["lax", "strict", "none"] = "lax"
    lifetime: float = Field(default=7200, gt=0)
    idle_timeout: float = Field(default=1800, gt=0)
    redis_url: str | None = None
    prefix: str = "klyro:session:"

    @field_validator("cookie_secure", "cookie_httponly", mode="before")
    @classmethod
    def coerce_bool(cls, value: Any) -> Any:
        return _bool(value)

    @field_validator("cookie_name")
    @classmethod
    def valid_cookie_name(cls, value: str) -> str:
        if not value or any(ch in value for ch in "=;,\r\n\t "):
            raise ValueError("cookie_name must be a valid cookie token")
        return value

    @field_validator("cookie_same_site", mode="before")
    @classmethod
    def normalize_same_site(cls, value: Any) -> Any:
        return str(value).strip().lower()


class TokenConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    store: Literal["memory", "database"] = "memory"
    default_lifetime: float | None = Field(default=30 * 24 * 3600, gt=0)
    prefix: str = "kt"


class PasswordResetConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    store: Literal["memory", "redis"] = "memory"
    lifetime: float = Field(default=1800, gt=0)
    redis_url: str | None = None
    prefix: str = "klyro:reset:"


class CsrfConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    enabled: bool = True
    field_name: str = "_csrf_token"
    header_name: str = "x-csrf-token"
    token_key: str = "csrf_token"
    safe_methods: tuple[str, ...] = ("GET", "HEAD", "OPTIONS", "TRACE")
    exempt_paths: tuple[str, ...] = ()

    @field_validator("enabled", mode="before")
    @classmethod
    def coerce_bool(cls, value: Any) -> Any:
        return _bool(value)


class CorsConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    allowed_origins: tuple[str, ...] = ()
    allow_credentials: bool = False
    allowed_methods: tuple[str, ...] = ("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")
    allowed_headers: tuple[str, ...] = ("Accept", "Content-Type", "Authorization", "X-CSRF-Token")
    expose_headers: tuple[str, ...] = ()
    max_age: int = Field(default=600, ge=0)

    @field_validator("allow_credentials", mode="before")
    @classmethod
    def coerce_bool(cls, value: Any) -> Any:
        return _bool(value)

    @field_validator("allowed_origins")
    @classmethod
    def validate_origins(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized: list[str] = []
        for value in values:
            origin = value.strip()
            if not origin:
                continue
            if origin == "*":
                normalized.append(origin)
                continue
            if origin.endswith("/"):
                origin = origin[:-1]
            if not origin.startswith(("http://", "https://")):
                raise ValueError("allowed origins must start with http:// or https://")
            if any(ch in origin for ch in "\r\n"):
                raise ValueError("allowed origins cannot contain newlines")
            normalized.append(origin)
        if "*" in normalized and len(normalized) > 1:
            raise ValueError("wildcard origin cannot be combined with explicit origins")
        return tuple(dict.fromkeys(normalized))

    @field_validator("allowed_methods", "allowed_headers", "expose_headers")
    @classmethod
    def normalize_names(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(dict.fromkeys(value.strip() for value in values if value.strip()))

    @model_validator(mode="after")
    def reject_wildcard_credentials(self) -> CorsConfig:
        if self.allow_credentials and "*" in self.allowed_origins:
            raise ValueError("wildcard CORS origins cannot be used with credentials")
        return self


class RateLimitConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    enabled: bool = True
    driver: Literal["memory", "redis"] = "memory"
    limit: int = Field(default=120, ge=1)
    window: float = Field(default=60, gt=0)
    login_limit: int = Field(default=5, ge=1)
    login_window: float = Field(default=300, gt=0)
    redis_url: str | None = None
    prefix: str = "klyro:ratelimit:"

    @field_validator("enabled", mode="before")
    @classmethod
    def coerce_bool(cls, value: Any) -> Any:
        return _bool(value)


class SecurityHeadersConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    enabled: bool = True
    frame_options: str = "DENY"
    content_type_options: bool = True
    referrer_policy: str = "strict-origin-when-cross-origin"
    permissions_policy: str = "camera=(), microphone=(), geolocation=()"
    content_security_policy: str | None = "default-src 'self'; style-src 'self' 'unsafe-inline'"
    hsts_max_age: int = Field(default=31536000, ge=0)

    @field_validator("enabled", "content_type_options", mode="before")
    @classmethod
    def coerce_bool(cls, value: Any) -> Any:
        return _bool(value)


class SecurityConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    enabled: bool = True
    user_model: str | None = None
    user_id_field: str = "id"
    user_identifier_field: str = "email"
    user_password_field: str = "password_hash"
    user_active_field: str | None = "is_active"
    database_connection: str | None = None
    authorization_store: Literal["memory", "database"] = "memory"
    superuser_permission: str | None = None
    trusted_hosts: tuple[str, ...] = ()
    trusted_proxies: tuple[str, ...] = ()
    session: SessionConfig = Field(default_factory=SessionConfig)
    password: PasswordConfig = Field(default_factory=PasswordConfig)
    tokens: TokenConfig = Field(default_factory=TokenConfig)
    reset: PasswordResetConfig = Field(default_factory=PasswordResetConfig)
    csrf: CsrfConfig = Field(default_factory=CsrfConfig)
    cors: CorsConfig = Field(default_factory=CorsConfig)
    rate_limit: RateLimitConfig = Field(default_factory=RateLimitConfig)
    security_headers: SecurityHeadersConfig = Field(default_factory=SecurityHeadersConfig)

    @field_validator("enabled", mode="before")
    @classmethod
    def coerce_bool(cls, value: Any) -> Any:
        return _bool(value)

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> SecurityConfig:
        try:
            return cls.model_validate(dict(values))
        except ValidationError as exc:
            raise _validation_error("security", exc) from exc

    @classmethod
    def from_config(cls, config: Config) -> SecurityConfig:
        return cls.from_mapping(_namespace(config, "security"))
