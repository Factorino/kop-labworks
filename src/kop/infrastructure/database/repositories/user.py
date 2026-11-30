from collections.abc import Callable
from typing import TYPE_CHECKING, Final, override

from adaptix import P
from adaptix.conversion import get_converter, link
from sqlalchemy import ColumnElement, Select, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kop.application.errors.user import UserNotFoundError
from kop.application.interfaces.repositories.user import IUserRepository
from kop.domain.entities.user import User
from kop.domain.identifiers import UserId
from kop.domain.value_objects.username import Username
from kop.infrastructure.database.common.errors.handler import translate_database_errors
from kop.infrastructure.database.models.user import UserORM


if TYPE_CHECKING:
    from sqlalchemy.sql.dml import Delete, Update


_to_orm: Final[Callable[[User], UserORM]] = get_converter(
    User,
    UserORM,
    recipe=[link(P[User].username, P[UserORM].username, coercer=str)],
)
_to_domain: Final[Callable[[UserORM], User]] = get_converter(
    UserORM,
    User,
    recipe=[
        link(P[UserORM].username, P[User].username, coercer=lambda value: Username(value=value)),
    ],
)


class SAUserRepository(IUserRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session: AsyncSession = session

    @override
    async def find_by_id(self, user_id: UserId, *, for_update: bool = False) -> User | None:
        return await self._find(UserORM.id == user_id, for_update=for_update)

    @override
    async def find_by_username(
        self,
        username: Username,
        *,
        for_update: bool = False,
    ) -> User | None:
        return await self._find(UserORM.username == username.value, for_update=for_update)

    @override
    async def exists_by_username(self, username: Username) -> bool:
        exists: ColumnElement[bool] = (
            select(UserORM.id).where(UserORM.username == username.value).exists()
        )
        with translate_database_errors():
            return bool(await self._session.scalar(select(exists)))

    @override
    async def add(self, user: User) -> None:
        self._session.add(_to_orm(user))

    @override
    async def update(self, user: User) -> None:
        row: UserORM = _to_orm(user)
        statement: Update = (
            update(UserORM)
            .where(UserORM.id == user.id)
            .values(
                username=row.username,
                password_hash=row.password_hash,
                role=row.role,
                status=row.status,
            )
            .returning(UserORM.id)
        )
        with translate_database_errors():
            updated_id: UserId | None = await self._session.scalar(statement)
        if updated_id is None:
            raise UserNotFoundError(value=str(user.id))

    @override
    async def delete(self, user: User) -> None:
        statement: Delete = delete(UserORM).where(UserORM.id == user.id)
        with translate_database_errors():
            await self._session.execute(statement)

    async def _find(self, condition: ColumnElement[bool], *, for_update: bool) -> User | None:
        statement: Select[tuple[UserORM]] = select(UserORM).where(condition)
        if for_update:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        with translate_database_errors():
            row: UserORM | None = await self._session.scalar(statement)
        return None if row is None else _to_domain(row)
