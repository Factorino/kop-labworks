from functools import partial

from dishka import AsyncContainer, Provider, Scope, make_async_container, provide

from kop.application.commands.system.bootstrap_admin import BootstrapAdmin
from kop.application.commands.system.set_password import SetPassword
from kop.infrastructure.database.migrator import AlembicMigrator
from kop.main.config import Config
from kop.main.di.runtime import RuntimeProvider, database_url
from kop.presentation.cli.commands.database import (
    CreateRevision,
    DowngradeDatabase,
    IMigrator,
    ShowCurrentRevision,
    UpgradeDatabase,
)
from kop.presentation.cli.runner import CliConfigurationError


def create_cli_container(config_path: str | None) -> AsyncContainer:
    """Load settings and assemble the operator command dependencies."""
    try:
        config = Config.load(path=config_path)
    except (OSError, ValueError) as error:
        raise CliConfigurationError(str(error)) from error
    return make_async_container(_CliProvider(), RuntimeProvider(), context={Config: config})


class _CliProvider(Provider):
    upgrade = provide(UpgradeDatabase, scope=Scope.REQUEST)
    downgrade = provide(DowngradeDatabase, scope=Scope.REQUEST)
    revision = provide(CreateRevision, scope=Scope.REQUEST)
    current = provide(ShowCurrentRevision, scope=Scope.REQUEST)
    bootstrap_admin = provide(BootstrapAdmin, scope=Scope.REQUEST)
    set_password = provide(SetPassword, scope=Scope.REQUEST)

    @provide(scope=Scope.APP)
    def migrator(self, config: Config) -> IMigrator:
        return AlembicMigrator(partial(database_url, config.database))
