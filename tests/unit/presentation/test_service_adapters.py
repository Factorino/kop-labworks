from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator  # noqa: TC003 — Dishka resolves this at runtime.
from datetime import timedelta
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, Mock, NonCallableMagicMock, create_autospec
from uuid import UUID

from dishka import AsyncContainer, Provider, Scope, make_async_container, provide
import httpx
from pydantic import SecretStr
import pytest

from kop.application.commands.delivery.dispatch_outbox import (
    DispatchOutbox,
    DispatchOutboxRequest,
    DispatchOutboxResponse,
)
from kop.application.commands.delivery.reap_stuck_deliveries import (
    ReapStuckDeliveries,
    ReapStuckDeliveriesRequest,
    ReapStuckDeliveriesResponse,
)
from kop.application.commands.delivery.sync_post_target import (
    SyncPostTarget,
    SyncPostTargetRequest,
)
from kop.application.interfaces.messaging.outbox import RoutingKey
from kop.application.interfaces.messaging.task_broker import IncomingTask
from kop.application.interfaces.notifications.event_notifier import AdminEvent, AdminEventType
from kop.domain.identifiers import PostId, PostTargetId
from kop.infrastructure.notifications.pg_listener import PgAdminEventHub
from kop.infrastructure.notifications.pg_notifier import ADMIN_EVENTS_CHANNEL
from kop.main.api import app as api
from kop.main.config import APIConfig, Config, DatabaseConfig, ServiceConfig, SessionConfig
from kop.presentation.common.heartbeat import Heartbeat
from kop.presentation.relay.loop import OutboxRelay
from kop.presentation.worker.sync_handler import SyncTaskHandler


if TYPE_CHECKING:
    from fastapi import FastAPI


async def test_api_embeds_routes_and_applies_trace_and_cors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    close_listener = asyncio.Event()

    async def listen(*_args: object) -> None:
        try:
            await asyncio.Future()
        finally:
            close_listener.set()

    monkeypatch.setattr(api, "listen", listen)
    config = Config(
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
        docs = (await client.get("/openapi.json")).raise_for_status().json()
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


@pytest.mark.parametrize("debug", [False, True])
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


async def test_event_hub_delivers_only_valid_committed_payloads() -> None:
    hub = PgAdminEventHub()
    event = AdminEvent(type=AdminEventType.POST_CHANGED, post_id=PostId(UUID(int=1)))
    async with hub.subscribe() as events:
        hub.dispatch("unrelated", event.model_dump_json())
        hub.dispatch(ADMIN_EVENTS_CHANNEL, "{}")
        hub.dispatch(ADMIN_EVENTS_CHANNEL, event.model_dump_json())
        assert await anext(events) == event

    async with hub.subscribe() as events, asyncio.timeout(1):
        delivery = AdminEvent(
            type=AdminEventType.DELIVERY_CHANGED,
            post_id=event.post_id,
            target_id=PostTargetId(UUID(int=2)),
        )
        hub.dispatch(ADMIN_EVENTS_CHANNEL, delivery.model_dump_json())
        assert await anext(events) == delivery


async def test_worker_ignores_bad_ids_and_scopes_valid_tasks() -> None:
    sync: NonCallableMagicMock = create_autospec(SyncPostTarget, instance=True)
    closed: list[None] = []

    class WorkerProvider(Provider):
        @provide(scope=Scope.REQUEST)
        async def interactor(self) -> AsyncIterator[SyncPostTarget]:
            try:
                yield sync
            finally:
                closed.append(None)

    container: AsyncContainer = make_async_container(WorkerProvider())
    try:
        handler = SyncTaskHandler(container)
        task = IncomingTask(message_id="broken", routing_key=RoutingKey("telegram"), payload={})
        await handler(task)
        sync.execute.assert_not_awaited()
        target_id: PostTargetId = PostTargetId(UUID(int=1))
        valid = IncomingTask(
            message_id="valid",
            routing_key=RoutingKey("telegram"),
            payload={"target_id": str(target_id)},
            trace_id="trace",
        )
        await handler(valid)
        await handler(valid)
    finally:
        await container.close()

    assert sync.execute.await_count == 2
    sync.execute.assert_awaited_with(SyncPostTargetRequest(target_id=target_id))
    assert len(closed) == 2


async def test_relay_keeps_polling_after_transient_failure() -> None:
    stop, wake = asyncio.Event(), asyncio.Event()
    missed = RuntimeError("database unavailable")

    async def recovered(_request: DispatchOutboxRequest) -> DispatchOutboxResponse:
        if dispatch.execute.await_count == 1:
            raise missed
        stop.set()
        return DispatchOutboxResponse(dispatched=1)

    dispatch: NonCallableMagicMock = create_autospec(DispatchOutbox, instance=True)
    dispatch.execute = AsyncMock(side_effect=recovered)
    reaper: NonCallableMagicMock = create_autospec(ReapStuckDeliveries, instance=True)
    reaper.execute.return_value = ReapStuckDeliveriesResponse(abandoned=1)
    heartbeat = Mock(spec=Heartbeat)

    class RelayProvider(Provider):
        @provide(scope=Scope.REQUEST)
        def outbox(self) -> DispatchOutbox:
            return dispatch

        @provide(scope=Scope.REQUEST)
        def reap(self) -> ReapStuckDeliveries:
            return reaper

    container: AsyncContainer = make_async_container(RelayProvider())
    lease = timedelta(minutes=5)
    try:
        relay = OutboxRelay(
            container,
            heartbeat,
            batch_size=5,
            poll_seconds=0.001,
            reaper_interval_seconds=30,
            lease=lease,
        )
        async with asyncio.timeout(1):
            await relay.run(wake, stop)
    finally:
        await container.close()

    assert dispatch.execute.await_count == 2
    reaper.execute.assert_awaited_once_with(ReapStuckDeliveriesRequest(lease=lease))
    assert heartbeat.beat.call_count == 2
