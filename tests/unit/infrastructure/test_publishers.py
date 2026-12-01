# --- UNIT: Telegram and VK HTTP contracts and rendering ---------------------

from __future__ import annotations

from dataclasses import replace
from html import unescape
import re
from typing import TYPE_CHECKING, Any, Final
from unittest.mock import NonCallableMagicMock, create_autospec
from urllib.parse import parse_qs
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
from kop.domain.entities.post_target import ExternalPostRef
from kop.domain.identifiers import ChannelId, MediaId, PostId
from kop.infrastructure.channels.telegram.client import TelegramBotClient
from kop.infrastructure.channels.telegram.publisher import TelegramPublisher
from kop.infrastructure.channels.telegram.renderer import (
    PhotoMessage,
    TelegramMessage,
    TextMessage,
    render_post as render_telegram,
)
from kop.infrastructure.channels.vk.client import RequestLimiter, VkApiClient
from kop.infrastructure.channels.vk.publisher import VkPublisher
from kop.infrastructure.channels.vk.renderer import (
    ATTACHMENT_LIMIT,
    TEXT_LIMIT,
    VkPost,
    render_post as render_vk,
)


if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable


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


# UNIT-08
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


# UNIT-08
def test_telegram_splits_long_fragments_without_losing_visible_text() -> None:
    text: str = "a" * 4400
    content: PostContentDTO = PostContentDTO.model_validate(
        {"blocks": [{"type": "paragraph", "spans": [{"text": text, "bold": True}]}]}
    )
    messages: list[TelegramMessage] = render_telegram("heading", content.to_domain())

    assert len(messages) > 1
    assert all(isinstance(message, TextMessage) for message in messages)

    visible: list[str] = [
        unescape(re.sub(r"<[^>]+>", "", message.html))
        for message in messages
        if isinstance(message, TextMessage)
    ]
    assert all(0 < len(part) <= 4096 for part in visible)
    assert "".join(visible).replace("\n", "") == "heading" + text
    assert messages[0] == TextMessage("<b>heading</b>")
    assert messages[1:] == [TextMessage(text[:4096]), TextMessage(text[4096:])]


# UNIT-08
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


# UNIT-07
@pytest.mark.parametrize(
    ("status", "body", "failure"),
    [
        pytest.param(401, {"description": "unauthorized"}, ChannelAuthError, id="auth"),
        pytest.param(
            429, {"parameters": {"retry_after": 2}}, ChannelRateLimitedError, id="rate-limit"
        ),
        pytest.param(502, None, ChannelTransientError, id="gateway"),
        pytest.param(400, {"description": "bad chat"}, ChannelPermanentError, id="permanent"),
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


# UNIT-06, UNIT-08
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


# UNIT-06
async def test_vk_community_token_verifies_and_only_publishes_text(
    illustrated_post: PostSnapshot,
    storage: NonCallableMagicMock,
) -> None:
    calls: list[str] = []
    answers: dict[str, object] = {
        "users.get": [],
        "groups.getById": {"groups": [{"id": 42, "name": "Community"}]},
        "groups.getTokenPermissions": {"permissions": [{"name": "wall"}]},
        "wall.post": {"post_id": 4},
    }

    def respond(request: httpx.Request) -> httpx.Response:
        method: str = request.url.path.rsplit("/", 1)[-1]
        calls.append(method)
        if method == "wall.post":
            form: dict[str, list[str]] = parse_qs(request.content.decode())
            assert form["owner_id"] == ["-42"]
            assert form["message"] == ["Text post"]
            assert "attachments" not in form
        return httpx.Response(200, json={"response": answers[method]})

    context: ChannelContext = _vk_context()
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        publisher: VkPublisher = _vk_publisher(http, storage)
        assert (await publisher.verify(context)).title == "Community"

        text: PostSnapshot = replace(
            illustrated_post, title="Text post", content=PostContentDTO().to_domain()
        )
        published: PublishResult = await publisher.publish(context, text)
        assert published.external_id == "-42_4"

        ref: ExternalRef = ExternalRef(external_id=published.external_id, meta=published.meta)
        with pytest.raises(ChannelPermanentError, match="cannot attach images"):
            await publisher.publish(context, illustrated_post)
        with pytest.raises(ChannelPermanentError, match="cannot edit"):
            await publisher.edit(context, text, ref)
        with pytest.raises(ChannelPermanentError, match="cannot delete"):
            await publisher.delete(context, ref)

    assert calls == [
        "users.get",
        "groups.getById",
        "groups.getTokenPermissions",
        "users.get",
        "wall.post",
        "users.get",
        "users.get",
        "users.get",
    ]
    storage.open.assert_not_awaited()


# UNIT-07
@pytest.mark.parametrize(
    ("code", "error", "delay"),
    [
        pytest.param(6, ChannelRateLimitedError, 1, id="request-throttling"),
        pytest.param(9, ChannelRateLimitedError, 60, id="flood-control"),
        pytest.param(29, ChannelRateLimitedError, 3600, id="quota"),
        pytest.param(5, ChannelAuthError, None, id="invalid-token"),
        pytest.param(15, ChannelAuthError, None, id="access-denied"),
        pytest.param(10, ChannelTransientError, None, id="internal-error"),
        pytest.param(None, ChannelPermanentError, None, id="invalid-payload"),
    ],
)
async def test_vk_classifies_api_refusals(
    code: int | None,
    error: type[Exception],
    delay: int | None,
) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer fixture"
        assert request.url.path == "/method/wall.post"
        assert parse_qs(request.content.decode()) == {"v": ["5.199"], "owner_id": ["-42"]}
        if code is None:
            return httpx.Response(200, content=b"not JSON")
        return httpx.Response(200, json={"error": {"error_code": code, "error_msg": "fixture"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        client: VkApiClient = VkApiClient(
            http,
            base_url="https://vk.example/method",
            version="5.199",
            token="fixture",
            timeout=1,
            limiter=RequestLimiter(10000),
        )
        with pytest.raises(error) as failure:
            await client.call("wall.post", owner_id=-42)
    if isinstance(failure.value, ChannelRateLimitedError):
        assert failure.value.retry_after_seconds == delay


# UNIT-08
@pytest.mark.parametrize("operation", ["publish", "edit"])
@pytest.mark.parametrize(
    "limit",
    [
        pytest.param("characters", id="text-one-character-over-limit"),
        pytest.param("attachments", id="one-image-over-limit"),
    ],
)
async def test_vk_rejects_oversized_content_before_request(
    illustrated_post: PostSnapshot,
    storage: NonCallableMagicMock,
    limit: str,
    operation: str,
) -> None:
    if limit == "characters":
        blocks: list[dict[str, Any]] = [
            {"type": "paragraph", "spans": [{"text": "a" * (TEXT_LIMIT - 2)}]}
        ]
        title: str = "A"
        assert (
            len(
                render_vk(
                    title, PostContentDTO.model_validate({"blocks": blocks}).to_domain()
                ).text
            )
            == TEXT_LIMIT + 1
        )
    else:
        ids: list[MediaId] = [
            MediaId(UUID(int=index + 10)) for index in range(ATTACHMENT_LIMIT + 1)
        ]
        blocks = [{"type": "image", "media_id": str(media_id)} for media_id in ids]
        title = "Blog"
        valid: PostContentDTO = PostContentDTO.model_validate({"blocks": blocks[:-1]})
        assert [image.media_id for image in render_vk(title, valid.to_domain()).images] == ids[:-1]

        telegram: list[TelegramMessage] = render_telegram(title, valid.to_domain())
        assert [photo.media_id for photo in telegram if isinstance(photo, PhotoMessage)] == ids[
            :-1
        ]

    post: PostSnapshot = replace(
        illustrated_post,
        title=title,
        content=PostContentDTO.model_validate({"blocks": blocks}).to_domain(),
    )

    def respond(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"Invalid content made a request to {request.url.path}")

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        publisher: VkPublisher = _vk_publisher(http, storage)
        context: ChannelContext = _vk_context()
        ref: ExternalRef = ExternalRef(external_id=ExternalPostRef("-42_4"), meta={"post_id": 4})
        call: Awaitable[PublishResult | EditResult] = (
            publisher.publish(context, post)
            if operation == "publish"
            else publisher.edit(context, post, ref)
        )
        with pytest.raises(
            ChannelPermanentError, match=limit if limit == "characters" else "images"
        ):
            await call
    storage.open.assert_not_awaited()


def _vk_context() -> ChannelContext:
    return ChannelContext(
        channel_id=ChannelId(UUID(int=2)),
        destination=ChannelDestination("42"),
        credentials={"access_token": "fixture"},
    )


def _vk_publisher(http: httpx.AsyncClient, storage: NonCallableMagicMock) -> VkPublisher:
    return VkPublisher(
        http,
        storage,
        api_base_url="https://vk.example/method",
        api_version="5.199",
        timeout_seconds=1,
        requests_per_second=10_000,
    )
