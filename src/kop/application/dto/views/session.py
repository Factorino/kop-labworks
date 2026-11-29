from datetime import datetime
from typing import Self

from kop.application.dto.base import DTO
from kop.application.interfaces.auth.session_provider import Session, SessionId


class SessionView(DTO):
    id: SessionId
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    user_agent: str | None
    ip_address: str | None
    is_current: bool

    @classmethod
    def from_session(cls, session: Session, *, current: SessionId | None) -> Self:
        return cls(
            id=session.id,
            created_at=session.created_at,
            last_seen_at=session.last_seen_at,
            expires_at=session.expires_at,
            user_agent=session.user_agent,
            ip_address=session.ip_address,
            is_current=session.id == current,
        )
