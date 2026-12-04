from __future__ import annotations

from klyro import Application

from app.controllers.home_controller import HomeController


def register_routes(app: Application) -> None:
    """Register the application's HTTP routes."""
    app.controller("/", HomeController, only=("index",))
    app.controller_action("GET", "/api", HomeController, "api")
    app.controller_action("GET", "/health", HomeController, "health")
    app.controller_action("POST", "/echo", HomeController, "echo")
    app.controller_action("GET", "/hello/{name}", HomeController, "greet")
