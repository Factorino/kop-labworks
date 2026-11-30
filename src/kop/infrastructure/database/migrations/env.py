from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from kop.infrastructure.database.migrator import MIGRATION_URL_FACTORY
from kop.infrastructure.database.models import BaseORM
from kop.infrastructure.database.models.types import FlagType


if TYPE_CHECKING:
    from alembic.autogenerate.api import AutogenContext
    from sqlalchemy.engine import URL, Engine


def run_migrations() -> None:
    get_url: object = context.config.attributes.get(MIGRATION_URL_FACTORY)
    if not callable(get_url):
        raise TypeError("Run migrations through kop-cli db")
    url: URL = get_url()
    engine: Engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=BaseORM.metadata,
                compare_type=True,
                compare_server_default=True,
                render_item=_render_item,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


def _render_item(type_: str, obj: object, _context: AutogenContext) -> str | Literal[False]:
    if type_ == "type" and isinstance(obj, FlagType):
        return "sa.Integer()"
    return False


run_migrations()
