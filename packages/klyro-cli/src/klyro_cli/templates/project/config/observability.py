from __future__ import annotations

import os

CONFIG: dict[str, object] = {
    "json_logging": os.getenv("LOG_JSON", "true"),
    "log_level": os.getenv("LOG_LEVEL", "INFO"),
    "metrics_enabled": os.getenv("METRICS_ENABLED", "true"),
    "tracing_enabled": os.getenv("TRACING_ENABLED", "false"),
    "service_name": os.getenv("SERVICE_NAME", "__PROJECT_NAME__"),
    "health_on_startup": os.getenv("HEALTH_ON_STARTUP", "false"),
    "request_middleware": os.getenv("REQUEST_OBSERVABILITY", "true"),
}
