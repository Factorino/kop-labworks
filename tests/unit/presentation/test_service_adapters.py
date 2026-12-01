# --- UNIT: API middleware and notification dispatch -------------------------

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any
from uuid import UUID

import httpx
from pydantic import SecretStr
import pytest

from kop.application.interfaces.notifications.event_notifier import AdminEvent, AdminEventType
from kop.domain.identifiers import PostId, PostTargetId
from kop.infrastructure.notifications.pg_listener import PgAdminEventHub
from kop.infrastructure.notifications.pg_notifier import ADMIN_EVENTS_CHANNEL
from kop.main.api import app as api
from kop.main.config import APIConfig, Config, DatabaseConfig, ServiceConfig, SessionConfig


if TYPE_CHECKING:
    from dishka import AsyncContainer
    from fastapi import FastAPI


# UNIT-106
async def test_api_embeds_routes_and_applies_trace_and_cors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    close_listener: asyncio.Event = asyncio.Event()

    async def listen(*_args: object) -> None:
        try:
            await asyncio.Future()
        finally:
            close_listener.set()

    monkeypatch.setattr(api, "listen", listen)
    config: Config = Config(
        database=DatabaseConfig(password=SecretStr("test-only")),
        session=SessionConfig(
            csrf_secret=SecretStr("test-only-secret-with-more-than-32-bytes"),
            trusted_origins=("https://panel.example",),
        ),
        api=APIConfig(require_trace_id=True, cors_max_age_seconds=120),
        service=ServiceConfig(title="Blog preview", version="1.2.3"),
    )
    app: FastAPI = api.create_app(config)

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="https://kop.example"
        ) as client,
    ):
        assert (await client.get("/")).json()["message"] == "API is running"
        assert (await client.get("/health")).json()["status"] == "ok"

        docs: dict[str, Any] = (await client.get("/openapi.json")).raise_for_status().json()
        assert docs["info"]["title"] == "Blog preview"
        assert docs["info"]["version"] == "1.2.3"
        assert "delete" in docs["paths"]["/auth/me"]
        assert "/admin/events" in docs["paths"]

        missing: httpx.Response = await client.get("/public/posts")
        assert missing.status_code == 400
        assert missing.json()["code"] == "missing_trace_id_error"

        preflight: httpx.Response = await client.options(
            "/auth/login",
            headers={
                "Origin": "https://panel.example",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-csrf-token",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == "https://panel.example"
        assert preflight.headers["access-control-max-age"] == "120"

    assert close_listener.is_set()


# UNIT-107
@pytest.mark.parametrize("debug", [False, True], ids=("debug-disabled", "debug-enabled"))
async def test_api_debug_controls_unhandled_error_details(debug: bool) -> None:
    async def fail() -> None:
        raise RuntimeError("unhandled failure")

    app: FastAPI = api.create_app(Config(service=ServiceConfig(debug=debug)))
    app.add_api_route("/fail", fail)
    container: AsyncContainer = app.state.dishka_container
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app, raise_app_exceptions=False),
            base_url="https://kop.example",
        ) as client:
            response: httpx.Response = await client.get("/fail")

        assert response.status_code == 500
        assert response.headers["X-Trace-Id"]
        assert ("RuntimeError: unhandled failure" in response.text) == debug
    finally:
        await container.close()


# UNIT-108
async def test_event_hub_delivers_only_valid_committed_payloads() -> None:
    hub: PgAdminEventHub = PgAdminEventHub()
    event: AdminEvent = AdminEvent(type=AdminEventType.POST_CHANGED, post_id=PostId(UUID(int=1)))
    async with hub.subscribe() as events:
        hub.dispatch("unrelated", event.model_dump_json())
        hub.dispatch(ADMIN_EVENTS_CHANNEL, "{}")
        hub.dispatch(ADMIN_EVENTS_CHANNEL, event.model_dump_json())
        assert await anext(events) == event

    async with hub.subscribe() as events, asyncio.timeout(1):
        delivery: AdminEvent = AdminEvent(
            type=AdminEventType.DELIVERY_CHANGED,
            post_id=event.post_id,
            target_id=PostTargetId(UUID(int=2)),
        )
        hub.dispatch(ADMIN_EVENTS_CHANNEL, delivery.model_dump_json())
        assert await anext(events) == delivery
