from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ValidationError

from klyro import Request
from klyro_view.exceptions import FormValidationError

__all__ = ["Flash", "Form"]

ModelT = TypeVar("ModelT", bound=BaseModel)


def _session(request: Request) -> Any:
    return request.state.get("session")


class Flash:
    """Session-backed flash messages with an ephemeral fallback."""

    KEY = "_flash"

    @classmethod
    def add(cls, request: Request, message: str, *, level: str = "info") -> None:
        session = _session(request)
        if session is None:
            request.state.setdefault("_flash", []).append({"message": message, "level": level})
            return
        messages = session.get(cls.KEY, [])
        if not isinstance(messages, list):
            messages = []
        messages.append({"message": message, "level": level})
        session.set(cls.KEY, messages)

    @classmethod
    def all(cls, request: Request) -> list[dict[str, str]]:
        session = _session(request)
        messages = request.state.get("_flash", []) if session is None else session.get(cls.KEY, [])
        return [dict(item) for item in messages] if isinstance(messages, list) else []

    @classmethod
    def consume(cls, request: Request) -> list[dict[str, str]]:
        messages = cls.all(request)
        session = _session(request)
        if session is None:
            request.state["_flash"] = []
        else:
            session.pop(cls.KEY, None)
        return messages


class Form(Generic[ModelT]):
    """A validated form backed by a Pydantic model."""

    def __init__(
        self,
        *,
        model: type[ModelT] | None = None,
        data: Mapping[str, Any] | None = None,
        errors: Mapping[str, list[str]] | None = None,
        instance: ModelT | None = None,
    ) -> None:
        self.model = model
        self.data = dict(data or {})
        self.errors = {key: list(value) for key, value in (errors or {}).items()}
        self.instance = instance

    @property
    def valid(self) -> bool:
        return not self.errors

    @classmethod
    async def from_request(
        cls,
        request: Request,
        model: type[ModelT],
    ) -> Form[ModelT]:
        raw = cls._raw_data(request)
        try:
            instance = model.model_validate(raw)
        except ValidationError as exc:
            errors: dict[str, list[str]] = {}
            for error in exc.errors(include_url=False):
                key = ".".join(str(part) for part in error["loc"]) or "_form"
                errors.setdefault(key, []).append(str(error["msg"]))
            form = cls(model=model, data=raw, errors=errors)
            form._persist_failure(request)
            return form
        form = cls(model=model, data=instance.model_dump(), instance=instance)
        form._clear_failure(request)
        return form

    @classmethod
    async def validate_or_raise(
        cls,
        request: Request,
        model: type[ModelT],
    ) -> Form[ModelT]:
        form = await cls.from_request(request, model)
        if not form.valid:
            raise FormValidationError(form)
        return form

    def old(self, name: str, default: Any = "") -> Any:
        value: Any = self.data
        for part in name.split("."):
            if not isinstance(value, Mapping) or part not in value:
                return default
            value = value[part]
        return value

    def error(self, name: str) -> str | None:
        messages = self.errors.get(name)
        return None if not messages else messages[0]

    def errors_for(self, name: str) -> list[str]:
        return list(self.errors.get(name, []))

    @staticmethod
    def _raw_data(request: Request) -> dict[str, Any]:
        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type == "application/json":
            if not request.body:
                return {}
            payload = request.json()
            return dict(payload) if isinstance(payload, Mapping) else {}
        return dict(request.form())

    def _persist_failure(self, request: Request) -> None:
        session = _session(request)
        if session is None:
            request.state["_old_input"] = dict(self.data)
            request.state["_form_errors"] = dict(self.errors)
            return
        session.set("_old_input", dict(self.data))
        session.set("_form_errors", dict(self.errors))

    def _clear_failure(self, request: Request) -> None:
        session = _session(request)
        if session is None:
            request.state.pop("_old_input", None)
            request.state.pop("_form_errors", None)
            return
        session.pop("_old_input", None)
        session.pop("_form_errors", None)
