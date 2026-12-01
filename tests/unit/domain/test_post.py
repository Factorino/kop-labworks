# --- UNIT: Post revision and publication lifecycle --------------------------

from datetime import datetime, timedelta
from typing import Final, Protocol
from uuid import uuid4

import pytest

from kop.domain.entities.media_asset import MediaId
from kop.domain.entities.post import Post, PostId
from kop.domain.entities.user import UserId
from kop.domain.enums.post_status import PostStatus
from kop.domain.errors.post import EmptyPostError, PostDeletedError, PostStateError
from kop.domain.value_objects.content import ImageBlock, PostContent
from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug


_DRAFT_TITLE: Final[str] = "Draft"
_DRAFT_SLUG: Final[str] = "draft"
_EDITED_TITLE: Final[str] = "Edited title"
_EDITED_SLUG: Final[str] = "edited-title"
_EDITED_REVISION: Final[int] = 2
_TIME_STEP: Final[timedelta] = timedelta(minutes=1)
_PUBLISH_ERROR: Final[str] = "publish"
_UNPUBLISH_ERROR: Final[str] = "unpublish"


class _PostOperation(Protocol):
    def __call__(self, *, editor: UserId, now: datetime) -> bool | None: ...


@pytest.fixture
def post(fixed_time: datetime) -> Post:
    author: UserId = UserId(uuid4())
    return Post(
        id=PostId(uuid4()),
        title=PostTitle(value=_DRAFT_TITLE),
        slug=Slug(value=_DRAFT_SLUG),
        content=PostContent(),
        author_id=author,
        updated_by=author,
        created_at=fixed_time,
        updated_at=fixed_time,
    )


@pytest.fixture
def image_content() -> PostContent:
    return PostContent(blocks=(ImageBlock(media_id=MediaId(uuid4())),))


# UNIT-40
def test_a_post_can_be_published_only_with_content(post: Post) -> None:
    editor: UserId = UserId(uuid4())
    now: datetime = post.updated_at + _TIME_STEP

    with pytest.raises(EmptyPostError):
        post.publish(editor=editor, now=now)

    assert post.status is PostStatus.DRAFT
    assert post.published_at is None
    assert post.updated_by == post.author_id
    assert post.updated_at == post.created_at


# UNIT-41
def test_edit_changes_the_revision_only_when_values_change(
    post: Post,
    image_content: PostContent,
) -> None:
    editor: UserId = UserId(uuid4())
    now: datetime = post.updated_at + _TIME_STEP
    title: PostTitle = PostTitle(value=_EDITED_TITLE)
    slug: Slug = Slug(value=_EDITED_SLUG)

    assert post.edit(editor=editor, now=now, title=title, slug=slug, content=image_content)
    assert (post.title, post.slug, post.content) == (title, slug, image_content)
    assert post.revision == _EDITED_REVISION
    assert post.updated_at == now
    assert post.updated_by == editor

    later: datetime = now + _TIME_STEP

    assert not post.edit(editor=editor, now=later, title=title, slug=slug, content=image_content)
    assert not post.edit(editor=editor, now=later)
    assert post.revision == _EDITED_REVISION
    assert post.updated_at == now


# UNIT-42
def test_partial_edit_preserves_equal_and_omitted_values(post: Post) -> None:
    original_title: PostTitle = post.title
    original_content: PostContent = post.content
    new_slug: Slug = Slug(value=_EDITED_SLUG)

    assert post.edit(
        editor=post.author_id,
        now=post.updated_at,
        title=PostTitle(value=original_title.value),
        slug=new_slug,
    )
    assert post.title is original_title
    assert post.content is original_content
    assert post.slug == new_slug
    assert post.revision == _EDITED_REVISION


# UNIT-43
def test_publication_lifecycle_keeps_the_first_publication_time(
    post: Post,
    image_content: PostContent,
) -> None:
    editor: UserId = post.author_id
    published_at: datetime = post.created_at + _TIME_STEP
    later: datetime = published_at + _TIME_STEP

    with pytest.raises(PostStateError, match=_UNPUBLISH_ERROR):
        post.unpublish(editor=editor, now=published_at)

    post.edit(editor=editor, now=published_at, content=image_content)
    post.publish(editor=editor, now=published_at)
    assert (post.status, post.is_public) == (PostStatus.PUBLISHED, True)

    with pytest.raises(PostStateError, match=_PUBLISH_ERROR):
        post.publish(editor=editor, now=later)

    post.unpublish(editor=editor, now=later)
    assert (post.status, post.is_public) == (PostStatus.UNPUBLISHED, False)

    post.publish(editor=editor, now=later)
    assert post.is_public
    assert post.published_at == published_at
    assert post.revision == _EDITED_REVISION

    post.delete(editor=editor, now=later)
    assert (post.is_deleted, post.is_public, post.deleted_at) == (True, False, later)

    actions: tuple[_PostOperation, ...] = (post.edit, post.publish, post.unpublish, post.delete)
    action: _PostOperation
    for action in actions:
        with pytest.raises(PostDeletedError):
            action(editor=editor, now=later)
