from typing import TYPE_CHECKING, override

from kop.application.commands.posts.common import claim_slug, ensure_media_exist
from kop.application.common.sentinel import NOTSET, MaybeSet, is_set
from kop.application.dto.base import DTO
from kop.application.dto.content import PostContentDTO
from kop.application.errors.post import PostNotFoundError, StaleRevisionError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.media import IMediaRepository
from kop.application.interfaces.repositories.post import IPostRepository
from kop.application.services.access import AccessService
from kop.application.services.delivery import DeliveryScheduler
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import PostId
from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug


if TYPE_CHECKING:
    from datetime import datetime

    from kop.domain.entities.post import Post
    from kop.domain.entities.user import User
    from kop.domain.value_objects.content import PostContent


class UpdatePostBody(DTO):
    revision: int
    title: MaybeSet[str] = NOTSET
    slug: MaybeSet[str] = NOTSET
    content: MaybeSet[PostContentDTO] = NOTSET


class UpdatePostRequest(UpdatePostBody):
    post_id: PostId


class UpdatePostResponse(DTO):
    post_id: PostId
    slug: str
    revision: int
    changed: bool


class UpdatePost(Interactor[UpdatePostRequest, UpdatePostResponse]):
    def __init__(
        self,
        *,
        access: AccessService,
        identity_provider: IIdentityProvider,
        post_repository: IPostRepository,
        media_repository: IMediaRepository,
        scheduler: DeliveryScheduler,
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._post_repo: IPostRepository = post_repository
        self._media_repo: IMediaRepository = media_repository
        self._scheduler: DeliveryScheduler = scheduler
        self._clock: IClock = clock
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: UpdatePostRequest) -> UpdatePostResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.MANAGE_POSTS)

        title: PostTitle | None = PostTitle(value=request.title) if is_set(request.title) else None
        content: PostContent | None = (
            request.content.to_domain() if is_set(request.content) else None
        )
        wanted_slug: Slug | None = Slug(value=request.slug) if is_set(request.slug) else None

        async with self._txm.transaction():
            post: Post | None = await self._post_repo.find_by_id(request.post_id, for_update=True)
            if post is None or post.is_deleted:
                raise PostNotFoundError(value=request.post_id)
            if post.revision != request.revision:
                raise StaleRevisionError(expected=request.revision, actual=post.revision)

            if content is not None:
                await ensure_media_exist(self._media_repo, content)

            slug: Slug | None = None
            if wanted_slug is not None:
                slug = await claim_slug(self._post_repo, wanted_slug, exclude=post.id)

            now: datetime = self._clock.now()
            changed: bool = post.edit(
                editor=actor.id, now=now, title=title, slug=slug, content=content
            )
            if changed:
                await self._post_repo.update(post)
                await self._scheduler.announce_post(post)
                if post.is_public:
                    await self._scheduler.reconcile_post(post, now)

        return UpdatePostResponse(
            post_id=post.id, slug=str(post.slug), revision=post.revision, changed=changed
        )
