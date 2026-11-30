import asyncio
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Final

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent

from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.notifications.event_notifier import AdminEvent
from kop.application.interfaces.notifications.event_stream import IAdminEventStream
from kop.application.queries.delivery.authorize_event_stream import AuthorizeEventStream
from kop.presentation.api.dependencies.security import SessionAuth


if TYPE_CHECKING:
    from dishka import AsyncContainer


_MAX_STREAM_SECONDS: Final[float] = 15 * 60

_RETRY_MILLISECONDS: Final[int] = 3000


router = APIRouter(prefix="/admin", tags=["Admin: events"])


# A dependency runs before the response starts, so a missing session is a 401.
async def _authorize(request: Request) -> None:
    container: AsyncContainer = request.state.dishka_container
    authorize: AuthorizeEventStream = await container.get(AuthorizeEventStream)
    await authorize.execute()
    # Releases the connection instead of holding it for the life of the stream.
    transaction_manager: AbstractTransactionManager = await container.get(
        AbstractTransactionManager,
    )
    await transaction_manager.rollback()


@router.get(
    "/events",
    response_class=EventSourceResponse,
    dependencies=[Depends(_authorize)],
)
async def admin_events(request: Request, _session: SessionAuth) -> AsyncIterator[ServerSentEvent]:
    """Live changes to posts and their deliveries, as ids to re-fetch.

    Events are not replayed: after a reconnect the client reloads what it
    shows. FastAPI sends keep-alive comments while nothing happens.
    """
    container: AsyncContainer = request.state.dishka_container
    stream: IAdminEventStream = await container.get(IAdminEventStream)

    yield ServerSentEvent(comment="connected", retry=_RETRY_MILLISECONDS)
    try:
        async with asyncio.timeout(_MAX_STREAM_SECONDS), stream.subscribe() as events:
            async for event in events:
                yield _to_sse(event)
    except TimeoutError:
        return


def _to_sse(event: AdminEvent) -> ServerSentEvent:
    return ServerSentEvent(event=event.type, data=event)
