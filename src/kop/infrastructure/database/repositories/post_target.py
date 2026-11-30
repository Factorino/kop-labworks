from collections.abc import Callable
from datetime import datetime
from typing import Final, override

from adaptix import P
from adaptix.conversion import allow_unlinked_optional, get_converter
from sqlalchemy import Result, Select, select, update

from kop.application.interfaces.repositories.post_target import IPostTargetRepository
from kop.domain.entities.post_target import PostTarget
from kop.domain.enums.delivery import SyncState
from kop.domain.identifiers import PostId, PostTargetId
from kop.infrastructure.database.common.errors.handler import handle_sqlalchemy_errors
from kop.infrastructure.database.models.post_target import PostTargetORM
from kop.infrastructure.database.repositories.base import SARepository


_to_orm: Final[Callable[[PostTarget], PostTargetORM]] = get_converter(
    PostTarget,
    PostTargetORM,
    recipe=[allow_unlinked_optional(P[PostTargetORM].channel)],
)
_to_domain: Final[Callable[[PostTargetORM], PostTarget]] = get_converter(PostTargetORM, PostTarget)


class SAPostTargetRepository(SARepository[PostTarget, PostTargetORM], IPostTargetRepository):
    _model: type[PostTargetORM] = PostTargetORM

    @override
    async def find_by_id(
        self,
        target_id: PostTargetId,
        *,
        for_update: bool = False,
    ) -> PostTarget | None:
        query: Select[tuple[PostTargetORM]] = select(PostTargetORM).where(
            PostTargetORM.id == target_id,
        )
        if for_update:
            query = query.with_for_update(of=PostTargetORM)
        result: Result[tuple[PostTargetORM]] = await self._execute(query)
        row: PostTargetORM | None = result.scalars().first()
        return None if row is None else _to_domain(row)

    @override
    async def list_for_post(
        self, post_id: PostId, *, for_update: bool = False
    ) -> list[PostTarget]:
        # Ordered by id so concurrent lockers take locks in the same order.
        query: Select[tuple[PostTargetORM]] = (
            select(PostTargetORM)
            .where(PostTargetORM.post_id == post_id)
            .order_by(PostTargetORM.id)
        )
        if for_update:
            query = query.with_for_update(of=PostTargetORM)
        result: Result[tuple[PostTargetORM]] = await self._execute(query)
        return [_to_domain(row) for row in result.scalars()]

    @override
    async def find_stuck(self, before: datetime, limit: int) -> list[PostTarget]:
        query: Select[tuple[PostTargetORM]] = (
            select(PostTargetORM)
            .where(
                PostTargetORM.sync_state == SyncState.IN_FLIGHT,
                PostTargetORM.in_flight_since < before,
            )
            .order_by(PostTargetORM.in_flight_since)
            .limit(limit)
            .with_for_update(of=PostTargetORM, skip_locked=True)
        )
        result: Result[tuple[PostTargetORM]] = await self._execute(query)
        return [_to_domain(row) for row in result.scalars()]

    @override
    async def mark_queued(self, target_ids: list[PostTargetId], now: datetime) -> None:
        if not target_ids:
            return
        await self._execute(
            update(PostTargetORM)
            .where(
                PostTargetORM.id.in_(target_ids),
                PostTargetORM.sync_state.in_([SyncState.PENDING, SyncState.FAILED]),
            )
            .values(sync_state=SyncState.QUEUED, updated_at=now),
        )

    @override
    async def add(self, target: PostTarget) -> None:
        self._session.add(_to_orm(target))

    @override
    @handle_sqlalchemy_errors
    async def update(self, target: PostTarget) -> None:
        await self._session.merge(_to_orm(target))

    @override
    def _to_domain(self, orm_object: PostTargetORM) -> PostTarget:
        return _to_domain(orm_object)
