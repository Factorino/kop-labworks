from abc import abstractmethod
from typing import Protocol

from kop.domain.entities.user import User
from kop.domain.identifiers import UserId
from kop.domain.value_objects.username import Username


class IUserRepository(Protocol):
    """Persist the account data required by administrative and sign-in use cases."""

    @abstractmethod
    async def find_by_id(self, user_id: UserId, *, for_update: bool = False) -> User | None:
        """Lock the account until the surrounding transaction ends when requested."""

    @abstractmethod
    async def find_by_username(
        self,
        username: Username,
        *,
        for_update: bool = False,
    ) -> User | None:
        """Return the account by normalized username, locking it when requested."""

    @abstractmethod
    async def exists_by_username(self, username: Username) -> bool:
        """Check whether the normalized username is already registered."""

    @abstractmethod
    async def add(self, user: User) -> None:
        """Stage a new account in the current transaction."""

    @abstractmethod
    async def update(self, user: User) -> None:
        """Update an existing account. Raise `UserNotFoundError` if it was removed."""

    @abstractmethod
    async def delete(self, user: User) -> None:
        """Stage removal of the supplied account in the current transaction.

        Surface a `ConflictError` by flush time if other records reference the account.
        """
