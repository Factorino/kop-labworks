# --- HTTP: Drafts, images, revisions, admin search and public feed ----------

from __future__ import annotations

from typing import Any

import httpx
import pytest
from tests.backend import body, create_post, png


# HTTP-05
async def test_draft_with_image_becomes_readable_by_anonymous_visitor(
    admin: httpx.AsyncClient,
) -> None:
    image: bytes = png()
    uploaded: httpx.Response = await admin.post(
        "/admin/media", files={"file": ("photo.png", image, "image/png")}
    )
    media: dict[str, Any] = uploaded.raise_for_status().json()["media"]

    content: dict[str, Any] = body("Hello, reader")
    content["blocks"][0]["spans"].append(
        {"text": " See updates", "underline": True, "strike": True}
    )
    content["blocks"].append(
        {
            "type": "image",
            "media_id": media["id"],
            "alt": "A green rectangle",
            "caption": "Image caption",
        }
    )

    post: dict[str, Any] = await create_post(admin, "Привет мир", content)
    slug: str = post["slug"]
    assert slug.startswith("privet-")

    draft_path: str = f"/admin/posts/{post['post_id']}"
    draft: dict[str, Any] = (await admin.get(draft_path)).raise_for_status().json()["post"]
    assert draft["status"] == "draft"
    assert draft["content"]["blocks"][1]["media_id"] == media["id"]
    formatted: dict[str, Any] = draft["content"]["blocks"][0]["spans"][1]
    assert formatted["underline"] is True
    assert formatted["strike"] is True

    async with httpx.AsyncClient(base_url=admin.base_url) as reader:
        assert (await reader.get(f"/public/posts/{slug}")).status_code == 404
        assert (await reader.get("/public/posts")).raise_for_status().json()["page"]["data"] == []

        (await admin.post(f"{draft_path}/publish")).raise_for_status()
        feed: httpx.Response = await reader.get(
            "/public/posts", headers={"X-Trace-Id": "runtime-test"}
        )
        assert feed.status_code == 200
        assert feed.headers["X-Trace-Id"] == "runtime-test"
        entries: list[dict[str, Any]] = feed.json()["page"]["data"]
        assert [item["slug"] for item in entries] == [slug]
        assert entries[0]["images"] == [draft["content"]["blocks"][1]]
        assert entries[0]["excerpt"] == "Hello, reader See updates"

        public: dict[str, Any] = (
            (await reader.get(f"/public/posts/{slug}")).raise_for_status().json()["post"]
        )
        assert public["title"] == "Привет мир"
        assert public["content"]["blocks"] == draft["content"]["blocks"]

        linked_id: str = public["content"]["blocks"][1]["media_id"]
        response: httpx.Response = await reader.get(f"/public/media/{linked_id}")
        assert response.raise_for_status().content == image
        assert response.headers["content-type"] == "image/png"
        assert response.headers["etag"] == f'"{media["checksum"]}"'


# HTTP-06
@pytest.mark.parametrize(
    "operation",
    [
        pytest.param("unpublish", id="unpublish"),
        pytest.param("delete", id="delete"),
    ],
)
async def test_stale_edit_conflicts_and_retired_post_disappears_from_public_reads(
    admin: httpx.AsyncClient,
    operation: str,
) -> None:
    post: dict[str, Any] = await create_post(admin)
    path: str = f"/admin/posts/{post['post_id']}"
    online: dict[str, Any] = (await admin.post(f"{path}/publish")).raise_for_status().json()
    revision: int = online["revision"]

    edited: httpx.Response = await admin.patch(
        path, json={"revision": revision, "content": body("Edited")}
    )
    new_revision: int = edited.raise_for_status().json()["revision"]
    assert new_revision > revision

    stale: httpx.Response = await admin.patch(
        path, json={"revision": revision, "title": "Stale edit"}
    )
    assert stale.status_code == 409

    detail: dict[str, Any] = (await admin.get(path)).raise_for_status().json()["post"]
    assert detail["revision"] == new_revision
    assert detail["title"] != "Stale edit"

    async with httpx.AsyncClient(base_url=admin.base_url) as reader:
        url: str = f"/public/posts/{post['slug']}"
        visible: dict[str, Any] = (await reader.get(url)).raise_for_status().json()["post"]
        assert visible["content"]["blocks"][0]["spans"][0]["text"] == "Edited"

        if operation == "unpublish":
            (await admin.post(f"{path}/unpublish")).raise_for_status()
        else:
            (await admin.delete(path)).raise_for_status()

        assert (await reader.get(url)).status_code == 404
        assert (await reader.get("/public/posts")).raise_for_status().json()["page"]["data"] == []


# HTTP-07
async def test_admin_search_pages_and_public_cursor_preserve_order_and_state(
    admin: httpx.AsyncClient,
) -> None:
    published: list[str] = []
    for title in ["Series A", "Series B", "Series C"]:
        post: dict[str, Any] = await create_post(admin, title)
        (await admin.post(f"/admin/posts/{post['post_id']}/publish")).raise_for_status()
        published.append(post["slug"])
    await create_post(admin, "Series draft")
    await create_post(admin, "Other draft")
    search: dict[str, Any] = {
        "filter": {
            "params": [
                {"field": "title", "operator": "ilike", "value": "series%"},
                {"field": "status", "operator": "eq", "value": "published"},
            ]
        },
        "sort": {"params": [{"field": "title", "direction": "desc"}]},
        "pagination": {"page": 1, "page_size": 2},
    }
    path: str = "/admin/posts/search"
    first: dict[str, Any] = (await admin.post(path, json=search)).raise_for_status().json()["page"]
    assert first["meta"]["total"] == 3
    assert [item["slug"] for item in first["data"]] == published[:0:-1]

    search["pagination"]["page"] = 2
    second: dict[str, Any] = (
        (await admin.post(path, json=search)).raise_for_status().json()["page"]
    )
    assert second["meta"]["total"] == 3
    assert [item["slug"] for item in second["data"]] == published[:1]

    invalid: dict[str, dict[str, list[dict[str, str]]]] = {
        "filter": {"params": [{"field": "author_id", "operator": "eq", "value": "wrong"}]}
    }
    assert (await admin.post(path, json=invalid)).status_code == 400
    assert (await admin.post(path, json=search)).raise_for_status().json()["page"] == second

    async with httpx.AsyncClient(base_url=admin.base_url) as reader:
        response: httpx.Response = await reader.get("/public/posts", params={"limit": 1})
        fetched: list[str] = []
        page: dict[str, Any] = response.raise_for_status().json()["page"]
        for index in range(3):
            assert len(page["data"]) == 1
            fetched.append(page["data"][0]["slug"])
            assert page["has_next"] is (index < 2)
            if index < 2:
                response = await reader.get(
                    "/public/posts",
                    params={"limit": 1, "cursor": page["next_cursor"]},
                )
                page = response.raise_for_status().json()["page"]

        assert page["next_cursor"] is None
        assert fetched == published[::-1]
        assert (await reader.get("/public/posts", params={"cursor": "broken"})).status_code == 400

        result: httpx.Response = await reader.get("/public/posts")
        assert [
            item["slug"] for item in result.raise_for_status().json()["page"]["data"]
        ] == fetched
