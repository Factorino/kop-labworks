# --- UNIT: Post edits, transitions and read use cases -----------------------

from datetime import datetime
from typing import TYPE_CHECKING, Final
from unittest.mock import NonCallableMagicMock, create_autospec
from uuid import UUID

import pytest

from kop.application.commands.posts.transitions import (
    DeletePost,
    PostTransitionRequest,
    PublishPost,
    UnpublishPost,
)
from kop.application.commands.posts.update_post import UpdatePost, UpdatePostRequest
from kop.application.dto.content import ParagraphBlockDTO, PostContentDTO, TextSpanDTO
from kop.application.dto.query.cursor import CursorPage
from kop.application.dto.query.pagination import Page, PageMeta
from kop.application.dto.views.post import (
    PostAuthorView,
    PostSummaryView,
    PostView,
    PublicPostSummaryView,
    PublicPostView,
)
from kop.application.errors.post import PostNotFoundError, StaleRevisionError
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.readers.post import IPostReader
from kop.application.interfaces.readers.public_post import IPublicPostReader
from kop.application.interfaces.repositories.media import IMediaRepository
from kop.application.interfaces.repositories.post import IPostRepository
from kop.application.queries.posts.get_post import GetPost, GetPostRequest
from kop.application.queries.posts.list_posts import ListPosts, ListPostsRequest
from kop.application.queries.public.get_published_post import (
    GetPublishedPost,
    GetPublishedPostRequest,
)
from kop.application.queries.public.list_published_posts import (
    ListPublishedPosts,
    ListPublishedPostsRequest,
)
from kop.application.services.access import AccessService
from kop.application.services.delivery import DeliveryScheduler
from kop.domain.entities.post import Post
from kop.domain.entities.user import User
from kop.domain.enums.post_status import PostStatus
from kop.domain.identifiers import PostId
from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug


if TYPE_CHECKING:
    from kop.application.commands.posts.transitions import PostTransitionResponse
    from kop.application.commands.posts.update_post import UpdatePostResponse
    from kop.application.queries.posts.list_posts import ListPostsResponse
    from kop.application.queries.public.list_published_posts import ListPublishedPostsResponse


_POST_ID: Final[PostId] = PostId(UUID(int=30))
_CONTENT: Final[PostContentDTO] = PostContentDTO(
    blocks=(ParagraphBlockDTO(spans=(TextSpanDTO(text="A post"),)),),
)


# UNIT-84
async def test_post_edits_and_transitions_reconcile_public_revisions(
    *,
    access: AccessService,
    identity: NonCallableMagicMock,
    clock: NonCallableMagicMock,
    administrator: User,
    now: datetime,
    transaction_manager: AbstractTransactionManager,
) -> None:
    post: Post = Post(
        id=_POST_ID,
        title=PostTitle(value="My post"),
        slug=Slug(value="my-post"),
        content=_CONTENT.to_domain(),
        author_id=administrator.id,
        updated_by=administrator.id,
        created_at=now,
        updated_at=now,
    )
    repository: NonCallableMagicMock = create_autospec(IPostRepository, instance=True)
    repository.find_by_id.return_value = post
    repository.exists_by_slug.return_value = False
    media: NonCallableMagicMock = create_autospec(IMediaRepository, instance=True)
    scheduler: NonCallableMagicMock = create_autospec(DeliveryScheduler, instance=True)
    edit: UpdatePost = UpdatePost(
        access=access,
        identity_provider=identity,
        clock=clock,
        post_repository=repository,
        media_repository=media,
        scheduler=scheduler,
        transaction_manager=transaction_manager,
    )
    transition: PostTransitionRequest = PostTransitionRequest(post_id=_POST_ID)
    publish: PublishPost = PublishPost(
        access=access,
        identity_provider=identity,
        clock=clock,
        post_repository=repository,
        scheduler=scheduler,
        transaction_manager=transaction_manager,
    )

    published: PostTransitionResponse = await publish.execute(transition)

    assert published.status is PostStatus.PUBLISHED
    assert published.published_at == now

    scheduler.reconcile_post.assert_awaited_once_with(post, now)

    change: UpdatePostRequest = UpdatePostRequest(
        post_id=_POST_ID,
        revision=published.revision,
        title="Updated",
        slug="updated",
        content=_CONTENT,
    )
    result: UpdatePostResponse = await edit.execute(change)

    assert result.changed
    assert (result.revision, result.slug) == (published.revision + 1, "updated")

    repository.exists_by_slug.assert_awaited_once_with(Slug(value="updated"), exclude=_POST_ID)
    assert scheduler.reconcile_post.await_count == 2

    unchanged: UpdatePostResponse = await edit.execute(
        UpdatePostRequest(post_id=_POST_ID, revision=result.revision)
    )

    assert not unchanged.changed

    with pytest.raises(StaleRevisionError):
        await edit.execute(change)
    assert repository.update.await_count == 2

    unpublish: UnpublishPost = UnpublishPost(
        access=access,
        identity_provider=identity,
        clock=clock,
        post_repository=repository,
        scheduler=scheduler,
        transaction_manager=transaction_manager,
    )
    assert (await unpublish.execute(transition)).status is PostStatus.UNPUBLISHED

    delete: DeletePost = DeletePost(
        access=access,
        identity_provider=identity,
        clock=clock,
        post_repository=repository,
        scheduler=scheduler,
        transaction_manager=transaction_manager,
    )
    assert (await delete.execute(transition)).deleted

    with pytest.raises(PostNotFoundError):
        await publish.execute(transition)

    assert scheduler.reconcile_post.await_count == 4


# UNIT-85
async def test_admin_reads_post_and_public_reads_normalize_slug_and_keep_cursor(
    access: AccessService,
    identity: NonCallableMagicMock,
    administrator: User,
    now: datetime,
) -> None:
    author: PostAuthorView = PostAuthorView(
        id=administrator.id, username=str(administrator.username)
    )
    post: PostView = PostView(
        id=_POST_ID,
        title="A post",
        slug="a-post",
        excerpt="A post",
        status=PostStatus.PUBLISHED,
        revision=1,
        author=author,
        updated_by=author,
        created_at=now,
        updated_at=now,
        published_at=now,
        content=_CONTENT,
    )
    reader: NonCallableMagicMock = create_autospec(IPostReader, instance=True)
    reader.find_by_id.return_value = post
    reader.search.return_value = Page[PostSummaryView](
        data=(PostSummaryView.model_validate(post.model_dump(exclude={"content"})),),
        meta=PageMeta(page=1, page_size=25, total=1),
    )

    get_post: GetPost = GetPost(access, identity, reader)
    assert (await get_post.execute(GetPostRequest(post_id=_POST_ID))).post == post

    result: ListPostsResponse = await ListPosts(access, identity, reader).execute(
        ListPostsRequest()
    )
    assert result.page.data[0].id == post.id

    public: PublicPostView = PublicPostView(
        slug=post.slug,
        title=post.title,
        excerpt=post.excerpt,
        published_at=now,
        updated_at=now,
        content=post.content,
    )
    public_reader: NonCallableMagicMock = create_autospec(IPublicPostReader, instance=True)
    public_reader.find_by_slug.side_effect = [public, None]
    summary: PublicPostSummaryView = PublicPostSummaryView.model_validate(
        public.model_dump(exclude={"content", "updated_at"})
    )
    public_reader.list_posts.return_value = CursorPage[PublicPostSummaryView](
        data=(summary,),
        next_cursor="next-cursor",
    )
    get: GetPublishedPost = GetPublishedPost(public_reader)
    assert (await get.execute(GetPublishedPostRequest(slug=" A-POST "))).post == public
    public_reader.find_by_slug.assert_awaited_once_with(Slug(value="a-post"))

    with pytest.raises(PostNotFoundError):
        await get.execute(GetPublishedPostRequest(slug="absent"))
    with pytest.raises(PostNotFoundError):
        await get.execute(GetPublishedPostRequest(slug="%%"))

    request: ListPublishedPostsRequest = ListPublishedPostsRequest()
    listing: ListPublishedPostsResponse = await ListPublishedPosts(public_reader).execute(request)

    assert listing.page.has_next
    assert listing.page.next_cursor == "next-cursor"
    assert listing.page.data == (summary,)
    public_reader.list_posts.assert_awaited_once_with(request.pagination)
