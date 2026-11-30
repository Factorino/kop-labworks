from collections.abc import Callable
from typing import Final, override

from adaptix import P
from adaptix.conversion import get_converter, link
from sqlalchemy import Result, Select, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from kop.application.dto.views.delivery import DeliveryView
from kop.application.interfaces.readers.delivery import IDeliveryReader
from kop.domain.identifiers import PostId
from kop.infrastructure.database.common.errors.handler import handle_sqlalchemy_errors
from kop.infrastructure.database.models.post_target import PostTargetORM


_to_view: Final[Callable[[PostTargetORM], DeliveryView]] = get_converter(
    PostTargetORM,
    DeliveryView,
    recipe=[
        link(P[PostTargetORM].id, P[DeliveryView].target_id),
        link(
            P[PostTargetORM].external_id,
            P[DeliveryView].is_published,
            coercer=lambda ref: ref is not None,
        ),
    ],
)


class SADeliveryReader(IDeliveryReader):
    def __init__(self, session: AsyncSession) -> None:
        self._session: AsyncSession = session

    @override
    @handle_sqlalchemy_errors
    async def list_for_post(self, post_id: PostId) -> tuple[DeliveryView, ...]:
        query: Select[tuple[PostTargetORM]] = (
            select(PostTargetORM)
            .where(PostTargetORM.post_id == post_id)
            .options(joinedload(PostTargetORM.channel))
            .order_by(PostTargetORM.id)
        )
        result: Result[tuple[PostTargetORM]] = await self._session.execute(query)
        return tuple(_to_view(row) for row in result.scalars())
