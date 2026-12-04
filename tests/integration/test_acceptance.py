from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from klyro import __version__


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _cli(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "klyro_cli.main", *args],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_cli_version_and_about(generated_project: Path) -> None:
    version = _cli(generated_project, "--version")
    about = _cli(generated_project, "about")

    assert version.returncode == 0
    assert version.stdout.strip() == f"Klyro {__version__}"
    assert about.returncode == 0
    assert f"Klyro {__version__}" in about.stdout
    assert "Python" in about.stdout


def test_cli_route_list(generated_project: Path) -> None:
    result = _cli(generated_project, "route:list")

    assert result.returncode == 0, result.stderr
    assert "METHOD" in result.stdout
    assert "GET" in result.stdout
    assert "POST" in result.stdout
    assert "/echo" in result.stdout


@pytest.fixture
def served_application(generated_project: Path) -> Iterator[tuple[str, subprocess.Popen[str]]]:
    port = _free_port()
    environment = os.environ.copy()
    environment["PYTHONPATH"] = (
        str(generated_project) + os.pathsep + environment.get("PYTHONPATH", "")
    )
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "klyro_cli.main",
            "serve",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=generated_project,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 20
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            output = process.stdout.read() if process.stdout is not None else ""
            pytest.fail(f"klyro serve exited early:\n{output}")
        try:
            response = httpx.get(base_url + "/", timeout=1.0)
            if response.status_code == 200:
                break
        except httpx.HTTPError as exc:
            last_error = exc
        time.sleep(0.1)
    else:
        pytest.fail(f"klyro serve did not become ready: {last_error}")

    try:
        yield base_url, process
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
        if process.stdout is not None:
            process.stdout.close()


def test_klyro_serve_serves_http_requests(
    served_application: tuple[str, subprocess.Popen[str]],
) -> None:
    base_url, _ = served_application

    with httpx.Client(base_url=base_url, timeout=5.0) as client:
        home = client.get("/")
        api = client.get("/api")
        echo = client.post("/echo", json={"from": "acceptance"})
        missing = client.get("/missing")

    assert home.status_code == 200
    assert home.headers["content-type"].startswith("text/html")
    assert "hello-world" in home.text
    assert home.headers["x-request-id"]
    assert api.json()["name"] == "hello-world"
    assert echo.status_code == 200
    assert echo.json() == {"received": {"from": "acceptance"}}
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Not Found"}
