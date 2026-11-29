from typing import override

from kop.application.dto.base import DTO
from kop.application.dto.views.post import PublicPostView
from kop.application.errors.post import PostNotFoundError
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.readers.public_post import IPublicPostReader
from kop.domain.errors.common import ValidationError
from kop.domain.value_objects.slug import Slug


class GetPublishedPostRequest(DTO):
    slug: str


class GetPublishedPostResponse(DTO):
    post: PublicPostView


class GetPublishedPost(Interactor[GetPublishedPostRequest, GetPublishedPostResponse]):
    def __init__(self, post_reader: IPublicPostReader) -> None:
        self._post_reader: IPublicPostReader = post_reader

    @override
    async def execute(self, request: GetPublishedPostRequest) -> GetPublishedPostResponse:
        try:
            slug = Slug(value=request.slug)
        except ValidationError:
            raise PostNotFoundError(field="slug", value=request.slug) from None

        post: PublicPostView | None = await self._post_reader.find_by_slug(slug)
        if post is None:
            raise PostNotFoundError(field="slug", value=request.slug)
        return GetPublishedPostResponse(post=post)
