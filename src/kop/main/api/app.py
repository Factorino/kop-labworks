import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from typing import TYPE_CHECKING

from dishka.integrations.fastapi import setup_dishka
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from kop.domain.errors.base import AppError
from kop.infrastructure.notifications.pg_listener import PgAdminEventHub, listen
from kop.infrastructure.notifications.pg_notifier import ADMIN_EVENTS_CHANNEL
from kop.main.api.container import create_container
from kop.main.config.config import Config
from kop.main.config.database import DatabaseConfig
from kop.main.di.providers.database import database_conninfo
from kop.main.logging import configure_logging
from kop.presentation.api.handlers.error import error_handler
from kop.presentation.api.middlewares.error import ErrorMiddleware
from kop.presentation.api.middlewares.tracing import TracingMiddleware
from kop.presentation.api.routes import router
from kop.presentation.api.security.csrf import CSRF_HEADER_NAME, CsrfProtector


if TYPE_CHECKING:
    from dishka import AsyncContainer

    from kop.main.config.api import APIConfig


def app_factory() -> FastAPI:
    config: Config = Config.load()
    configure_logging(config.logging, config.service)
    return create_app(config)


def create_app(config: Config) -> FastAPI:
    api: APIConfig = config.api
    app: FastAPI = FastAPI(
        title=config.service.title,
        version=config.service.version,
        debug=config.service.debug,
        docs_url=api.docs_url,
        openapi_url=api.openapi_url,
        redoc_url=api.redoc_url,
        lifespan=_lifespan,
    )

    app.add_middleware(ErrorMiddleware, debug=config.service.debug)
    app.add_middleware(
        TracingMiddleware,
        header=api.trace_header,
        required=api.require_trace_id,
        untraced_paths=frozenset(
            filter(None, ("/", "/health", "/ready", api.docs_url, api.openapi_url, api.redoc_url))
        ),
    )

    setup_dishka(create_container(config), app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.session.trusted_origins,
        allow_credentials=True,
        allow_methods=("GET", "POST", "PUT", "PATCH", "DELETE"),
        allow_headers=("Content-Type", CSRF_HEADER_NAME, api.trace_header),
        expose_headers=(api.trace_header,),
        max_age=api.cors_max_age_seconds,
    )

    app.add_exception_handler(AppError, error_handler)
    app.include_router(router)
    return app


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncGenerator[None]:
    container: AsyncContainer = app.state.dishka_container
    try:
        hub: PgAdminEventHub = await container.get(PgAdminEventHub)
        database: DatabaseConfig = await container.get(DatabaseConfig)
        conninfo: str = database_conninfo(database)
        await container.get(CsrfProtector)
        listener: asyncio.Task[None] = asyncio.create_task(
            listen(conninfo, (ADMIN_EVENTS_CHANNEL,), hub.dispatch)
        )

        try:
            yield
        finally:
            listener.cancel()
            with suppress(asyncio.CancelledError):
                await listener
    finally:
        await container.close()
