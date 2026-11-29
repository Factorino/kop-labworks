from datetime import datetime

from kop.domain.entities.base import Entity, entity
from kop.domain.enums.post_status import PostStatus
from kop.domain.errors.post import EmptyPostError, PostDeletedError, PostStateError
from kop.domain.identifiers import PostId, UserId
from kop.domain.value_objects.content import PostContent
from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug


__all__: list[str] = ["Post", "PostId"]


@entity
class Post(Entity[PostId]):
    title: PostTitle
    slug: Slug
    content: PostContent

    status: PostStatus = PostStatus.DRAFT
    revision: int = 1

    author_id: UserId
    updated_by: UserId
    created_at: datetime
    updated_at: datetime

    published_at: datetime | None = None
    deleted_at: datetime | None = None

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    @property
    def is_public(self) -> bool:
        return self.status is PostStatus.PUBLISHED and not self.is_deleted

    def edit(
        self,
        *,
        editor: UserId,
        now: datetime,
        title: PostTitle | None = None,
        slug: Slug | None = None,
        content: PostContent | None = None,
    ) -> bool:
        self._validate_not_deleted()

        updated: tuple[PostTitle, Slug, PostContent] = (
            _updated_value(self.title, title),
            _updated_value(self.slug, slug),
            _updated_value(self.content, content),
        )
        if updated == (self.title, self.slug, self.content):
            return False

        self.title, self.slug, self.content = updated
        self.revision += 1
        self._touch(editor, now)
        return True

    def publish(self, *, editor: UserId, now: datetime) -> None:
        self._validate_publish()
        self.status = PostStatus.PUBLISHED
        if self.published_at is None:
            self.published_at = now
        self._touch(editor, now)

    def unpublish(self, *, editor: UserId, now: datetime) -> None:
        self._validate_unpublish()
        self.status = PostStatus.UNPUBLISHED
        self._touch(editor, now)

    def delete(self, *, editor: UserId, now: datetime) -> None:
        self._validate_not_deleted()
        self.deleted_at = now
        self._touch(editor, now)

    def _validate_not_deleted(self) -> None:
        if self.is_deleted:
            raise PostDeletedError

    def _validate_publish(self) -> None:
        self._validate_not_deleted()
        if self.status is PostStatus.PUBLISHED:
            raise PostStateError(action="publish", status=self.status)
        if self.content.is_empty:
            raise EmptyPostError

    def _validate_unpublish(self) -> None:
        self._validate_not_deleted()
        if self.status is not PostStatus.PUBLISHED:
            raise PostStateError(action="unpublish", status=self.status)

    def _touch(self, editor: UserId, now: datetime) -> None:
        self.updated_by = editor
        self.updated_at = now


def _updated_value[T](current: T, proposed: T | None) -> T:
    if proposed is None or proposed == current:
        return current
    return proposed
