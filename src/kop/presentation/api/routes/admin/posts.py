from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Depends, status

from kop.application.commands.posts.create_post import (
    CreatePost,
    CreatePostRequest,
    CreatePostResponse,
)
from kop.application.commands.posts.transitions import (
    DeletePost,
    PostTransitionRequest,
    PostTransitionResponse,
    PublishPost,
    UnpublishPost,
)
from kop.application.commands.posts.update_post import (
    UpdatePost,
    UpdatePostBody,
    UpdatePostRequest,
    UpdatePostResponse,
)
from kop.application.queries.posts.get_post import GetPost, GetPostRequest, GetPostResponse
from kop.application.queries.posts.list_posts import (
    ListPosts,
    ListPostsRequest,
    ListPostsResponse,
)
from kop.domain.identifiers import PostId
from kop.presentation.api.dependencies.security import SessionAuth, require_csrf


router = APIRouter(
    prefix="/admin/posts",
    tags=["Admin: posts"],
    route_class=DishkaRoute,
    dependencies=[Depends(require_csrf)],
)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_post(
    request: CreatePostRequest,
    interactor: FromDishka[CreatePost],
    _session: SessionAuth,
) -> CreatePostResponse:
    return await interactor.execute(request)


@router.post("/search")
async def search_posts(
    request: ListPostsRequest,
    interactor: FromDishka[ListPosts],
    _session: SessionAuth,
) -> ListPostsResponse:
    return await interactor.execute(request)


@router.get("/{post_id}")
async def get_post(
    post_id: PostId,
    interactor: FromDishka[GetPost],
    _session: SessionAuth,
) -> GetPostResponse:
    return await interactor.execute(GetPostRequest(post_id=post_id))


@router.patch("/{post_id}")
async def update_post(
    post_id: PostId,
    body: UpdatePostBody,
    interactor: FromDishka[UpdatePost],
    _session: SessionAuth,
) -> UpdatePostResponse:
    return await interactor.execute(UpdatePostRequest(post_id=post_id, **dict(body)))


@router.post("/{post_id}/publish")
async def publish_post(
    post_id: PostId,
    interactor: FromDishka[PublishPost],
    _session: SessionAuth,
) -> PostTransitionResponse:
    return await interactor.execute(PostTransitionRequest(post_id=post_id))


@router.post("/{post_id}/unpublish")
async def unpublish_post(
    post_id: PostId,
    interactor: FromDishka[UnpublishPost],
    _session: SessionAuth,
) -> PostTransitionResponse:
    return await interactor.execute(PostTransitionRequest(post_id=post_id))


@router.delete("/{post_id}")
async def delete_post(
    post_id: PostId,
    interactor: FromDishka[DeletePost],
    _session: SessionAuth,
) -> PostTransitionResponse:
    return await interactor.execute(PostTransitionRequest(post_id=post_id))
