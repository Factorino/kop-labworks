from abc import abstractmethod
from datetime import datetime
from typing import NewType, Protocol
from uuid import UUID

from kop.application.dto.base import DTO
from kop.domain.identifiers import UserId


SessionId = NewType("SessionId", UUID)
SessionToken = NewType("SessionToken", str)


class SessionClient(DTO):
    """Client metadata captured when the session is issued."""

    user_agent: str | None = None
    ip_address: str | None = None


class Session(SessionClient):
    """Session metadata and its current expiry, without the raw token."""

    id: SessionId
    user_id: UserId
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime


class IssuedSession(DTO):
    """The issued token is returned raw. Only its digest is persisted."""

    session: Session
    token: SessionToken


class ISessionProvider(Protocol):
    """Apply session changes independently of the caller's transaction."""

    @abstractmethod
    async def issue(self, user_id: UserId, client: SessionClient) -> IssuedSession:
        """Create a session and return its newly issued token."""

    @abstractmethod
    async def resolve(self, token: SessionToken) -> Session:
        """Resolve a session and extend its idle lifetime.

        Raise `InvalidSessionError` for an unknown, revoked or expired token.
        """

    @abstractmethod
    async def list_active(self, user_id: UserId) -> list[Session]:
        """List the unexpired sessions that belong to the user."""

    @abstractmethod
    async def revoke(self, session_id: SessionId) -> None:
        """Invalidate one session. An absent session is already revoked."""

    @abstractmethod
    async def revoke_all(self, user_id: UserId, *, keep: SessionId | None = None) -> None:
        """Invalidate the user's sessions, preserving the optional session named by ID."""
