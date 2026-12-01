# --- QUEUE: Smoke test of the API, relay and Telegram worker ----------------

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.backend import create_channel, create_post, running_delivery, wait_for_delivery


if TYPE_CHECKING:
    import httpx

    from kop.main.config import Config


# QUEUE-04
async def test_runtime_http_relay_and_worker(
    admin: httpx.AsyncClient, broker: Config, telegram: list[str]
) -> None:
    channel: str = await create_channel(admin)
    post_id: str = (await create_post(admin))["post_id"]
    response: httpx.Response = await admin.put(
        f"/admin/posts/{post_id}/channels", json={"channel_ids": [channel]}
    )
    assert response.raise_for_status().json()["channel_ids"] == [channel]

    published: httpx.Response = await admin.post(f"/admin/posts/{post_id}/publish")
    async with running_delivery(broker, "telegram"):
        await wait_for_delivery(
            admin,
            post_id,
            {channel: "synced"},
            published=True,
            revision=published.raise_for_status().json()["revision"],
        )

    assert telegram == ["getMe", "getChat", "getChatMember", "sendMessage"]
