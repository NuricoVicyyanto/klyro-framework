from __future__ import annotations

import ipaddress
import secrets
from collections.abc import Iterable
from urllib.parse import urlsplit

from klyro import Request

__all__ = [
    "client_ip",
    "generate_csrf_token",
    "host_allowed",
    "is_safe_redirect",
    "request_is_secure",
    "verify_csrf_token",
]


def _strip_port(host: str) -> str:
    value = host.strip().lower()
    if value.startswith("["):
        end = value.find("]")
        return value[1:end] if end != -1 else value
    if value.count(":") == 1:
        return value.split(":", 1)[0]
    return value


def host_allowed(host: str, patterns: Iterable[str]) -> bool:
    """Validate a Host header against exact and ``*.example.com`` patterns."""
    if not host:
        return False
    allowed = tuple(pattern.strip().lower() for pattern in patterns if pattern.strip())
    if not allowed:
        return True
    if "*" in allowed:
        return True
    candidate = _strip_port(host)
    for pattern in allowed:
        if pattern.startswith("*."):
            suffix = pattern[1:]
            if candidate.endswith(suffix) and candidate != suffix[1:]:
                return True
        elif candidate == _strip_port(pattern):
            return True
    return False


def client_ip(request: Request, trusted_proxies: Iterable[str] = ()) -> str:
    """Return the direct client or a forwarded address from a trusted proxy."""
    direct = request.client[0] if request.client else "unknown"
    trusted = tuple(proxy for proxy in trusted_proxies if proxy)
    if not trusted:
        return direct
    try:
        peer = ipaddress.ip_address(direct)
        trusted_networks = [ipaddress.ip_network(proxy, strict=False) for proxy in trusted]
    except ValueError:
        return direct
    if not any(peer in network for network in trusted_networks):
        return direct
    forwarded = request.headers.get("x-forwarded-for", "")
    if not forwarded:
        return direct
    candidate = forwarded.split(",", 1)[0].strip()
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return direct


def request_is_secure(request: Request, trusted_proxies: Iterable[str] = ()) -> bool:
    if request.scheme == "https":
        return True
    if not trusted_proxies:
        return False
    direct = request.client[0] if request.client else ""
    try:
        peer = ipaddress.ip_address(direct)
        trusted_networks = [
            ipaddress.ip_network(proxy, strict=False) for proxy in trusted_proxies if proxy
        ]
    except ValueError:
        return False
    if not any(peer in network for network in trusted_networks):
        return False
    return request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip() == "https"


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def verify_csrf_token(expected: str | None, supplied: str | None) -> bool:
    if not expected or not supplied:
        return False
    return secrets.compare_digest(str(expected), str(supplied))


def is_safe_redirect(
    target: str,
    *,
    allowed_hosts: Iterable[str] = (),
    require_https: bool = False,
) -> bool:
    """Reject redirects that leave an explicitly allowed host or use unsafe schemes."""
    if not isinstance(target, str) or not target or any(ch in target for ch in "\r\n\t\\"):
        return False
    lowered = target.strip().lower()
    if lowered.startswith(("javascript:", "data:", "vbscript:", "file:")):
        return False
    if target.startswith("//"):
        return False
    parts = urlsplit(target)
    if parts.scheme:
        if parts.scheme not in {"http", "https"}:
            return False
        if require_https and parts.scheme != "https":
            return False
        if not parts.hostname:
            return False
        hosts = tuple(allowed_hosts)
        return bool(hosts) and host_allowed(parts.hostname, hosts)
    if parts.netloc:
        return False
    return target.startswith("/") or not target.startswith(("http:", "https:"))
