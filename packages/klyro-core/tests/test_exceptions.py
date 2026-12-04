from __future__ import annotations

import pytest

from klyro import (
    HTTPException,
    KlyroError,
    MethodNotAllowedError,
    NotFoundError,
)


def test_http_exception_defaults_to_reason_phrase() -> None:
    exc = HTTPException(403)

    assert exc.status_code == 403
    assert exc.detail == "Forbidden"
    assert exc.headers == {}
    assert isinstance(exc, KlyroError)


def test_http_exception_accepts_custom_detail_and_headers() -> None:
    exc = HTTPException(409, {"conflict": True}, headers={"X-Reason": "duplicate"})

    assert exc.status_code == 409
    assert exc.detail == {"conflict": True}
    assert exc.headers == {"X-Reason": "duplicate"}


@pytest.mark.parametrize("status_code", [200, 302, 399, 600])
def test_http_exception_rejects_non_error_status(status_code: int) -> None:
    with pytest.raises(ValueError, match="between 400 and 599"):
        HTTPException(status_code)


def test_not_found_defaults() -> None:
    exc = NotFoundError()

    assert exc.status_code == 404
    assert exc.detail == "Not Found"


def test_method_not_allowed_builds_allow_header() -> None:
    exc = MethodNotAllowedError(["post", "GET", "GET"])

    assert exc.status_code == 405
    assert exc.allowed_methods == ("GET", "POST")
    assert exc.headers == {"Allow": "GET, POST"}


def test_application_and_provider_exception_hierarchy() -> None:
    from klyro import (
        ApplicationError,
        ControllerError,
        HandlerError,
        ProviderDependencyError,
        ProviderError,
        ProviderRegistrationError,
    )

    assert issubclass(ApplicationError, KlyroError)
    assert issubclass(HandlerError, ApplicationError)
    assert issubclass(ControllerError, ApplicationError)
    assert issubclass(ProviderError, ApplicationError)
    assert issubclass(ProviderRegistrationError, ProviderError)
    assert issubclass(ProviderDependencyError, ProviderError)
