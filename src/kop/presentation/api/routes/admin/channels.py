from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Depends, status

from kop.application.commands.channels.create_channel import (
    CreateChannel,
    CreateChannelRequest,
    CreateChannelResponse,
)
from kop.application.commands.channels.delete_channel import DeleteChannel, DeleteChannelRequest
from kop.application.commands.channels.update_channel import (
    UpdateChannel,
    UpdateChannelBody,
    UpdateChannelRequest,
    UpdateChannelResponse,
)
from kop.application.queries.channels.list_channels import ListChannels, ListChannelsResponse
from kop.domain.identifiers import ChannelId
from kop.presentation.api.dependencies.security import SessionAuth, require_csrf


router = APIRouter(
    prefix="/admin/channels",
    tags=["Admin: channels"],
    route_class=DishkaRoute,
    dependencies=[Depends(require_csrf)],
)


@router.get("")
async def list_channels(
    interactor: FromDishka[ListChannels],
    _session: SessionAuth,
) -> ListChannelsResponse:
    return await interactor.execute()


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_channel(
    request: CreateChannelRequest,
    interactor: FromDishka[CreateChannel],
    _session: SessionAuth,
) -> CreateChannelResponse:
    return await interactor.execute(request)


@router.patch("/{channel_id}")
async def update_channel(
    channel_id: ChannelId,
    body: UpdateChannelBody,
    interactor: FromDishka[UpdateChannel],
    _session: SessionAuth,
) -> UpdateChannelResponse:
    return await interactor.execute(UpdateChannelRequest(channel_id=channel_id, **dict(body)))


@router.delete("/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_channel(
    channel_id: ChannelId,
    interactor: FromDishka[DeleteChannel],
    _session: SessionAuth,
) -> None:
    await interactor.execute(DeleteChannelRequest(channel_id=channel_id))
