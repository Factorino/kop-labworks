from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.dto.views.post import PostView
from kop.application.errors.post import PostNotFoundError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.readers.post import IPostReader
from kop.application.services.access import AccessService
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import PostId


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class GetPostRequest(DTO):
    post_id: PostId


class GetPostResponse(DTO):
    post: PostView


class GetPost(Interactor[GetPostRequest, GetPostResponse]):
    def __init__(
        self, access: AccessService, identity_provider: IIdentityProvider, post_reader: IPostReader
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._post_reader: IPostReader = post_reader

    @override
    async def execute(self, request: GetPostRequest) -> GetPostResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.VIEW_DRAFTS)

        post: PostView | None = await self._post_reader.find_by_id(request.post_id)
        if post is None:
            raise PostNotFoundError(value=request.post_id)
        return GetPostResponse(post=post)
