from functools import partial

from dishka import AsyncContainer, BaseScope, Provider, Scope, provide, provide_all
from dishka.dependency_source import CompositeDependencySource

from kop.application.commands.system.bootstrap_admin import BootstrapAdmin
from kop.application.commands.system.set_password import SetPassword
from kop.infrastructure.database.migrator import AlembicMigrator
from kop.main.config.config import Config
from kop.main.config.database import DatabaseConfig
from kop.main.di.container import create_container as assemble_container
from kop.main.di.providers.auth import AuthProvider
from kop.main.di.providers.database import database_url
from kop.main.di.providers.repositories import RepositoriesProvider
from kop.main.logging import configure_logging
from kop.presentation.cli.commands.database import (
    CreateRevision,
    DowngradeDatabase,
    IMigrator,
    ShowCurrentRevision,
    UpgradeDatabase,
)
from kop.presentation.cli.runner import CliConfigurationError


def create_cli_container(config_path: str | None) -> AsyncContainer:
    try:
        config: Config = Config.load(path=config_path)
    except (OSError, ValueError) as error:
        raise CliConfigurationError(str(error)) from error
    configure_logging(config.logging, config.service)
    return assemble_container(config, AuthProvider(), RepositoriesProvider(), _CliProvider())


class _CliProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    commands: CompositeDependencySource = provide_all(
        UpgradeDatabase,
        DowngradeDatabase,
        CreateRevision,
        ShowCurrentRevision,
        BootstrapAdmin,
        SetPassword,
    )

    @provide(scope=Scope.APP)
    def migrator(self, config: DatabaseConfig) -> IMigrator:
        return AlembicMigrator(partial(database_url, config))
