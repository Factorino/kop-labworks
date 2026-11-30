from collections.abc import Callable, Coroutine, Iterator
from contextlib import contextmanager
from functools import wraps
from typing import Any, NoReturn

from sqlalchemy.exc import OperationalError, SQLAlchemyError
import structlog

from kop.application.errors.common import InternalError
from kop.domain.errors.base import error


__all__: list[str] = [
    "DatabaseUnavailableError",
    "handle_sqlalchemy_error",
    "handle_sqlalchemy_errors",
    "translate_database_errors",
]


@error
class DatabaseUnavailableError(InternalError):
    msg: str = "Cannot connect to PostgreSQL or finish the database operation"


def handle_sqlalchemy_error(exception: SQLAlchemyError) -> NoReturn:
    _logger.error("database.unexpected_error", exc_info=exception)
    if isinstance(exception, OperationalError):
        raise DatabaseUnavailableError from exception
    raise InternalError from exception


def handle_sqlalchemy_errors[**P, R](
    wrapped: Callable[P, Coroutine[Any, Any, R]],
) -> Callable[P, Coroutine[Any, Any, R]]:
    @wraps(wrapped)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        with translate_database_errors():
            return await wrapped(*args, **kwargs)

    return wrapper


@contextmanager
def translate_database_errors() -> Iterator[None]:
    """Translate remaining SQLAlchemy errors and preserve errors mapped by the policy."""
    try:
        yield
    except SQLAlchemyError as exception:
        handle_sqlalchemy_error(exception)


_logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(__name__)
