# --- UNIT: Staff management and password recovery ---------------------------

from typing import TYPE_CHECKING, Final
from unittest.mock import NonCallableMagicMock, call, create_autospec
from uuid import UUID

import pytest

from kop.application.commands.system.bootstrap_admin import BootstrapAdmin, BootstrapAdminRequest
from kop.application.commands.system.set_password import SetPassword, SetPasswordRequest
from kop.application.commands.users.create_user import CreateUser, CreateUserRequest
from kop.application.commands.users.reset_password import ResetPassword, ResetPasswordRequest
from kop.application.commands.users.revoke_user_sessions import (
    RevokeUserSessions,
    RevokeUserSessionsRequest,
)
from kop.application.commands.users.update_user import UpdateUser, UpdateUserRequest
from kop.application.dto.query.pagination import Page, PageMeta
from kop.application.dto.views.user import UserView
from kop.application.errors.auth import SelfModificationError
from kop.application.errors.user import UsernameAlreadyExistsError, UserNotFoundError
from kop.application.interfaces.auth.password_hasher import IPasswordHasher
from kop.application.interfaces.auth.session_provider import ISessionProvider
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.readers.user import IUserReader
from kop.application.interfaces.repositories.user import IUserRepository
from kop.application.queries.users.get_user import GetUser, GetUserRequest
from kop.application.queries.users.list_users import ListUsers, ListUsersRequest
from kop.application.services.access import AccessService
from kop.domain.entities.user import User
from kop.domain.enums.user_role import UserRole
from kop.domain.enums.user_status import UserStatus
from kop.domain.identifiers import UserId
from kop.domain.value_objects.password import PasswordHash


if TYPE_CHECKING:
    from kop.application.commands.system.bootstrap_admin import BootstrapAdminResponse
    from kop.application.commands.users.update_user import UpdateUserResponse
    from kop.application.queries.users.list_users import ListUsersResponse


_PASSWORD: Final[str] = "Test-password1"
_USER_ID: Final[UserId] = UserId(UUID(int=21))


# UNIT-88
async def test_admin_creates_and_reads_a_staff_account(
    access: AccessService,
    identity: NonCallableMagicMock,
    clock: NonCallableMagicMock,
) -> None:
    users: NonCallableMagicMock = create_autospec(IUserRepository, instance=True)
    users.exists_by_username.side_effect = [False, True]
    hasher: NonCallableMagicMock = create_autospec(IPasswordHasher, instance=True)
    hasher.hash.return_value = PasswordHash(b"hash")
    ids: NonCallableMagicMock = create_autospec(IIdGenerator, instance=True)
    ids.generate.return_value = _USER_ID
    transaction_manager: NonCallableMagicMock = create_autospec(
        AbstractTransactionManager, instance=True
    )
    create: CreateUser = CreateUser(
        access=access,
        identity_provider=identity,
        user_repository=users,
        password_hasher=hasher,
        id_generator=ids,
        clock=clock,
        transaction_manager=transaction_manager,
    )
    request: CreateUserRequest = CreateUserRequest(username=" Editor ", password=_PASSWORD)

    view: UserView = (await create.execute(request)).user

    assert (view.id, view.role, view.username) == (_USER_ID, "moderator", "editor")

    with pytest.raises(UsernameAlreadyExistsError):
        await create.execute(request)
    users.add.assert_awaited_once()
    transaction_manager.commit.assert_awaited_once()
    transaction_manager.transaction.assert_not_called()

    reader: NonCallableMagicMock = create_autospec(IUserReader, instance=True)
    reader.find_by_id.side_effect = [view, None]
    reader.search.return_value = Page[UserView](
        data=(view,),
        meta=PageMeta(page=1, page_size=25, total=1),
    )
    get: GetUser = GetUser(access, identity, reader)
    assert (await get.execute(GetUserRequest(user_id=_USER_ID))).user == view
    with pytest.raises(UserNotFoundError):
        await get.execute(GetUserRequest(user_id=_USER_ID))

    listing: ListUsersRequest = ListUsersRequest.model_validate(
        {
            "filter": {"params": [{"field": "username", "operator": "eq", "value": "editor"}]},
            "sort": {"params": [{"field": "username", "direction": "asc"}]},
        }
    )
    result: ListUsersResponse = await ListUsers(access, identity, reader).execute(listing)

    assert result.page.data == (view,)
    reader.search.assert_awaited_once_with(
        filter=listing.filter,
        sort=listing.sort,
        pagination=listing.pagination,
    )


# UNIT-89
async def test_admin_updates_staff_and_revokes_sessions_only_for_changes(
    access: AccessService,
    identity: NonCallableMagicMock,
    administrator: User,
    transaction_manager: AbstractTransactionManager,
) -> None:
    users: NonCallableMagicMock = create_autospec(IUserRepository, instance=True)
    target: User = User(
        id=_USER_ID,
        username=administrator.username,
        password_hash=administrator.password_hash,
        role=UserRole.MODERATOR,
        created_at=administrator.created_at,
    )
    users.find_by_id.side_effect = [administrator, target, administrator, target, target]
    sessions: NonCallableMagicMock = create_autospec(ISessionProvider, instance=True)
    update: UpdateUser = UpdateUser(
        access=access,
        identity_provider=identity,
        user_repository=users,
        session_provider=sessions,
        transaction_manager=transaction_manager,
    )

    with pytest.raises(SelfModificationError):
        await update.execute(UpdateUserRequest(user_id=administrator.id))
    users.find_by_id.assert_not_awaited()

    request: UpdateUserRequest = UpdateUserRequest(
        user_id=_USER_ID, role=UserRole.ADMIN, status=UserStatus.BLOCKED
    )
    updated: UpdateUserResponse = await update.execute(request)
    assert (updated.user.role, updated.user.status) == ("admin", UserStatus.BLOCKED)
    assert users.find_by_id.await_args_list == [
        call(administrator.id, for_update=True),
        call(_USER_ID, for_update=True),
    ]

    await update.execute(request)
    users.update.assert_awaited_once_with(target)
    sessions.revoke_all.assert_awaited_once_with(_USER_ID)

    sessions.revoke_all.reset_mock()
    await RevokeUserSessions(access, identity, users, sessions).execute(
        RevokeUserSessionsRequest(user_id=_USER_ID),
    )
    sessions.revoke_all.assert_awaited_once_with(_USER_ID)


# UNIT-90
async def test_operator_bootstraps_and_recovers_an_account(
    access: AccessService,
    identity: NonCallableMagicMock,
    clock: NonCallableMagicMock,
    transaction_manager: AbstractTransactionManager,
) -> None:
    users: NonCallableMagicMock = create_autospec(IUserRepository, instance=True)
    users.exists_by_username.return_value = False
    hasher: NonCallableMagicMock = create_autospec(IPasswordHasher, instance=True)
    new_hash: PasswordHash = PasswordHash(b"new-hash")
    hasher.hash.side_effect = [PasswordHash(b"initial"), new_hash, new_hash]
    ids: NonCallableMagicMock = create_autospec(IIdGenerator, instance=True)
    ids.generate.return_value = _USER_ID
    sessions: NonCallableMagicMock = create_autospec(ISessionProvider, instance=True)
    bootstrap: BootstrapAdmin = BootstrapAdmin(
        user_repository=users,
        password_hasher=hasher,
        id_generator=ids,
        clock=clock,
        transaction_manager=transaction_manager,
    )

    request: BootstrapAdminRequest = BootstrapAdminRequest(username="operator", password=_PASSWORD)
    result: BootstrapAdminResponse = await bootstrap.execute(request)
    target: User = users.add.await_args.args[0]

    assert result.user.role == "admin"

    target.block()
    users.find_by_username.return_value = target
    change: SetPassword = SetPassword(users, hasher, sessions, transaction_manager)
    await change.execute(SetPasswordRequest(username="operator", password=_PASSWORD, unblock=True))

    assert target.is_active
    assert target.password_hash == new_hash

    users.find_by_username.assert_awaited_once_with(target.username, for_update=True)
    users.update.assert_awaited_once_with(target)
    sessions.revoke_all.assert_awaited_once_with(_USER_ID)

    users.find_by_id.return_value = target
    sessions.revoke_all.reset_mock()
    reset: ResetPassword = ResetPassword(
        access=access,
        identity_provider=identity,
        user_repository=users,
        password_hasher=hasher,
        session_provider=sessions,
        transaction_manager=transaction_manager,
    )
    await reset.execute(ResetPasswordRequest(user_id=_USER_ID, new_password=_PASSWORD))
    sessions.revoke_all.assert_awaited_once_with(_USER_ID)
