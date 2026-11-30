from collections.abc import Mapping
from typing import Any, Final, assert_never, override

import httpx
import structlog

from kop.application.errors.channel import (
    ChannelAuthError,
    ChannelError,
    ChannelPermanentError,
)
from kop.application.interfaces.channels.publisher import (
    ChannelContext,
    ChannelInfo,
    EditResult,
    ExternalRef,
    IChannelPublisher,
    MediaFile,
    PostSnapshot,
    PublishResult,
)
from kop.application.interfaces.storage.media_storage import IMediaStorage
from kop.domain.entities.post_target import ExternalPostRef
from kop.domain.identifiers import MediaId
from kop.infrastructure.channels.telegram.client import TelegramBotClient
from kop.infrastructure.channels.telegram.renderer import (
    PhotoMessage,
    TelegramMessage,
    TextMessage,
    message_shape,
    render_post,
)


_logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(__name__)

TOKEN_KEY: Final[str] = "bot_token"  # noqa: S105 — the name of a key, not a secret.

_NOT_MODIFIED: Final[str] = "message is not modified"
_ALREADY_DELETED: Final[str] = "message to delete not found"

_ADMIN_STATUSES: Final[frozenset[str]] = frozenset({"administrator", "creator"})
_PRIVATE_CHAT_PREFIX: Final[str] = "-100"


class TelegramPublisher(IChannelPublisher):
    def __init__(self, http: httpx.AsyncClient, api_base_url: str, storage: IMediaStorage) -> None:
        self._http: httpx.AsyncClient = http
        self._api_base_url: str = api_base_url
        self._storage: IMediaStorage = storage

    @override
    async def verify(self, context: ChannelContext) -> ChannelInfo:
        client: TelegramBotClient = self._client(context)
        me: Any = await client.call("getMe")
        chat: Any = await client.call("getChat", {"chat_id": context.destination})
        member: Any = await client.call(
            "getChatMember",
            {"chat_id": context.destination, "user_id": me["id"]},
        )

        chat_type: str = str(chat.get("type"))
        status: str = str(member.get("status"))
        if chat_type == "channel":
            if status not in _ADMIN_STATUSES or not (
                status == "creator" or member.get("can_post_messages")
            ):
                raise ChannelAuthError(
                    detail="the bot must be an administrator of the channel allowed to post",
                )
        elif status in {"left", "kicked", "restricted"}:
            raise ChannelAuthError(detail="the bot is not a member of the chat")

        return ChannelInfo(
            title=str(chat.get("title") or chat.get("username") or context.destination)
        )

    @override
    async def publish(self, context: ChannelContext, post: PostSnapshot) -> PublishResult:
        client: TelegramBotClient = self._client(context)
        messages: list[TelegramMessage] = render_post(post.title, post.content)

        sent: list[dict[str, Any]] = []
        try:
            for message in messages:
                message_id: int = await self._send(client, context, post, message)
                sent.append(_record(message, message_id))
        except ChannelError:
            # Roll back a partially sent post so a retry starts clean.
            await self._delete_quietly(client, context, [entry["id"] for entry in sent])
            raise

        first_id: int = sent[0]["id"]
        return PublishResult(
            external_id=ExternalPostRef(str(first_id)),
            external_url=_message_url(context.destination, first_id),
            meta={"messages": sent},
        )

    @override
    async def edit(
        self,
        context: ChannelContext,
        post: PostSnapshot,
        ref: ExternalRef,
    ) -> EditResult:
        client: TelegramBotClient = self._client(context)
        messages: list[TelegramMessage] = render_post(post.title, post.content)
        existing: list[dict[str, Any]] = _messages(ref.meta)

        if message_shape(messages) != [entry["shape"] for entry in existing]:
            raise ChannelPermanentError(
                detail=(
                    "the post's images or length changed, which Telegram cannot edit in place; "
                    "unpublish and publish it again"
                ),
            )

        for message, entry in zip(messages, existing, strict=True):
            await self._edit(client, context, message, entry["id"])
        return EditResult(meta={"messages": existing})

    @override
    async def delete(self, context: ChannelContext, ref: ExternalRef) -> None:
        client: TelegramBotClient = self._client(context)
        for entry in _messages(ref.meta):
            try:
                await client.call(
                    "deleteMessage",
                    {"chat_id": context.destination, "message_id": entry["id"]},
                )
            except ChannelPermanentError as error:
                if _ALREADY_DELETED not in str(error).lower():
                    raise

    async def _send(
        self,
        client: TelegramBotClient,
        context: ChannelContext,
        post: PostSnapshot,
        message: TelegramMessage,
    ) -> int:
        match message:
            case TextMessage(html=html):
                result: Any = await client.call(
                    "sendMessage",
                    {"chat_id": context.destination, "text": html, "parse_mode": "HTML"},
                )
            case PhotoMessage(media_id=media_id, caption_html=caption):
                file: MediaFile = _media_file(post.media, media_id)
                data: bytes = await self._read(file)
                result = await client.call(
                    "sendPhoto",
                    {
                        "chat_id": context.destination,
                        "caption": caption,
                        "parse_mode": "HTML" if caption else None,
                    },
                    files={"photo": (file.filename or "image", data, file.mime_type)},
                )
            case _:
                assert_never(message)
        return int(result["message_id"])

    async def _edit(
        self,
        client: TelegramBotClient,
        context: ChannelContext,
        message: TelegramMessage,
        message_id: int,
    ) -> None:
        params: dict[str, Any] = {"chat_id": context.destination, "message_id": message_id}
        try:
            match message:
                case TextMessage(html=html):
                    await client.call(
                        "editMessageText",
                        {**params, "text": html, "parse_mode": "HTML"},
                    )
                case PhotoMessage(caption_html=caption):
                    await client.call(
                        "editMessageCaption",
                        {**params, "caption": caption or "", "parse_mode": "HTML"},
                    )
        except ChannelPermanentError as error:
            if _NOT_MODIFIED not in str(error).lower():
                raise

    async def _read(self, file: MediaFile) -> bytes:
        return b"".join([chunk async for chunk in await self._storage.open(file.storage_key)])

    async def _delete_quietly(
        self,
        client: TelegramBotClient,
        context: ChannelContext,
        message_ids: list[int],
    ) -> None:
        for message_id in message_ids:
            try:
                await client.call(
                    "deleteMessage",
                    {"chat_id": context.destination, "message_id": message_id},
                )
            except ChannelError:
                await _logger.awarning(
                    "telegram.rollback_failed",
                    chat_id=context.destination,
                    message_id=message_id,
                )

    def _client(self, context: ChannelContext) -> TelegramBotClient:
        token: str | None = context.credentials.get(TOKEN_KEY)
        if not token:
            raise ChannelAuthError(detail=f"credentials must contain '{TOKEN_KEY}'")
        return TelegramBotClient(self._http, self._api_base_url, token)


def _record(message: TelegramMessage, message_id: int) -> dict[str, Any]:
    return {"id": message_id, "shape": message_shape([message])[0]}


def _messages(meta: Mapping[str, Any]) -> list[dict[str, Any]]:
    messages: Any = meta.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ChannelPermanentError(detail="no record of the messages this post was sent as")
    return [dict(entry) for entry in messages]


def _media_file(media: Mapping[MediaId, MediaFile], media_id: MediaId) -> MediaFile:
    file: MediaFile | None = media.get(media_id)
    if file is None:
        raise ChannelPermanentError(detail=f"image {media_id} no longer exists")
    return file


def _message_url(chat_id: str, message_id: int) -> str | None:
    # t.me addresses a private channel by its id without the -100 prefix.
    if chat_id.startswith("@"):
        return f"https://t.me/{chat_id[1:]}/{message_id}"
    if chat_id.startswith(_PRIVATE_CHAT_PREFIX):
        return f"https://t.me/c/{chat_id.removeprefix(_PRIVATE_CHAT_PREFIX)}/{message_id}"
    return None
