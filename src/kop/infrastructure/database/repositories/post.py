from collections.abc import Callable
from typing import Any, Final, override

from adaptix import P
from adaptix.conversion import allow_unlinked_optional, get_converter, link
from sqlalchemy import ColumnElement, Result, Select, select

from kop.application.dto.content import PostContentDTO
from kop.application.interfaces.repositories.post import IPostRepository
from kop.domain.entities.post import Post
from kop.domain.identifiers import PostId
from kop.domain.value_objects.content import PostContent
from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug
from kop.infrastructure.database.common.errors.handler import handle_sqlalchemy_errors
from kop.infrastructure.database.models.post import PostORM
from kop.infrastructure.database.repositories.base import SARepository


def _dump_content(content: PostContent) -> dict[str, Any]:
    dto: PostContentDTO = PostContentDTO.from_domain(content)
    return dto.model_dump(mode="json")


def _load_content(data: dict[str, Any]) -> PostContent:
    dto: PostContentDTO = PostContentDTO.model_validate(data)
    return dto.to_domain()


_to_orm: Final[Callable[[Post], PostORM]] = get_converter(
    Post,
    PostORM,
    recipe=[
        link(P[Post].title, P[PostORM].title, coercer=str),
        link(P[Post].slug, P[PostORM].slug, coercer=str),
        link(P[Post].content, P[PostORM].content, coercer=_dump_content),
        link(P[Post].content, P[PostORM].excerpt, coercer=lambda content: content.excerpt),
        allow_unlinked_optional(P[PostORM].author, P[PostORM].editor),
    ],
)
_to_domain: Final[Callable[[PostORM], Post]] = get_converter(
    PostORM,
    Post,
    recipe=[
        link(P[PostORM].title, P[Post].title, coercer=lambda value: PostTitle(value=value)),
        link(P[PostORM].slug, P[Post].slug, coercer=lambda value: Slug(value=value)),
        link(P[PostORM].content, P[Post].content, coercer=_load_content),
    ],
)


class SAPostRepository(SARepository[Post, PostORM], IPostRepository):
    _model: type[PostORM] = PostORM

    @override
    async def find_by_id(self, post_id: PostId, *, for_update: bool = False) -> Post | None:
        query: Select[tuple[PostORM]] = select(PostORM).where(PostORM.id == post_id)
        if for_update:
            # `of` keeps the lock on posts even if a join is added.
            query = query.with_for_update(of=PostORM)
        result: Result[tuple[PostORM]] = await self._execute(query)
        row: PostORM | None = result.scalars().first()
        return None if row is None else _to_domain(row)

    @override
    async def exists_by_slug(self, slug: Slug, *, exclude: PostId | None = None) -> bool:
        conditions: list[ColumnElement[bool]] = [
            PostORM.slug == slug.value,
            PostORM.deleted_at.is_(None),
        ]
        if exclude is not None:
            conditions.append(PostORM.id != exclude)
        return await self._exists(*conditions)

    @override
    async def add(self, post: Post) -> None:
        self._session.add(_to_orm(post))

    @override
    @handle_sqlalchemy_errors
    async def update(self, post: Post) -> None:
        await self._session.merge(_to_orm(post))

    @override
    def _to_domain(self, orm_object: PostORM) -> Post:
        return _to_domain(orm_object)
