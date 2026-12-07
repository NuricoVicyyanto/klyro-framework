from __future__ import annotations

from dataclasses import dataclass

from klyro import Application
from klyro_testing import KlyroTestCase, override_dependency


@dataclass
class Greeting:
    text: str = "original"


class GreetingCase(KlyroTestCase):
    def create_app(self) -> Application:
        app = Application()

        @app.get("/greeting")
        async def greeting() -> dict[str, str]:
            return {"text": app.container.resolve(Greeting).text}

        return app


async def test_dependency_overrides_and_container_diagnostics() -> None:
    case = GreetingCase()
    app = case.get_app()
    app.container.instance(Greeting, Greeting())

    async with case.client() as client:
        assert (await client.get("/greeting")).json() == {"text": "original"}
        with case.override(Greeting, Greeting("overridden")):
            assert (await client.get("/greeting")).json() == {"text": "overridden"}
        with override_dependency(app, Greeting, Greeting("context")):
            assert (await client.get("/greeting")).json() == {"text": "context"}
        assert (await client.get("/greeting")).json() == {"text": "original"}
        assert any("Greeting" in key for key in app.container.binding_keys)
