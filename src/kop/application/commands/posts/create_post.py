from typing import TYPE_CHECKING, override

from kop.application.commands.posts.common import (
    claim_slug,
    ensure_media_exist,
    generate_available_slug,
)
from kop.application.dto.base import DTO
from kop.application.dto.content import PostContentDTO
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.slug_generator import ISlugGenerator
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.media import IMediaRepository
from kop.application.interfaces.repositories.post import IPostRepository
from kop.application.services.access import AccessService
from kop.application.services.delivery import DeliveryScheduler
from kop.domain.entities.post import Post
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import PostId
from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug


if TYPE_CHECKING:
    from datetime import datetime

    from kop.domain.entities.user import User
    from kop.domain.value_objects.content import PostContent


class CreatePostRequest(DTO):
    title: str
    slug: str | None = None
    content: PostContentDTO = PostContentDTO()


class CreatePostResponse(DTO):
    post_id: PostId
    slug: str
    revision: int


class CreatePost(Interactor[CreatePostRequest, CreatePostResponse]):
    def __init__(
        self,
        *,
        access: AccessService,
        identity_provider: IIdentityProvider,
        post_repository: IPostRepository,
        media_repository: IMediaRepository,
        id_generator: IIdGenerator[PostId],
        slug_generator: ISlugGenerator,
        scheduler: DeliveryScheduler,
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._access: AccessService = access
        self._scheduler: DeliveryScheduler = scheduler
        self._idp: IIdentityProvider = identity_provider
        self._post_repo: IPostRepository = post_repository
        self._media_repo: IMediaRepository = media_repository
        self._id_gen: IIdGenerator[PostId] = id_generator
        self._slug_generator: ISlugGenerator = slug_generator
        self._clock: IClock = clock
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: CreatePostRequest) -> CreatePostResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.MANAGE_POSTS)

        title = PostTitle(value=request.title)
        content: PostContent = request.content.to_domain()
        wanted: Slug | None = None if request.slug is None else Slug(value=request.slug)

        async with self._txm.transaction():
            await ensure_media_exist(self._media_repo, content)
            slug: Slug = (
                await generate_available_slug(self._post_repo, self._slug_generator, title)
                if wanted is None
                else await claim_slug(self._post_repo, wanted)
            )

            now: datetime = self._clock.now()
            post = Post(
                id=self._id_gen.generate(),
                title=title,
                slug=slug,
                content=content,
                author_id=actor.id,
                updated_by=actor.id,
                created_at=now,
                updated_at=now,
            )
            await self._post_repo.add(post)
            await self._scheduler.announce_post(post)

        return CreatePostResponse(post_id=post.id, slug=str(post.slug), revision=post.revision)
