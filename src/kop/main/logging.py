from functools import partial
from logging.config import dictConfig
from typing import Any, Final

import structlog
from structlog.tracebacks import ExceptionDictTransformer
from structlog.typing import EventDict, Processor, WrappedLogger

from kop.main.config.logging import LoggingConfig
from kop.main.config.service import ServiceConfig


_HANDLER: Final[str] = "stderr"

_SHARED_PROCESSORS: Final[tuple[Processor, ...]] = (
    structlog.contextvars.merge_contextvars,
    structlog.stdlib.add_logger_name,
    structlog.stdlib.add_log_level,
    structlog.processors.TimeStamper(fmt="iso", utc=True),
    structlog.processors.StackInfoRenderer(),
    structlog.processors.UnicodeDecoder(),
)


def build_log_config(config: LoggingConfig, service: ServiceConfig) -> dict[str, Any]:
    """Render standard library and structlog records through the same handler."""
    processors: tuple[Processor, ...] = (
        structlog.stdlib.ProcessorFormatter.remove_processors_meta,
        partial(
            _add_service_fields,
            service=service.name,
            environment=service.environment.value,
            version=service.version,
        ),
    )
    formatters: dict[str, dict[str, Any]] = {
        "json": {
            "()": structlog.stdlib.ProcessorFormatter,
            "foreign_pre_chain": _SHARED_PROCESSORS,
            "processors": (
                *processors,
                structlog.processors.ExceptionRenderer(
                    ExceptionDictTransformer(show_locals=False),
                ),
                structlog.processors.JSONRenderer(sort_keys=True, ensure_ascii=False),
            ),
        },
    }
    console_format: str = "json"
    if not config.json_format:
        console_format = "console"
        formatters[console_format] = {
            "()": structlog.stdlib.ProcessorFormatter,
            "foreign_pre_chain": _SHARED_PROCESSORS,
            "processors": (
                *processors,
                structlog.dev.ConsoleRenderer(
                    colors=False,
                    exception_formatter=structlog.dev.plain_traceback,
                ),
            ),
        }

    handlers: dict[str, dict[str, Any]] = {
        _HANDLER: {
            "class": "logging.StreamHandler",
            "formatter": console_format,
            "level": config.level.value,
            "stream": "ext://sys.stderr",
        },
    }
    if config.file_path is not None:
        config.file_path.parent.mkdir(parents=True, exist_ok=True)
        handlers["file"] = {
            "class": "logging.handlers.WatchedFileHandler",
            "formatter": "json",
            "level": config.level.value,
            "filename": str(config.file_path),
            "encoding": "utf-8",
        }

    handler_names: list[str] = list(handlers)
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": formatters,
        "handlers": handlers,
        "root": {"level": config.level.value, "handlers": handler_names},
        "loggers": {
            "uvicorn": {"level": "NOTSET", "handlers": [], "propagate": True},
            "uvicorn.error": {"level": "NOTSET", "handlers": [], "propagate": True},
            "uvicorn.access": {"handlers": [], "propagate": False},
            # SQLAlchemy's echo flag installs its own stdout handler on an empty logger.
            "sqlalchemy.engine.Engine": {"handlers": handler_names, "propagate": False},
            # Telegram request URLs may carry the bot token.
            "httpx": {"level": "WARNING"},
            "httpcore": {"level": "WARNING"},
        },
    }


def configure_logging(config: LoggingConfig, service: ServiceConfig) -> None:
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            *_SHARED_PROCESSORS,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    dictConfig(build_log_config(config, service))


def _add_service_fields(
    _logger: WrappedLogger,
    _method: str,
    event: EventDict,
    *,
    service: str,
    environment: str,
    version: str,
) -> EventDict:
    event.setdefault("service", service)
    event.setdefault("environment", environment)
    event.setdefault("version", version)
    return event
