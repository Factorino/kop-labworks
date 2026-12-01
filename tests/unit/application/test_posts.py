# --- UNIT: Post creation, slugs and media -----------------------------------

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final
from unittest.mock import NonCallableMagicMock, create_autospec
from uuid import UUID

import pytest

from kop.application.commands.posts.create_post import CreatePost, CreatePostRequest
from kop.application.dto.content import ImageBlockDTO, PostContentDTO
from kop.application.errors.post import SlugAlreadyExistsError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.slug_generator import ISlugGenerator
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.media import IMediaRepository
from kop.application.interfaces.repositories.post import IPostRepository
from kop.application.services.access import AccessService
from kop.application.services.delivery import DeliveryScheduler
from kop.domain.entities.user import User
from kop.domain.enums.user_role import UserRole
from kop.domain.identifiers import MediaId, PostId, UserId
from kop.domain.services.permission import PermissionService
from kop.domain.value_objects.password import PasswordHash
from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug
from kop.domain.value_objects.username import Username


if TYPE_CHECKING:
    from kop.application.commands.posts.create_post import CreatePostResponse
    from kop.domain.entities.post import Post


_NOW: Final[datetime] = datetime(2026, 1, 1, tzinfo=UTC)
_POST_ID: Final[PostId] = PostId(UUID(int=1))
_MEDIA_ID: Final[MediaId] = MediaId(UUID(int=2))


# UNIT-86
@pytest.mark.parametrize(
    "requested_slug", [None, "my-post"], ids=("generated-slug", "explicit-slug")
)
async def test_create_post_handles_slug_conflicts_and_resolves_media(
    requested_slug: str | None,
) -> None:
    actor: User = User(
        id=UserId(UUID(int=3)),
        username=Username(value="author"),
        password_hash=PasswordHash(b"hash"),
        role=UserRole.MODERATOR,
        created_at=_NOW,
    )
    identity: NonCallableMagicMock = create_autospec(IIdentityProvider, instance=True)
    identity.get_current_user.return_value = actor
    clock: NonCallableMagicMock = create_autospec(IClock, instance=True)
    clock.now.return_value = _NOW
    identifiers: NonCallableMagicMock = create_autospec(IIdGenerator, instance=True)
    identifiers.generate.return_value = _POST_ID
    slug_generator: NonCallableMagicMock = create_autospec(ISlugGenerator, instance=True)
    slug_generator.generate.side_effect = [Slug(value="my-post"), Slug(value="my-post-2")]
    posts: NonCallableMagicMock = create_autospec(IPostRepository, instance=True)
    posts.exists_by_slug.side_effect = [True, False]
    media: NonCallableMagicMock = create_autospec(IMediaRepository, instance=True)
    media.find_missing.return_value = frozenset()
    scheduler: NonCallableMagicMock = create_autospec(DeliveryScheduler, instance=True)
    create_post: CreatePost = CreatePost(
        access=AccessService(PermissionService()),
        identity_provider=identity,
        post_repository=posts,
        media_repository=media,
        id_generator=identifiers,
        slug_generator=slug_generator,
        scheduler=scheduler,
        clock=clock,
        transaction_manager=create_autospec(AbstractTransactionManager, instance=True),
    )
    content: PostContentDTO = PostContentDTO(blocks=(ImageBlockDTO(media_id=_MEDIA_ID),))
    request: CreatePostRequest = CreatePostRequest(
        title="My post", slug=requested_slug, content=content
    )

    if requested_slug is None:
        result: CreatePostResponse = await create_post.execute(request)

        assert result.post_id == _POST_ID
        assert result.slug == "my-post-2"

        slug_generator.generate.assert_called_with(PostTitle(value="My post"), suffix=2)
        post: Post = posts.add.await_args.args[0]
        assert PostContentDTO.from_domain(post.content) == content
        scheduler.announce_post.assert_awaited_once_with(post)
    else:
        with pytest.raises(SlugAlreadyExistsError):
            await create_post.execute(request)

        slug_generator.generate.assert_not_called()
        posts.add.assert_not_awaited()
        scheduler.announce_post.assert_not_awaited()

    media.find_missing.assert_awaited_once_with(frozenset({_MEDIA_ID}))
