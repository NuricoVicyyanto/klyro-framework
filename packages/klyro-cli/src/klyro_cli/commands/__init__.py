from __future__ import annotations

from klyro_cli.commands.about import about_command
from klyro_cli.commands.api import api_docs_command
from klyro_cli.commands.benchmark import benchmark_command
from klyro_cli.commands.database import (
    db_seed_command,
    make_migration_command,
    migrate_command,
    migrate_fresh_command,
    migrate_reset_command,
    migrate_rollback_command,
    migrate_status_command,
)
from klyro_cli.commands.diagnostics import (
    config_check_command,
    db_check_command,
    debug_config_command,
    debug_routes_command,
    doctor_command,
    test_command,
)
from klyro_cli.commands.infrastructure import (
    cache_clear_command,
    queue_failed_command,
    queue_flush_command,
    queue_retry_command,
    queue_work_command,
    schedule_list_command,
    schedule_run_command,
)
from klyro_cli.commands.install import install_command
from klyro_cli.commands.make import (
    make_api_controller_command,
    make_auth_command,
    make_controller_command,
    make_exception_command,
    make_middleware_command,
    make_model_command,
    make_policy_command,
    make_provider_command,
    make_resource_command,
    make_service_command,
)
from klyro_cli.commands.new import new_command
from klyro_cli.commands.route_list import route_list_command
from klyro_cli.commands.serve import serve_command
from klyro_cli.commands.view import (
    assets_build_command,
    assets_dev_command,
    assets_manifest_command,
    make_view_command,
    view_clear_command,
)
from klyro_cli.registry import CommandRegistry

__all__ = ["create_default_registry"]


def create_default_registry() -> CommandRegistry:
    """Build the standard command registry."""
    return CommandRegistry(
        [
            new_command,
            install_command,
            serve_command,
            route_list_command,
            about_command,
            make_controller_command,
            make_service_command,
            make_middleware_command,
            make_provider_command,
            make_exception_command,
            make_model_command,
            make_policy_command,
            make_resource_command,
            make_auth_command,
            make_api_controller_command,
            make_view_command,
            make_migration_command,
            migrate_command,
            migrate_status_command,
            migrate_rollback_command,
            migrate_reset_command,
            migrate_fresh_command,
            db_seed_command,
            cache_clear_command,
            queue_work_command,
            queue_failed_command,
            queue_retry_command,
            queue_flush_command,
            schedule_run_command,
            schedule_list_command,
            api_docs_command,
            test_command,
            doctor_command,
            config_check_command,
            db_check_command,
            debug_routes_command,
            debug_config_command,
            benchmark_command,
            view_clear_command,
            assets_build_command,
            assets_dev_command,
            assets_manifest_command,
        ]
    )
