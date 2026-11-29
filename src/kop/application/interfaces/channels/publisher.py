from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from kop.domain.entities.channel import ChannelDestination
from kop.domain.entities.media_asset import StorageKey
from kop.domain.entities.post_target import ExternalPostRef
from kop.domain.identifiers import ChannelId, MediaId, PostId
from kop.domain.value_objects.content import PostContent


@dataclass(frozen=True, slots=True, kw_only=True)
class ChannelContext:
    """Destination and credentials for one configured channel."""

    channel_id: ChannelId
    destination: ChannelDestination
    credentials: Mapping[str, str] = field(repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class MediaFile:
    """Stored image and metadata needed to upload it to a channel."""

    storage_key: StorageKey
    mime_type: str
    filename: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class PostSnapshot:
    """Post revision and referenced media captured for one delivery attempt."""

    post_id: PostId
    title: str
    slug: str
    revision: int
    content: PostContent
    media: Mapping[MediaId, MediaFile]


@dataclass(frozen=True, slots=True, kw_only=True)
class PublishResult:
    """External post identity and metadata needed for later synchronization."""

    external_id: ExternalPostRef
    external_url: str | None
    meta: dict[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class EditResult:
    """Channel metadata after editing an external post."""

    meta: dict[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalRef:
    """Identifier and channel metadata needed to edit or delete an external post."""

    external_id: ExternalPostRef
    meta: Mapping[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class ChannelInfo:
    """Channel details obtained while verifying its credentials."""

    title: str


class IChannelPublisher(Protocol):
    """Report channel failures as `ChannelError` or one of its subclasses."""

    @abstractmethod
    async def verify(self, context: ChannelContext) -> ChannelInfo:
        """Verify the credentials, possibly by publishing a test message to the destination."""

    @abstractmethod
    async def publish(self, context: ChannelContext, post: PostSnapshot) -> PublishResult:
        """Create an external copy of the post snapshot in the destination."""

    @abstractmethod
    async def edit(
        self,
        context: ChannelContext,
        post: PostSnapshot,
        ref: ExternalRef,
    ) -> EditResult:
        """Apply the snapshot to the existing external copy."""

    @abstractmethod
    async def delete(self, context: ChannelContext, ref: ExternalRef) -> None:
        """Treat a message that is already absent as successfully deleted."""
