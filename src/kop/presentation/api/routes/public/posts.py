from typing import Annotated

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Query

from kop.application.dto.query.cursor import CursorPagination
from kop.application.dto.query.pagination import PageSize
from kop.application.queries.public.get_published_post import (
    GetPublishedPost,
    GetPublishedPostRequest,
    GetPublishedPostResponse,
)
from kop.application.queries.public.list_published_posts import (
    ListPublishedPosts,
    ListPublishedPostsRequest,
    ListPublishedPostsResponse,
)


router = APIRouter(prefix="/public/posts", tags=["Public: posts"], route_class=DishkaRoute)


@router.get("")
async def list_posts(
    interactor: FromDishka[ListPublishedPosts],
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[PageSize, Query()] = 10,
) -> ListPublishedPostsResponse:
    pagination = CursorPagination(cursor=cursor, limit=limit)
    return await interactor.execute(ListPublishedPostsRequest(pagination=pagination))


@router.get("/{slug}")
async def get_post(
    slug: str,
    interactor: FromDishka[GetPublishedPost],
) -> GetPublishedPostResponse:
    return await interactor.execute(GetPublishedPostRequest(slug=slug))
