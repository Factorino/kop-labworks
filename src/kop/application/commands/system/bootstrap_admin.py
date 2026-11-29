from typing import override

from kop.application.dto.base import DTO
from kop.application.dto.views.user import UserView
from kop.application.errors.user import UsernameAlreadyExistsError
from kop.application.interfaces.auth.password_hasher import IPasswordHasher
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.user import IUserRepository
from kop.domain.entities.user import User
from kop.domain.enums.user_role import UserRole
from kop.domain.identifiers import UserId
from kop.domain.value_objects.password import PasswordHash, PlainPassword
from kop.domain.value_objects.username import Username


class BootstrapAdminRequest(DTO):
    username: str
    password: str


class BootstrapAdminResponse(DTO):
    user: UserView


class BootstrapAdmin(Interactor[BootstrapAdminRequest, BootstrapAdminResponse]):
    def __init__(
        self,
        *,
        user_repository: IUserRepository,
        password_hasher: IPasswordHasher,
        id_generator: IIdGenerator[UserId],
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._user_repo: IUserRepository = user_repository
        self._hasher: IPasswordHasher = password_hasher
        self._id_gen: IIdGenerator[UserId] = id_generator
        self._clock: IClock = clock
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: BootstrapAdminRequest) -> BootstrapAdminResponse:
        username = Username(value=request.username)
        password = PlainPassword(value=request.password)
        if await self._user_repo.exists_by_username(username):
            raise UsernameAlreadyExistsError(username=str(username))

        password_hash: PasswordHash = await self._hasher.hash(password)
        user = User(
            id=self._id_gen.generate(),
            username=username,
            password_hash=password_hash,
            role=UserRole.ADMIN,
            created_at=self._clock.now(),
        )
        await self._user_repo.add(user)
        await self._txm.commit()

        user_view: UserView = UserView.from_domain(user)
        return BootstrapAdminResponse(user=user_view)
