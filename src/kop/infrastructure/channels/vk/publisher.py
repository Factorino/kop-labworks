from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum, auto
import hashlib
import mimetypes
from pathlib import PurePath
import re
from typing import Any, Final, override

import httpx

from kop.application.errors.channel import ChannelAuthError, ChannelPermanentError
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
from kop.infrastructure.channels.vk.client import RequestLimiter, VkApiClient, VkApiError
from kop.infrastructure.channels.vk.renderer import (
    ATTACHMENT_LIMIT,
    TEXT_LIMIT,
    VkImage,
    VkPost,
    render_post,
)


TOKEN_KEY: Final[str] = "access_token"  # noqa: S105 — the name of a key, not a secret.

_GROUP_ID: Final[re.Pattern[str]] = re.compile(r"^[1-9]\d{0,19}$")
_EDITOR_ADMIN_LEVEL: Final[int] = 2
_POST_GONE: Final[str] = "not found"


class TokenKind(StrEnum):
    COMMUNITY = auto()
    USER = auto()


@dataclass(frozen=True, slots=True, kw_only=True)
class _Session:
    client: VkApiClient
    kind: TokenKind
    group_id: int

    @property
    def owner_id(self) -> int:
        return -self.group_id


class VkPublisher(IChannelPublisher):
    """Posts to the wall of a VK community.

    Two kinds of token are accepted. A community token may only publish text:
    VK refuses `wall.edit`, `wall.delete` and every wall or album photo upload
    with it, and silently drops photos uploaded for messages from a wall post.
    A user token of a community editor syncs posts fully.
    """

    def __init__(
        self,
        http: httpx.AsyncClient,
        storage: IMediaStorage,
        *,
        api_base_url: str,
        api_version: str,
        timeout_seconds: float,
        requests_per_second: float,
    ) -> None:
        self._http: httpx.AsyncClient = http
        self._storage: IMediaStorage = storage
        self._api_base_url: str = api_base_url
        self._api_version: str = api_version
        self._timeout_seconds: float = timeout_seconds
        self._requests_per_second: float = requests_per_second
        self._limiters: dict[str, RequestLimiter] = {}

    @override
    async def verify(self, context: ChannelContext) -> ChannelInfo:
        session: _Session = await self._open(context)
        client: VkApiClient = session.client

        if session.kind is TokenKind.COMMUNITY:
            group: dict[str, Any] = _first_group(await client.call("groups.getById"))
            if int(group["id"]) != session.group_id:
                raise ChannelAuthError(detail="the community token belongs to another community")
            permissions: Any = await client.call("groups.getTokenPermissions")
            names: set[str] = {
                str(item.get("name")) for item in permissions.get("permissions", [])
            }
            if "wall" not in names:
                raise ChannelAuthError(detail="the community token needs the 'wall' permission")
        else:
            group = _first_group(
                await client.call(
                    "groups.getById",
                    group_id=session.group_id,
                    fields="is_admin,admin_level",
                ),
            )
            if not group.get("is_admin") or int(group.get("admin_level", 0)) < _EDITOR_ADMIN_LEVEL:
                raise ChannelAuthError(
                    detail="the token's user must be an editor or administrator of the community",
                )

        return ChannelInfo(title=str(group.get("name") or context.destination))

    @override
    async def publish(self, context: ChannelContext, post: PostSnapshot) -> PublishResult:
        session: _Session = await self._open(context)
        rendered: VkPost = _rendered(post)
        if session.kind is TokenKind.COMMUNITY and rendered.images:
            raise ChannelPermanentError(
                detail=(
                    "a community token cannot attach images to wall posts; remove the images "
                    "or give the channel a user token of a community editor"
                ),
            )

        attachments: list[dict[str, str]] = [
            await self._upload(session, post, image) for image in rendered.images
        ]
        result: Any = await session.client.call(
            "wall.post",
            owner_id=session.owner_id,
            from_group=True,
            message=rendered.text,
            attachments=_joined(attachments) or None,
        )

        post_id: int = int(result["post_id"])
        return PublishResult(
            external_id=ExternalPostRef(f"{session.owner_id}_{post_id}"),
            external_url=f"https://vk.com/wall{session.owner_id}_{post_id}",
            meta={"post_id": post_id, "attachments": attachments},
        )

    @override
    async def edit(
        self,
        context: ChannelContext,
        post: PostSnapshot,
        ref: ExternalRef,
    ) -> EditResult:
        session: _Session = await self._open(context)
        if session.kind is TokenKind.COMMUNITY:
            raise ChannelPermanentError(
                detail=(
                    "a community token cannot edit wall posts; change the post in VK by hand "
                    "or give the channel a user token of a community editor"
                ),
            )
        rendered: VkPost = _rendered(post)

        uploaded: dict[str, str] = {
            entry["media_id"]: entry["attachment"] for entry in _attachments(ref.meta)
        }
        attachments: list[dict[str, str]] = []
        for image in rendered.images:
            known: str | None = uploaded.get(str(image.media_id))
            attachments.append(
                {"media_id": str(image.media_id), "attachment": known}
                if known is not None
                else await self._upload(session, post, image),
            )

        await session.client.call(
            "wall.edit",
            owner_id=session.owner_id,
            post_id=_post_id(ref.meta),
            message=rendered.text,
            attachments=_joined(attachments),
        )
        return EditResult(meta={"post_id": _post_id(ref.meta), "attachments": attachments})

    @override
    async def delete(self, context: ChannelContext, ref: ExternalRef) -> None:
        session: _Session = await self._open(context)
        if session.kind is TokenKind.COMMUNITY:
            raise ChannelPermanentError(
                detail=(
                    "a community token cannot delete wall posts; remove the post in VK by hand "
                    "or give the channel a user token of a community editor"
                ),
            )
        try:
            await session.client.call(
                "wall.delete",
                owner_id=session.owner_id,
                post_id=_post_id(ref.meta),
            )
        except VkApiError as error:
            if _POST_GONE not in str(error).lower():
                raise

    async def _open(self, context: ChannelContext) -> _Session:
        token: str | None = context.credentials.get(TOKEN_KEY)
        if not token:
            raise ChannelAuthError(detail=f"credentials must contain '{TOKEN_KEY}'")
        if not _GROUP_ID.match(context.destination):
            raise ChannelPermanentError(
                detail="the destination must be the numeric id of the community, e.g. 229926871",
            )

        client = VkApiClient(
            self._http,
            base_url=self._api_base_url,
            version=self._api_version,
            token=token,
            timeout=self._timeout_seconds,
            limiter=self._limiter(token),
        )
        # A community token has no user behind it, so VK answers with no one.
        users: Any = await client.call("users.get")
        return _Session(
            client=client,
            kind=TokenKind.USER if users else TokenKind.COMMUNITY,
            group_id=int(context.destination),
        )

    async def _upload(
        self, session: _Session, post: PostSnapshot, image: VkImage
    ) -> dict[str, str]:
        file: MediaFile = _media_file(post.media, image.media_id)
        data: bytes = b"".join(
            [chunk async for chunk in await self._storage.open(file.storage_key)]
        )
        content: tuple[str, bytes, str] = (_upload_filename(file), data, file.mime_type)
        client: VkApiClient = session.client

        server: Any = await client.call("photos.getWallUploadServer", group_id=session.group_id)
        uploaded: dict[str, Any] = await client.upload(
            "photos.getWallUploadServer",
            server["upload_url"],
            content,
        )
        saved: Any = await client.call(
            "photos.saveWallPhoto",
            group_id=session.group_id,
            photo=uploaded["photo"],
            server=uploaded["server"],
            hash=uploaded["hash"],
            caption=image.caption,
        )
        photo: dict[str, Any] = saved[0]
        attachment: str = f"photo{photo['owner_id']}_{photo['id']}"
        if photo.get("access_key"):
            attachment += f"_{photo['access_key']}"
        return {"media_id": str(image.media_id), "attachment": attachment}

    def _limiter(self, token: str) -> RequestLimiter:
        key: str = hashlib.sha256(token.encode()).hexdigest()
        limiter: RequestLimiter | None = self._limiters.get(key)
        if limiter is None:
            limiter = self._limiters[key] = RequestLimiter(self._requests_per_second)
        return limiter


def _rendered(post: PostSnapshot) -> VkPost:
    rendered: VkPost = render_post(post.title, post.content)
    if len(rendered.text) > TEXT_LIMIT:
        raise ChannelPermanentError(
            detail=f"the post has {len(rendered.text)} characters; VK takes up to {TEXT_LIMIT}",
        )
    if len(rendered.images) > ATTACHMENT_LIMIT:
        raise ChannelPermanentError(
            detail=f"the post has {len(rendered.images)} images; VK takes {ATTACHMENT_LIMIT}",
        )
    return rendered


# Version 5.199 wraps the list in {"groups": [...]}; older versions return it bare.
def _first_group(response: Any) -> dict[str, Any]:
    groups: Any = response.get("groups") if isinstance(response, dict) else response
    if not isinstance(groups, list) or not groups:
        raise ChannelPermanentError(detail="groups.getById: the community was not found")
    return dict(groups[0])


def _joined(attachments: list[dict[str, str]]) -> str:
    return ",".join(entry["attachment"] for entry in attachments)


def _post_id(meta: Mapping[str, Any]) -> int:
    post_id: Any = meta.get("post_id")
    if not isinstance(post_id, int):
        raise ChannelPermanentError(detail="no record of the wall post this post was sent as")
    return post_id


def _attachments(meta: Mapping[str, Any]) -> list[dict[str, str]]:
    attachments: Any = meta.get("attachments")
    if not isinstance(attachments, list):
        return []
    return [dict(entry) for entry in attachments]


# The upload server silently drops a file whose name has no image extension.
def _upload_filename(file: MediaFile) -> str:
    name: str = file.filename or "image"
    if PurePath(name).suffix:
        return name
    return name + (mimetypes.guess_extension(file.mime_type) or ".jpg")


def _media_file(media: Mapping[MediaId, MediaFile], media_id: MediaId) -> MediaFile:
    file: MediaFile | None = media.get(media_id)
    if file is None:
        raise ChannelPermanentError(detail=f"image {media_id} no longer exists")
    return file
