import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from importlib.metadata import version

from dishka.integrations.fastapi import setup_dishka
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from kop.domain.errors.base import AppError
from kop.infrastructure.notifications.pg_listener import PgAdminEventHub, listen
from kop.infrastructure.notifications.pg_notifier import ADMIN_EVENTS_CHANNEL
from kop.main.api.container import create_container
from kop.main.config import Config
from kop.main.di.runtime import database_conninfo
from kop.presentation.api.handlers.error import error_handler
from kop.presentation.api.middlewares.error import ErrorMiddleware
from kop.presentation.api.middlewares.tracing import TracingMiddleware
from kop.presentation.api.routes import router


def app_factory() -> FastAPI:
    """Load settings when a server process creates the ASGI app."""
    return create_app(Config.load())


def create_app(config: Config) -> FastAPI:
    """Bind the HTTP layer and close its shared resources on ASGI shutdown."""
    container = create_container(config)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        listener: asyncio.Task[None] | None = None
        try:
            hub = await container.get(PgAdminEventHub)
            conninfo = database_conninfo(config.database)
            config.session.read_csrf_secret()
            listener = asyncio.create_task(listen(conninfo, (ADMIN_EVENTS_CHANNEL,), hub.dispatch))
            yield
        finally:
            try:
                if listener is not None:
                    listener.cancel()
                    with suppress(asyncio.CancelledError):
                        await listener
            finally:
                await container.close()

    docs_url = "/docs" if config.api.docs_enabled else None
    openapi_url = "/openapi.json" if config.api.docs_enabled else None
    redoc_url = "/redoc" if config.api.docs_enabled else None
    app = FastAPI(
        title="Personal blog aggregator",
        version=version("kop"),
        docs_url=docs_url,
        openapi_url=openapi_url,
        redoc_url=redoc_url,
        lifespan=lifespan,
    )
    app.add_middleware(ErrorMiddleware)
    app.add_middleware(
        TracingMiddleware,
        header=config.api.trace_header,
        required=config.api.require_trace_id,
        untraced_paths=frozenset(
            filter(None, ("/", "/health", "/ready", docs_url, openapi_url, redoc_url))
        ),
    )
    setup_dishka(container, app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.session.trusted_origins,
        allow_credentials=True,
        allow_methods=("GET", "POST", "PUT", "PATCH", "DELETE"),
        allow_headers=("Content-Type", "X-CSRF-Token", config.api.trace_header),
        expose_headers=(config.api.trace_header,),
    )
    app.add_exception_handler(AppError, error_handler)
    app.include_router(router)
    return app
