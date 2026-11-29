from abc import abstractmethod
from enum import StrEnum
from typing import Protocol

from kop.application.dto.query.filter import Filter
from kop.application.dto.query.pagination import DEFAULT_PAGINATION, Page, Pagination
from kop.application.dto.query.sort import Sort
from kop.application.dto.views.user import UserView
from kop.domain.identifiers import UserId


class UserFilterField(StrEnum):
    """Fields supported by the account search filter."""

    USERNAME = "username"
    ROLE = "role"
    STATUS = "status"
    CREATED_AT = "created_at"


class UserSortField(StrEnum):
    """Fields supported by the account search ordering."""

    USERNAME = "username"
    ROLE = "role"
    CREATED_AT = "created_at"


class IUserReader(Protocol):
    """Read account views without exposing password hashes."""

    @abstractmethod
    async def find_by_id(self, user_id: UserId) -> UserView | None:
        """Return the account view if it exists."""

    @abstractmethod
    async def search(
        self,
        filter: Filter[UserFilterField] | None = None,
        sort: Sort[UserSortField] | None = None,
        pagination: Pagination = DEFAULT_PAGINATION,
    ) -> Page[UserView]:
        """Return a page of matching accounts with a stable order across pages."""
