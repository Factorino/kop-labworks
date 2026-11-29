from abc import abstractmethod
from typing import Literal, Protocol

from kop.domain.value_objects.password import PasswordHash, PlainPassword


class IPasswordHasher(Protocol):
    """Run password hashing and verification without blocking the event loop."""

    @abstractmethod
    async def hash(self, password: PlainPassword) -> PasswordHash:
        """Derive a password hash for storage."""

    @abstractmethod
    async def verify(self, plain: PlainPassword, hashed: PasswordHash) -> bool:
        """Check a password against its stored hash."""

    @abstractmethod
    async def verify_nothing(self, plain: str) -> Literal[False]:
        """Perform dummy work comparable to a real password verification."""
