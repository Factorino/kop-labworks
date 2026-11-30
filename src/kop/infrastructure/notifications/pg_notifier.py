from typing import Final, override

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kop.application.interfaces.notifications.event_notifier import AdminEvent, IEventNotifier
from kop.infrastructure.database.common.errors.handler import handle_sqlalchemy_errors


ADMIN_EVENTS_CHANNEL: Final[str] = "kop_admin_events"


class PgEventNotifier(IEventNotifier):
    def __init__(self, session: AsyncSession) -> None:
        self._session: AsyncSession = session

    @override
    @handle_sqlalchemy_errors
    async def notify(self, event: AdminEvent) -> None:
        await self._session.execute(
            text("SELECT pg_notify(:channel, :payload)"),
            {"channel": ADMIN_EVENTS_CHANNEL, "payload": event.model_dump_json()},
        )
