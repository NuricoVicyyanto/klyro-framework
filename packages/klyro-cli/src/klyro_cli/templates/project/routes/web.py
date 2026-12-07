from __future__ import annotations

from klyro import Application

from app.controllers.home_controller import HomeController


def register_routes(app: Application) -> None:
    """Register the application's HTTP routes."""
    app.controller_action("GET", "/", HomeController, "index", name="home")
    app.controller_action("GET", "/api", HomeController, "api", name="api.info")
    app.controller_action("GET", "/health", HomeController, "health", name="health")
    app.controller_action("GET", "/health/ready", HomeController, "readiness", name="health.ready")
    app.controller_action("GET", "/health/live", HomeController, "liveness", name="health.live")
    app.controller_action("POST", "/echo", HomeController, "echo", name="echo")
    app.controller_action("GET", "/hello/{name}", HomeController, "greet", name="greet")
