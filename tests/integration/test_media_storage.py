# --- OPS: Media upload, download, and filesystem storage --------------------

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from tests.backend import png

from kop.application.errors.media import MediaNotFoundError
from kop.infrastructure.storage.filesystem import FileSystemMediaStorage


if TYPE_CHECKING:
    from pathlib import Path

    import httpx


# OPS-01
async def test_uploaded_image_is_served_with_its_content_type_and_etag(
    admin: httpx.AsyncClient,
) -> None:
    damaged: httpx.Response = await admin.post(
        "/admin/media", files={"file": ("damaged.png", png()[:45], "image/png")}
    )
    assert damaged.status_code == 415

    payload: bytes = png()
    response: httpx.Response = await admin.post(
        "/admin/media", files={"file": ("image.png", payload, "image/png")}
    )
    uploaded: dict[str, Any] = response.raise_for_status().json()["media"]
    assert "storage_key" not in uploaded

    response = await admin.get(f"/public/media/{uploaded['id']}")
    assert response.raise_for_status().content == payload
    assert response.headers["content-type"] == "image/png"
    assert response.headers["etag"] == f'"{uploaded["checksum"]}"'


# OPS-02
async def test_filesystem_streams_multiple_chunks_and_removes_objects(tmp_path: Path) -> None:
    storage: FileSystemMediaStorage = FileSystemMediaStorage(tmp_path / "objects")
    payload: bytes = bytes(range(256)) * 1024
    key: str = "test/image.png"
    await storage.save(key, payload)
    chunks: list[bytes] = [chunk async for chunk in (await storage.open(key))]

    assert len(chunks) > 1
    assert b"".join(chunks) == payload

    await storage.delete(key)
    with pytest.raises(MediaNotFoundError):
        await storage.open(key)

    await storage.delete(key)
