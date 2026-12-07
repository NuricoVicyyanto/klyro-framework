"""Minimal Klyro application."""

from __future__ import annotations

from klyro import Application, JSONResponse, TextResponse

app = Application()


@app.get("/")
async def home() -> TextResponse:
    return TextResponse("Hello, Klyro!")


@app.get("/hello/{name}")
async def hello(name: str) -> JSONResponse:
    return JSONResponse({"message": f"Hello, {name}!"})
