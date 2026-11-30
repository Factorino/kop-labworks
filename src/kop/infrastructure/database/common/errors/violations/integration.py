from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine

from kop.infrastructure.database.common.errors.violations.parser import Backend


if TYPE_CHECKING:
    from collections.abc import Iterable

    from sqlalchemy import MetaData
    from sqlalchemy.engine import Engine
    from sqlalchemy.engine.interfaces import Dialect, ExceptionContext
    from sqlalchemy.orm import DeclarativeBase

    from kop.infrastructure.database.common.errors.violations.policy import ErrorPolicy


def backend_of(dialect: Dialect) -> Backend:
    """Detect MariaDB even when a `mysql://` URL reports the dialect as MySQL."""
    name: str = "mariadb" if getattr(dialect, "is_mariadb", False) else dialect.name
    return Backend(name=name, driver=dialect.driver)


def install(engine: Engine | AsyncEngine, policy: ErrorPolicy) -> None:
    """Install a SQLAlchemy error hook that replaces failures recognized by the policy."""
    target: Engine = engine.sync_engine if isinstance(engine, AsyncEngine) else engine

    @event.listens_for(target, "handle_error")
    def _translate(context: ExceptionContext) -> BaseException | None:
        error: BaseException = context.sqlalchemy_exception or context.original_exception
        return policy.translate(error, backend_of(context.dialect))


def entities_from(base: type[DeclarativeBase], attribute: str = "__entity__") -> dict[str, str]:
    """Read entity names from the selected attribute on each mapped model."""
    mappers: Iterable[Any] = base.registry.mappers
    names: dict[str, str] = {}
    for mapper in mappers:
        entity: object = getattr(mapper.class_, attribute, None)
        if isinstance(entity, str) and mapper.local_table is not None:
            names[mapper.local_table.name] = entity
    return names


def metadata_of(base: type[DeclarativeBase]) -> MetaData:
    return base.metadata
