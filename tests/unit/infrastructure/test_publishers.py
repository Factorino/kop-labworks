from __future__ import annotations

from typing import TYPE_CHECKING, Final
from unittest.mock import NonCallableMagicMock, create_autospec
from uuid import UUID

import httpx
import pytest

from kop.application.dto.content import PostContentDTO
from kop.application.errors.channel import (
    ChannelAuthError,
    ChannelPermanentError,
    ChannelRateLimitedError,
    ChannelTransientError,
)
from kop.application.interfaces.channels.publisher import (
    ChannelContext,
    EditResult,
    ExternalRef,
    MediaFile,
    PostSnapshot,
    PublishResult,
)
from kop.application.interfaces.storage.media_storage import IMediaStorage
from kop.domain.entities.channel import ChannelDestination
from kop.domain.entities.media_asset import StorageKey
from kop.domain.identifiers import ChannelId, MediaId, PostId
from kop.infrastructure.channels.telegram.client import TelegramBotClient
from kop.infrastructure.channels.telegram.publisher import TelegramPublisher
from kop.infrastructure.channels.telegram.renderer import (
    PhotoMessage,
    TelegramMessage,
    TextMessage,
    render_post as render_telegram,
)
from kop.infrastructure.channels.vk.publisher import VkPublisher
from kop.infrastructure.channels.vk.renderer import VkPost, render_post as render_vk


if TYPE_CHECKING:
    from collections.abc import AsyncIterator


_MEDIA_ID: Final[MediaId] = MediaId(UUID(int=3))
_IMAGE: Final[MediaFile] = MediaFile(
    storage_key=StorageKey("image.png"), mime_type="image/png", filename="image"
)


@pytest.fixture
def storage() -> NonCallableMagicMock:
    async def chunks(_key: StorageKey) -> AsyncIterator[bytes]:
        yield b"example"

    adapter: NonCallableMagicMock = create_autospec(IMediaStorage, instance=True)
    adapter.open.side_effect = chunks
    return adapter


@pytest.fixture
def illustrated_post() -> PostSnapshot:
    content: PostContentDTO = PostContentDTO.model_validate(
        {
            "blocks": [
                {
                    "type": "paragraph",
                    "spans": [
                        {"text": "A < B", "bold": True, "link": "https://example.org/page"},
                        {"text": " italic", "italic": True},
                        {"text": " code", "code": True},
                    ],
                },
                {"type": "heading", "level": 2, "text": "Heading"},
                {"type": "quote", "spans": [{"text": "Quote"}]},
                {
                    "type": "list",
                    "ordered": True,
                    "items": [[{"text": "First"}], [{"text": "Second"}]],
                },
                {"type": "code", "code": "1 < 2", "language": "python"},
                {"type": "link", "title": "Docs", "url": "https://example.org/docs"},
                {"type": "image", "media_id": _MEDIA_ID, "caption": "Photo"},
            ]
        }
    )
    return PostSnapshot(
        post_id=PostId(UUID(int=1)),
        title="Post & topic",
        slug="post-and-topic",
        revision=1,
        content=content.to_domain(),
        media={_MEDIA_ID: _IMAGE},
    )


def test_renderers_format_links_and_preserve_image_order(illustrated_post: PostSnapshot) -> None:
    post: PostSnapshot = illustrated_post
    telegram: list[TelegramMessage] = render_telegram(post.title, post.content)
    assert len(telegram) == 1
    photo: TelegramMessage = telegram[0]
    assert isinstance(photo, PhotoMessage)
    assert photo.media_id == _MEDIA_ID
    assert photo.caption_html is not None
    assert "Post &amp; topic" in photo.caption_html
    assert '<a href="https://example.org/page">' in photo.caption_html
    assert "1 &lt; 2" in photo.caption_html

    vk: VkPost = render_vk(post.title, post.content)
    assert [image.media_id for image in vk.images] == [_MEDIA_ID]
    assert vk.images[0].caption == "Photo"
    assert "A < B (https://example.org/page)" in vk.text
    assert "1. First\n2. Second" in vk.text
    assert "«Quote»" in vk.text


def test_telegram_splits_long_fragments_without_losing_visible_text() -> None:
    text: str = "a" * 4400
    content: PostContentDTO = PostContentDTO.model_validate(
        {"blocks": [{"type": "paragraph", "spans": [{"text": text, "bold": True}]}]}
    )
    messages: list[TelegramMessage] = render_telegram("heading", content.to_domain())

    assert len(messages) > 1
    assert all(isinstance(message, TextMessage) for message in messages)
    assert sum(
        message.html.count("a") for message in messages if isinstance(message, TextMessage)
    ) >= len(text)


async def test_telegram_publishes_edits_and_deletes_a_photo(
    illustrated_post: PostSnapshot, storage: NonCallableMagicMock
) -> None:
    methods: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        method: str = request.url.path.rsplit("/", 1)[-1]
        methods.append(method)
        if method == "sendPhoto":
            assert "multipart/form-data" in request.headers["content-type"]
            assert b"example" in request.content
        if method == "editMessageCaption":
            return httpx.Response(400, json={"description": "message is not modified"})
        if method == "deleteMessage":
            return httpx.Response(400, json={"description": "message to delete not found"})
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 52}})

    context: ChannelContext = ChannelContext(
        channel_id=ChannelId(UUID(int=2)),
        destination=ChannelDestination("-100123"),
        credentials={"bot_token": "fixture"},
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        publisher: TelegramPublisher = TelegramPublisher(http, "https://telegram.example", storage)
        published: PublishResult = await publisher.publish(context, illustrated_post)
        reference: ExternalRef = ExternalRef(
            external_id=published.external_id, meta=published.meta
        )
        edited: EditResult = await publisher.edit(context, illustrated_post, reference)
        await publisher.delete(context, reference)

    assert published.external_url == "https://t.me/c/123/52"
    assert edited.meta == published.meta
    assert methods == ["sendPhoto", "editMessageCaption", "deleteMessage"]
    storage.open.assert_awaited_once_with(_IMAGE.storage_key)


@pytest.mark.parametrize(
    ("status", "body", "failure"),
    [
        (401, {"description": "unauthorized"}, ChannelAuthError),
        (429, {"parameters": {"retry_after": 2}}, ChannelRateLimitedError),
        (502, None, ChannelTransientError),
        (400, {"description": "bad chat"}, ChannelPermanentError),
    ],
)
async def test_telegram_classifies_failures(
    status: int, body: dict[str, object] | None, failure: type[Exception]
) -> None:
    response: httpx.Response = (
        httpx.Response(status, json=body)
        if body is not None
        else httpx.Response(status, text="Gateway")
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: response)) as http:
        client: TelegramBotClient = TelegramBotClient(http, "https://telegram.example", "fixture")
        with pytest.raises(failure) as error:
            await client.call("getMe")
    if isinstance(error.value, ChannelRateLimitedError):
        assert error.value.retry_after_seconds == 2


async def test_vk_uses_a_wall_attachment_and_reuses_it_when_editing(
    illustrated_post: PostSnapshot, storage: NonCallableMagicMock
) -> None:
    methods: list[str] = []
    responses: dict[str, object] = {
        "users.get": [{"id": 1}],
        "groups.getById": {
            "groups": [{"id": 42, "name": "Blog", "is_admin": 1, "admin_level": 2}]
        },
        "photos.getWallUploadServer": {"upload_url": "https://upload.example/photos"},
        "photos.saveWallPhoto": [{"owner_id": -42, "id": 7, "access_key": "fixture-key"}],
        "wall.post": {"post_id": 4},
        "wall.edit": 1,
        "wall.delete": 1,
    }

    def respond(request: httpx.Request) -> httpx.Response:
        method: str = request.url.path.rsplit("/", 1)[-1]
        methods.append(method)
        if request.url.host == "upload.example":
            assert b"image.png" in request.content
            assert b"example" in request.content
            return httpx.Response(200, json={"photo": "fixture", "server": 1, "hash": "ok"})
        assert request.headers["authorization"] == "Bearer fixture"
        if method in {"wall.post", "wall.edit"}:
            assert b"photo-42_7_fixture-key" in request.content
        return httpx.Response(200, json={"response": responses[method]})

    context: ChannelContext = ChannelContext(
        channel_id=ChannelId(UUID(int=2)),
        destination=ChannelDestination("42"),
        credentials={"access_token": "fixture"},
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        publisher: VkPublisher = VkPublisher(
            http,
            storage,
            api_base_url="https://vk.example/method",
            api_version="5.199",
            timeout_seconds=1,
            requests_per_second=10_000,
        )
        assert (await publisher.verify(context)).title == "Blog"
        published: PublishResult = await publisher.publish(context, illustrated_post)
        reference: ExternalRef = ExternalRef(
            external_id=published.external_id, meta=published.meta
        )
        assert (await publisher.edit(context, illustrated_post, reference)).meta == published.meta
        await publisher.delete(context, reference)

    assert published.external_url == "https://vk.com/wall-42_4"
    assert methods.count("photos.getWallUploadServer") == 1
    assert methods[-1] == "wall.delete"
    storage.open.assert_awaited_once_with(_IMAGE.storage_key)
