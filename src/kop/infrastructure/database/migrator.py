from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import Final

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.util.exc import CommandError
from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool

from kop.domain.errors.base import AppError, error
from kop.infrastructure.database.common.errors.handler import translate_database_errors


MIGRATION_URL_FACTORY: Final = "kop_url_factory"

_SCRIPT_LOCATION: Final[str] = f"{__package__}:migrations"
_FILE_TEMPLATE: Final = (
    "%%(year)d_%%(month).2d_%%(day).2d_%%(hour).2d%%(minute).2d-%%(rev)s_%%(slug)s"
)


@error
class MigrationError(AppError):
    msg: str = "Database migration failed"


class AlembicMigrator:
    def __init__(self, get_url: Callable[[], URL]) -> None:
        self._get_url: Callable[[], URL] = get_url

    def upgrade(self, revision: str) -> None:
        with _report_migration_errors():
            command.upgrade(self._config(), revision)

    def downgrade(self, revision: str) -> None:
        with _report_migration_errors():
            command.downgrade(self._config(), revision)

    def revision(self, message: str, *, autogenerate: bool) -> None:
        """Write a revision, connecting to PostgreSQL only for autogeneration."""
        with _report_migration_errors():
            command.revision(self._config(), message=message, autogenerate=autogenerate)

    def current(self) -> str | None:
        with _report_migration_errors():
            engine: Engine = create_engine(self._get_url(), poolclass=NullPool)
            try:
                with engine.connect() as connection:
                    return MigrationContext.configure(connection).get_current_revision()
            finally:
                engine.dispose()

    def _config(self) -> Config:
        config: Config = Config()
        config.set_main_option("script_location", _SCRIPT_LOCATION)
        config.set_main_option("file_template", _FILE_TEMPLATE)
        config.attributes[MIGRATION_URL_FACTORY] = self._get_url
        return config


@contextmanager
def _report_migration_errors() -> Generator[None]:
    with translate_database_errors():
        try:
            yield
        except CommandError as error:
            raise MigrationError(msg=str(error), fmt=False) from error
