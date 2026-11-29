"""Publishing, unpublishing and deleting: one shape, three rules.

Each loads the post under a lock, lets the entity decide whether the change is
allowed, and saves it. Only the permission and the entity method differ, so the
shape lives in one base class and each use case is the two lines that differ.
"""

from abc import abstractmethod
from datetime import datetime
from typing import ClassVar, override

from kop.application.dto.base import DTO
from kop.application.errors.post import PostNotFoundError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.post import IPostRepository
from kop.application.services.access import AccessService
from kop.application.services.delivery import DeliveryScheduler
from kop.domain.entities.post import Post
from kop.domain.entities.user import User
from kop.domain.enums.permission import Permission
from kop.domain.enums.post_status import PostStatus
from kop.domain.identifiers import PostId


class PostTransitionRequest(DTO):
    post_id: PostId


class PostTransitionResponse(DTO):
    post_id: PostId
    status: PostStatus
    revision: int
    published_at: datetime | None
    deleted: bool


class _PostTransition(Interactor[PostTransitionRequest, PostTransitionResponse]):
    _PERMISSION: ClassVar[Permission]

    def __init__(
        self,
        *,
        access: AccessService,
        identity_provider: IIdentityProvider,
        post_repository: IPostRepository,
        scheduler: DeliveryScheduler,
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._post_repo: IPostRepository = post_repository
        self._scheduler: DeliveryScheduler = scheduler
        self._clock: IClock = clock
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: PostTransitionRequest) -> PostTransitionResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, self._PERMISSION)

        async with self._txm.transaction():
            post: Post | None = await self._post_repo.find_by_id(request.post_id, for_update=True)
            if post is None or post.is_deleted:
                raise PostNotFoundError(value=request.post_id)

            now: datetime = self._clock.now()
            self._apply(post, actor, now)
            await self._post_repo.update(post)
            await self._scheduler.announce_post(post)
            await self._scheduler.reconcile_post(post, now)

        return PostTransitionResponse(
            post_id=post.id,
            status=post.status,
            revision=post.revision,
            published_at=post.published_at,
            deleted=post.is_deleted,
        )

    @abstractmethod
    def _apply(self, post: Post, actor: User, now: datetime) -> None: ...


class PublishPost(_PostTransition):
    _PERMISSION: ClassVar[Permission] = Permission.MANAGE_POSTS

    @override
    def _apply(self, post: Post, actor: User, now: datetime) -> None:
        post.publish(editor=actor.id, now=now)


class UnpublishPost(_PostTransition):
    _PERMISSION: ClassVar[Permission] = Permission.MANAGE_POSTS

    @override
    def _apply(self, post: Post, actor: User, now: datetime) -> None:
        post.unpublish(editor=actor.id, now=now)


class DeletePost(_PostTransition):
    _PERMISSION: ClassVar[Permission] = Permission.DELETE_POSTS

    @override
    def _apply(self, post: Post, actor: User, now: datetime) -> None:
        post.delete(editor=actor.id, now=now)
