from abc import abstractmethod
from typing import Protocol

from kop.application.interfaces.auth.session_provider import Session
from kop.domain.entities.user import User


class IIdentityProvider(Protocol):
    """Resolve the request identity against an active account."""

    @abstractmethod
    async def get_current_user(self) -> User:
        """Return the account associated with the current authenticated session."""

    @abstractmethod
    async def get_current_session(self) -> Session:
        """Return the current session after validating its account."""
