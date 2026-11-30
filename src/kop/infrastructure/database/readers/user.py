from collections.abc import Callable
from typing import TYPE_CHECKING, ClassVar, Final, override

from adaptix import P
from adaptix.conversion import get_converter, link

from kop.application.dto.query.filter import Filter, ScalarValue
from kop.application.dto.query.pagination import DEFAULT_PAGINATION, Page, Pagination
from kop.application.dto.query.sort import Sort
from kop.application.dto.views.user import UserView
from kop.application.interfaces.readers.user import IUserReader, UserFilterField, UserSortField
from kop.domain.entities.user import ASSIGNABLE_ROLES
from kop.domain.enums.user_role import UserRole
from kop.domain.errors.common import ValidationError
from kop.domain.identifiers import UserId
from kop.infrastructure.database.models.user import UserORM
from kop.infrastructure.database.readers.base import SAReader
from kop.infrastructure.database.readers.filtering import FilterPredicates
from kop.infrastructure.database.readers.pagination import OffsetPaginator
from kop.infrastructure.database.readers.sorting import QuerySort


if TYPE_CHECKING:
    from sqlalchemy import Select


def _role_name(role: UserRole) -> str:
    return (role.name or "").lower()


def _role_filter(value: ScalarValue) -> UserRole:
    role: UserRole | None = None
    try:
        if isinstance(value, str):
            role = UserRole[value.strip().upper()]
        elif type(value) is int:
            role = UserRole(value)
    except (KeyError, ValueError) as error:
        raise ValidationError(subject="role", reason="unknown staff role") from error
    if role not in ASSIGNABLE_ROLES:
        raise ValidationError(subject="role", reason="unknown staff role")
    return role


_to_view: Final[Callable[[UserORM], UserView]] = get_converter(
    UserORM,
    UserView,
    recipe=[link(P[UserORM].role, P[UserView].role, coercer=_role_name)],
)


class SAUserReader(SAReader[UserORM], IUserReader):
    _model: type[UserORM] = UserORM

    _filters: ClassVar[FilterPredicates[UserFilterField]] = FilterPredicates(
        {
            UserFilterField.USERNAME: UserORM.username,
            UserFilterField.ROLE: UserORM.role,
            UserFilterField.STATUS: UserORM.status,
            UserFilterField.CREATED_AT: UserORM.created_at,
        },
        parsers={UserFilterField.ROLE: _role_filter},
    )

    _sorting: ClassVar[QuerySort[UserSortField]] = QuerySort(
        {
            UserSortField.USERNAME: UserORM.username,
            UserSortField.ROLE: UserORM.role,
            UserSortField.CREATED_AT: UserORM.created_at,
        },
        tie_break=(UserORM.id,),
    )

    @override
    async def find_by_id(self, user_id: UserId) -> UserView | None:
        row: UserORM | None = await self._find_row(UserORM.id == user_id)
        return None if row is None else _to_view(row)

    @override
    async def search(
        self,
        filter: Filter[UserFilterField] | None = None,
        sort: Sort[UserSortField] | None = None,
        pagination: Pagination = DEFAULT_PAGINATION,
    ) -> Page[UserView]:
        query: Select[tuple[UserORM]] = self._select().where(*self._filters.build(filter))
        query = query.order_by(*self._sorting.build(sort))
        return await OffsetPaginator.fetch(
            query, pagination, execute=self._execute, to_view=_to_view
        )
