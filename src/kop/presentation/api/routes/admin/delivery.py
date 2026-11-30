from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Depends

from kop.application.commands.delivery.retry_delivery import (
    RetryDelivery,
    RetryDeliveryRequest,
    RetryDeliveryResponse,
)
from kop.application.commands.delivery.set_post_channels import (
    SetPostChannels,
    SetPostChannelsBody,
    SetPostChannelsRequest,
    SetPostChannelsResponse,
)
from kop.application.queries.delivery.get_post_delivery import (
    GetPostDelivery,
    GetPostDeliveryRequest,
    GetPostDeliveryResponse,
)
from kop.domain.identifiers import PostId, PostTargetId
from kop.presentation.api.dependencies.security import SessionAuth, require_csrf


router = APIRouter(
    prefix="/admin",
    tags=["Admin: delivery"],
    route_class=DishkaRoute,
    dependencies=[Depends(require_csrf)],
)


@router.put("/posts/{post_id}/channels")
async def set_post_channels(
    post_id: PostId,
    body: SetPostChannelsBody,
    interactor: FromDishka[SetPostChannels],
    _session: SessionAuth,
) -> SetPostChannelsResponse:
    return await interactor.execute(
        SetPostChannelsRequest(post_id=post_id, channel_ids=body.channel_ids),
    )


@router.get("/posts/{post_id}/delivery")
async def get_post_delivery(
    post_id: PostId,
    interactor: FromDishka[GetPostDelivery],
    _session: SessionAuth,
) -> GetPostDeliveryResponse:
    return await interactor.execute(GetPostDeliveryRequest(post_id=post_id))


@router.post("/deliveries/{target_id}/retry")
async def retry_delivery(
    target_id: PostTargetId,
    interactor: FromDishka[RetryDelivery],
    _session: SessionAuth,
) -> RetryDeliveryResponse:
    return await interactor.execute(RetryDeliveryRequest(target_id=target_id))
