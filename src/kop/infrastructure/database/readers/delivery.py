from collections import defaultdict
from collections.abc import Callable, Sequence
from typing import Final, override

from adaptix import P
from adaptix.conversion import get_converter, link
from sqlalchemy import Result, Select, select
from sqlalchemy.orm import joinedload

from kop.application.dto.views.delivery import DeliveryView
from kop.application.interfaces.readers.delivery import IDeliveryReader
from kop.domain.identifiers import PostId
from kop.infrastructure.database.models.channel import ChannelORM
from kop.infrastructure.database.models.post_target import PostTargetORM
from kop.infrastructure.database.readers.base import SAReader, SelectExecutor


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


class SADeliveryReader(SAReader[PostTargetORM], IDeliveryReader):
    _model: type[PostTargetORM] = PostTargetORM

    @override
    async def list_for_post(self, post_id: PostId) -> tuple[DeliveryView, ...]:
        grouped: dict[PostId, tuple[DeliveryView, ...]] = await read_post_deliveries(
            self._execute, (post_id,)
        )
        return grouped.get(post_id, ())


async def read_post_deliveries(
    execute: SelectExecutor, post_ids: Sequence[PostId]
) -> dict[PostId, tuple[DeliveryView, ...]]:
    if not post_ids:
        return {}

    query: Select[tuple[PostTargetORM]] = (
        select(PostTargetORM)
        .where(PostTargetORM.post_id.in_(post_ids))
        .options(
            joinedload(PostTargetORM.channel).load_only(
                ChannelORM.type, ChannelORM.title, ChannelORM.is_active
            )
        )
        .order_by(PostTargetORM.id)
    )
    result: Result[tuple[PostTargetORM]] = await execute(query)
    grouped: defaultdict[PostId, list[DeliveryView]] = defaultdict(list)
    for row in result.scalars():
        grouped[row.post_id].append(_to_view(row))

    return {post_id: tuple(deliveries) for post_id, deliveries in grouped.items()}
