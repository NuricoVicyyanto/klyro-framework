from __future__ import annotations

from pathlib import Path

import httpx
from examples.background_jobs.app import PROCESSED
from examples.background_jobs.app import app as jobs_app
from examples.full_stack.app import app as full_stack_app
from examples.hello_world.app import app as hello_app
from examples.rest_api.app import app as rest_app

ROOT = Path(__file__).resolve().parents[2]


async def _client(app):  # type: ignore[no-untyped-def]
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    )


async def test_hello_world_example() -> None:
    async with await _client(hello_app) as client:
        home = await client.get("/")
        greeting = await client.get("/hello/Ada")

    assert home.status_code == 200
    assert home.text == "Hello, Klyro!"
    assert greeting.json() == {"message": "Hello, Ada!"}


async def test_rest_api_example() -> None:
    async with await _client(rest_app) as client:
        listing = await client.get("/api/users")
        single = await client.get("/api/users/1")
        missing = await client.get("/api/users/999")
        document = await client.get("/api/openapi.json")

    assert listing.status_code == 200
    assert listing.json()["meta"]["total"] == 2
    assert listing.json()["data"][0]["email"] == "ada@example.com"
    assert single.json()["name"] == "Ada Lovelace"
    assert missing.status_code == 404
    assert document.json()["openapi"] == "3.1.0"


async def test_full_stack_example() -> None:
    async with await _client(full_stack_app) as client:
        page = await client.get("/")
        api = await client.get("/api")

    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    assert "Klyro Full Stack" in page.text
    assert "<strong>full-stack-example</strong>" in page.text
    assert api.json() == {"ok": True, "framework": "Klyro"}


async def test_background_jobs_example() -> None:
    PROCESSED.clear()
    async with await _client(jobs_app) as client:
        dispatched = await client.post("/jobs", json={"name": "welcome"})
        before = await client.get("/jobs")
        run = await client.post("/jobs/run")
        after = await client.get("/jobs")

    assert dispatched.status_code == 200
    assert dispatched.json()["id"]
    assert before.json()["pending"] == 1
    assert run.json() == {"processed": 1}
    assert after.json()["processed"] == ["welcome"]


def test_examples_have_readmes_and_no_production_secrets() -> None:
    for example in ("hello_world", "rest_api", "full_stack", "background_jobs"):
        readme = ROOT / "examples" / example / "README.md"
        assert readme.is_file()
        text = readme.read_text(encoding="utf-8")
        assert "APP_KEY=" not in text
        assert "password=" not in text.lower()
