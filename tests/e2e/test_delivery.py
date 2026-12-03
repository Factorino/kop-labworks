# --- HTTP, QUEUE: Multi-channel publication, recovery, and networked SSE ----

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import parse_qs
from uuid import UUID

import httpx
import psycopg
import pytest
from tests.backend import (
    body,
    create_channel,
    create_post,
    eventually,
    running_delivery,
    wait_for_delivery,
)

from kop.application.interfaces.notifications.event_notifier import AdminEvent, AdminEventType
from kop.domain.identifiers import PostId, PostTargetId
from kop.infrastructure.notifications.pg_notifier import ADMIN_EVENTS_CHANNEL
from kop.main.di.providers.database import database_conninfo


if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from tests.backend import Platforms

    from kop.main.config import Config


# HTTP-08, QUEUE-04, QUEUE-08
async def test_network_stream_reports_post_and_manual_delivery_recovery_after_commit(
    admin: httpx.AsyncClient,
    broker: Config,
    platforms: Platforms,
) -> None:
    telegram: str = await create_channel(admin, "telegram")
    vk: str = await create_channel(admin, "vk")
    platforms.responses["wall.post"].append(
        httpx.Response(
            200,
            json={"error": {"error_code": 15, "error_msg": "access denied"}},
        )
    )

    async with _events(admin, broker) as events:
        post: dict[str, Any] = await create_post(admin, "Привет мир")
        post_id: PostId = PostId(UUID(post["post_id"]))
        assert await _next_event(events) == AdminEvent(
            type=AdminEventType.POST_CHANGED, post_id=post_id
        )

        path: str = f"/admin/posts/{post_id}"
        selection: httpx.Response = await admin.put(
            f"{path}/channels", json={"channel_ids": [telegram, vk]}
        )
        assert set(selection.raise_for_status().json()["channel_ids"]) == {telegram, vk}

        publish: httpx.Response = await admin.post(f"{path}/publish")
        revision: int = publish.raise_for_status().json()["revision"]
        async with running_delivery(broker, "telegram", "vk"):
            targets: dict[str, dict[str, Any]] = await wait_for_delivery(
                admin,
                str(post_id),
                {telegram: "synced", vk: "needs_review"},
                published=True,
                revision=revision,
            )

            assert targets[telegram]["external_url"]
            assert not targets[vk]["is_published"]
            assert "access denied" in targets[vk]["last_error"]

            records: httpx.Response = await admin.post(
                "/admin/posts/search",
                json={
                    "filter": {
                        "params": [{"field": "slug", "operator": "in", "value": [post["slug"]]}]
                    }
                },
            )
            summary: dict[str, Any] = records.raise_for_status().json()["page"]["data"][0]
            detail: dict[str, Any] = (await admin.get(path)).raise_for_status().json()["post"]
            for record in (summary, detail):
                assert {item["channel"]["id"]: item for item in record["deliveries"]} == targets

            async with httpx.AsyncClient(base_url=admin.base_url) as reader:
                public_feed: httpx.Response = await reader.get("/public/posts")
                public_post: httpx.Response = await reader.get(f"/public/posts/{post['slug']}")
                public_summary: dict[str, Any] = public_feed.raise_for_status().json()["page"][
                    "data"
                ][0]
                public_detail: dict[str, Any] = public_post.raise_for_status().json()["post"]
                for visible in (public_summary, public_detail):
                    assert visible["published_channels"] == [
                        {
                            "type": "telegram",
                            "title": "Test channel",
                            "external_url": targets[telegram]["external_url"],
                        }
                    ]
                    assert "deliveries" not in visible
            target: PostTargetId = PostTargetId(UUID(targets[vk]["target_id"]))
            await _observe_committed_target(admin, events, post_id, target, "needs_review")

            response: httpx.Response = await admin.post(f"/admin/deliveries/{target}/retry")
            assert response.raise_for_status().json() == {
                "target_id": str(target),
                "sync_state": "pending",
            }

            await _observe_committed_target(admin, events, post_id, target, "synced")
            targets = await wait_for_delivery(
                admin,
                str(post_id),
                {telegram: "synced", vk: "synced"},
                published=True,
                revision=revision,
            )
            assert targets[vk]["external_url"] == "https://vk.com/wall-123_7"

    assert len(platforms.calls("sendMessage")) == 1
    assert len(platforms.calls("wall.post")) == 2


# HTTP-09
async def test_edits_and_unpublishes_both_external_copies(
    admin: httpx.AsyncClient,
    broker: Config,
    platforms: Platforms,
) -> None:
    telegram: str = await create_channel(admin, "telegram")
    vk: str = await create_channel(admin, "vk")
    post_id: str = (await create_post(admin))["post_id"]
    path: str = f"/admin/posts/{post_id}"
    updated: httpx.Response = await admin.patch(
        f"/admin/channels/{telegram}", json={"title": "New title"}
    )
    assert updated.raise_for_status().json()["channel"]["title"] == "New title"

    (await admin.put(f"{path}/channels", json={"channel_ids": [telegram, vk]})).raise_for_status()
    published: httpx.Response = await admin.post(f"{path}/publish")
    revision: int = published.raise_for_status().json()["revision"]
    expected: dict[str, str] = {telegram: "synced", vk: "synced"}
    async with running_delivery(broker, "telegram", "vk"):
        before: dict[str, dict[str, Any]] = await wait_for_delivery(
            admin, post_id, expected, published=True, revision=revision
        )
        changed: httpx.Response = await admin.patch(
            path, json={"revision": revision, "content": body("Edited")}
        )
        new_revision: int = changed.raise_for_status().json()["revision"]
        after: dict[str, dict[str, Any]] = await wait_for_delivery(
            admin,
            post_id,
            expected,
            published=True,
            revision=new_revision,
        )

        assert new_revision > revision
        assert {key: item["external_url"] for key, item in after.items()} == {
            key: item["external_url"] for key, item in before.items()
        }

        (await admin.post(f"{path}/unpublish")).raise_for_status()
        removed: dict[str, dict[str, Any]] = await wait_for_delivery(
            admin, post_id, expected, published=False, revision=None
        )
        assert all(item["external_url"] is None for item in removed.values())

    telegram_edit: httpx.Request
    (telegram_edit,) = platforms.calls("editMessageText")
    vk_edit: httpx.Request
    (vk_edit,) = platforms.calls("wall.edit")

    assert "Edited" in json.loads(telegram_edit.content)["text"]
    assert parse_qs(vk_edit.content.decode())["message"][0].endswith("Edited")

    telegram_delete: httpx.Request
    (telegram_delete,) = platforms.calls("deleteMessage")
    vk_delete: httpx.Request
    (vk_delete,) = platforms.calls("wall.delete")

    assert json.loads(telegram_delete.content)["message_id"] == 42
    assert parse_qs(vk_delete.content.decode())["post_id"] == ["7"]


# HTTP-10
@pytest.mark.parametrize(
    "operation",
    [
        pytest.param("invalid-create", id="reject-invalid-credentials"),
        pytest.param("duplicate", id="reject-occupied-destination"),
        pytest.param("invalid-update", id="keep-settings-after-failed-update"),
    ],
)
async def test_channel_errors_leave_current_settings_intact(
    admin: httpx.AsyncClient,
    platforms: Platforms,
    broker: Config,
    operation: str,
) -> None:
    channel: str = await create_channel(admin)
    before: list[dict[str, Any]] = (
        (await admin.get("/admin/channels")).raise_for_status().json()["channels"]
    )
    assert len(before) == 1

    credentials: dict[str, str] = {"bot_token": "fixture"}
    destination: str = "@test-blog"
    if operation != "duplicate":
        credentials = {"bot_token": "invalid"}
        platforms.responses["getMe"].append(
            httpx.Response(
                401,
                json={"ok": False, "description": "invalid credentials"},
            )
        )
    if operation == "invalid-update":
        failed: httpx.Response = await admin.patch(
            f"/admin/channels/{channel}",
            json={"title": "Rejected", "credentials": credentials},
        )
    else:
        if operation == "invalid-create":
            destination = "@another-blog"
        failed = await admin.post(
            "/admin/channels",
            json={
                "type": "telegram",
                "destination": destination,
                "credentials": credentials,
            },
        )
    if operation == "duplicate":
        assert failed.status_code == 409
    else:
        assert failed.status_code == 422
        assert failed.json()["code"] == "channel_auth_error"

    assert (await admin.get("/admin/channels")).raise_for_status().json()["channels"] == before

    if operation == "invalid-update":
        updated: httpx.Response = await admin.patch(
            f"/admin/channels/{channel}", json={"title": "Verified"}
        )
        assert updated.raise_for_status().json()["channel"]["title"] == "Verified"

        post_id: str = (await create_post(admin))["post_id"]
        path: str = f"/admin/posts/{post_id}"
        selection: httpx.Response = await admin.put(
            f"{path}/channels", json={"channel_ids": [channel]}
        )
        assert selection.raise_for_status().json()["channel_ids"] == [channel]

        published: httpx.Response = await admin.post(f"{path}/publish")
        async with running_delivery(broker, "telegram"):
            await wait_for_delivery(
                admin,
                post_id,
                {channel: "synced"},
                published=True,
                revision=published.raise_for_status().json()["revision"],
            )

        assert "/botfixture/" in platforms.calls("sendMessage")[0].url.path


# HTTP-11
async def test_removing_a_channel_keeps_web_posts_and_other_deliveries(
    admin: httpx.AsyncClient,
    broker: Config,
    platforms: Platforms,
) -> None:
    telegram: str = await create_channel(admin, "telegram")
    vk: str = await create_channel(admin, "vk")
    title: str = "Запись в двух каналах"
    post: dict[str, Any] = await create_post(admin, title)
    post_id: str = post["post_id"]
    path: str = f"/admin/posts/{post_id}"
    channel_path: str = f"/admin/channels/{telegram}"
    (await admin.put(f"{path}/channels", json={"channel_ids": [telegram, vk]})).raise_for_status()
    published: httpx.Response = await admin.post(f"{path}/publish")
    revision: int = published.raise_for_status().json()["revision"]

    async with running_delivery(broker, "telegram", "vk"):
        await wait_for_delivery(
            admin,
            post_id,
            {telegram: "synced", vk: "synced"},
            published=True,
            revision=revision,
        )

        assert (await admin.delete(channel_path)).status_code == 204
        assert (await admin.delete(channel_path)).status_code == 204

        channels: httpx.Response = await admin.get("/admin/channels")
        delivery: httpx.Response = await admin.get(f"{path}/delivery")
        current: httpx.Response = await admin.get(path)
        remaining: list[dict[str, Any]] = channels.raise_for_status().json()["channels"]
        assert [channel["id"] for channel in remaining] == [vk]
        assert [
            item["channel"]["id"] for item in delivery.raise_for_status().json()["deliveries"]
        ] == [vk]
        assert current.raise_for_status().json()["post"]["revision"] == revision

        async with httpx.AsyncClient(base_url=admin.base_url) as reader:
            response: httpx.Response = await reader.get(f"/public/posts/{post['slug']}")
            entry: dict[str, Any] = response.raise_for_status().json()["post"]
            assert entry["title"] == title
            assert [channel["type"] for channel in entry["published_channels"]] == ["vk"]

        assert platforms.calls("deleteMessage") == []
        assert await create_channel(admin, "telegram") != telegram


@asynccontextmanager
async def _events(client: httpx.AsyncClient, config: Config) -> AsyncIterator[AsyncIterator[str]]:
    async with client.stream("GET", "/admin/events") as response:
        assert response.raise_for_status().headers["content-type"].startswith("text/event-stream")
        lines: AsyncIterator[str] = response.aiter_lines()
        async with asyncio.timeout(5):
            assert await anext(lines) == ": connected"
        # Confirm both the HTTP subscription and the PostgreSQL LISTEN registration
        # through a real notification before driving activity from the second request.
        probe: AdminEvent = AdminEvent(
            type=AdminEventType.POST_CHANGED, post_id=PostId(UUID(int=0))
        )
        async with await psycopg.AsyncConnection.connect(
            database_conninfo(config.database),
            autocommit=True,
        ) as db:

            async def waiting_for_notifications() -> bool | None:
                rows: psycopg.AsyncCursor[tuple[Any, ...]] = await db.execute(
                    "SELECT EXISTS (SELECT 1 FROM pg_stat_activity "
                    "WHERE datname = current_database() AND pid <> pg_backend_pid() "
                    "AND query = %s AND state = 'idle')",
                    (f'LISTEN "{ADMIN_EVENTS_CHANNEL}"',),
                )
                return True if await rows.fetchone() == (True,) else None

            await eventually(waiting_for_notifications)
            await db.execute(
                "SELECT pg_notify(%s, %s)", (ADMIN_EVENTS_CHANNEL, probe.model_dump_json())
            )

        assert await _next_event(lines) == probe

        rolled_back: AdminEvent = AdminEvent(
            type=AdminEventType.DELIVERY_CHANGED,
            post_id=probe.post_id,
            target_id=PostTargetId(UUID(int=1)),
        )
        async with await psycopg.AsyncConnection.connect(
            database_conninfo(config.database),
            autocommit=True,
        ) as db:
            # The next committed notification acts as an ordering barrier.
            async with db.transaction(force_rollback=True):
                await db.execute(
                    "SELECT pg_notify(%s, %s)",
                    (ADMIN_EVENTS_CHANNEL, rolled_back.model_dump_json()),
                )
            await db.execute(
                "SELECT pg_notify(%s, %s)", (ADMIN_EVENTS_CHANNEL, probe.model_dump_json())
            )

        assert await _next_event(lines) == probe
        yield lines


async def _next_event(lines: AsyncIterator[str]) -> AdminEvent:
    async with asyncio.timeout(5):
        async for line in lines:
            if line.startswith("event: "):
                data: str = await anext(lines)
                assert data.startswith("data: ")
                event: AdminEvent = AdminEvent.model_validate_json(data.removeprefix("data: "))
                assert event.type == line.removeprefix("event: ")
                return event
    raise AssertionError("SSE stream ended before delivering an event")


async def _observe_committed_target(
    client: httpx.AsyncClient,
    events: AsyncIterator[str],
    post: PostId,
    target: PostTargetId,
    state: str,
) -> None:
    async with asyncio.timeout(8):
        while True:
            event: AdminEvent = await _next_event(events)
            if event.type != AdminEventType.DELIVERY_CHANGED or event.target_id != target:
                continue
            assert event.post_id == post

            response: httpx.Response = await client.get(f"/admin/posts/{post}/delivery")
            deliveries: list[dict[str, object]] = cast(
                "list[dict[str, object]]", response.raise_for_status().json()["deliveries"]
            )
            row: dict[str, object] = next(
                item for item in deliveries if item["target_id"] == str(target)
            )
            if row["sync_state"] == state:
                return
