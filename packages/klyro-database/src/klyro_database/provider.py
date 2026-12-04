from __future__ import annotations

from klyro import Application, ServiceProvider
from klyro_database.connection import DatabaseManager

__all__ = ["DatabaseServiceProvider"]


class DatabaseServiceProvider(ServiceProvider):
    """Register and lifecycle-manage a database manager for an application.

    The manager is a singleton in the application container. Sessions are never
    registered as singletons: callers create isolated sessions through
    ``manager.session()`` or ``manager.transaction()``.
    """

    def __init__(self, app: Application) -> None:
        super().__init__(app)
        self.manager = self.create_manager(app)

    def create_manager(self, app: Application) -> DatabaseManager:
        """Create a manager; override to customize pool or connection options."""
        health_check = app.config.get_bool("database.health_check_on_startup", False)
        return DatabaseManager.from_config(
            app.config,
            environment=app.environment,
            health_check_on_startup=health_check,
        )

    def register(self) -> None:
        """Register the manager and a shutdown hook."""
        self.app.container.instance(DatabaseManager, self.manager)
        self.app.on_shutdown(self._shutdown)

    async def boot(self) -> None:
        """Validate drivers and create engines after startup hooks."""
        await self.manager.start()

    async def _shutdown(self) -> None:
        await self.manager.close()
